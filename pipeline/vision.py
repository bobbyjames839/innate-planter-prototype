"""Vision judgements. Three calls, each a graded decision:

  1. discovery — how bare is this frontage? (a SCORE for ranking, not a gate)
  2. capture   — did we actually get a usable shot of the entrance?
  3. gate      — is the finished mockup sendable? (see design.md §5)

Every answer carries a `reason`, so a rejected venue can be audited without
re-running anything.
"""

import base64
from typing import Literal

from openai import OpenAI
from pydantic import BaseModel, Field

from . import catalogue, config

_client = OpenAI()


class FrontageFit(BaseModel):
    """Discovery: does this doorway have room for a planter?"""

    fit: float = Field(description="0.0 = no room or unusable, 1.0 = ideal bare frontage")
    reason: str = Field(description="One sentence. What you saw that drove the score.")
    has_existing_planting: bool = Field(description="True if planters/greenery are already there")


class FramingCheck(BaseModel):
    """Capture: is this a usable photo of the entrance?"""

    accept: bool
    reason: str = Field(description="One sentence. If rejecting, say what's wrong.")


class MockupCheck(BaseModel):
    """[4] The reject gate: three questions asked of the finished mockup.

    Three flags, not one `ok` — forces item-by-item judgement instead of one
    vague impression, and `ok` is computed here as an AND over the three
    answers, not left to the model. A gate that lets the thing being gated
    decide whether it passed isn't a gate.
    """

    product_faithful: bool = Field(
        description="True if the planter shown is recognisably the SAME product as the "
                    "reference — same form, materials, colour, planting. False if it has "
                    "been redesigned, substituted, or invented.")
    scene_unchanged: bool = Field(
        description="True if the building and everything else is exactly as it was, apart "
                    "from the added planter and its shadow. False if anything was "
                    "restyled, relit, warped, or removed.")
    placement_plausible: bool = Field(
        description="True if the planter is grounded, plausibly scaled against the door, "
                    "beside the entrance, and not blocking it.")
    issues: list[str] = Field(description="Short phrases naming what's wrong. Empty if fine.")
    reason: str = Field(description="One sentence justifying the verdict.")

    @property
    def ok(self) -> bool:
        return self.product_faithful and self.scene_unchanged and self.placement_plausible

    @property
    def failure(self) -> str:
        """The dominant failure, named for the log. Ordered by how damning it is."""
        if not self.product_faithful:
            return "product not faithful"
        if not self.scene_unchanged:
            return "building altered"
        if not self.placement_plausible:
            return "implausible placement"
        return "none"


def _image_block(image_bytes: bytes, media_type: str = "image/jpeg") -> dict:
    b64 = base64.standard_b64encode(image_bytes).decode("utf-8")
    return {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{b64}"}}


def _ask(schema, images: list[tuple[bytes, str]], prompt: str):
    """Some images, one question, one typed answer via structured output.

    Images go in as a list because the reject gate needs three of them; the
    ordering is what the prompts mean by "the first image" etc, so it's
    load-bearing.
    """
    content = [_image_block(data, media_type) for data, media_type in images]
    content.append({"type": "text", "text": prompt})

    response = _client.beta.chat.completions.parse(
        model=config.MODEL,
        max_tokens=1024,
        messages=[{"role": "user", "content": content}],
        response_format=schema,
    )
    return response.choices[0].message.parsed


def score_frontage(image_bytes: bytes, venue_name: str) -> FrontageFit:
    """Rate how well a venue's frontage would suit a pair of planters. "Bare
    frontage" isn't in any metadata field, so this is the only way to check."""
    return _ask(
        FrontageFit,
        [(image_bytes, "image/jpeg")],
        f"""This is the street frontage of "{venue_name}", a small independent business in London.

Our client sells design-led outdoor planters that sit on the pavement beside a doorway.

Score how well this frontage would suit a planter, 0.0 to 1.0:
- 1.0: plain, hard-surfaced frontage with clear floor space beside the door and nothing there now
- 0.5: some space but cluttered, or partly obscured, or the pavement is very narrow
- 0.0: no usable floor space, already densely planted, scaffolded, or this isn't a shopfront at all

Penalise frontages that already have planters or greenery — they're not a prospect.
Be strict. A weak score with a clear reason is more useful to us than a generous one.""",
    )


def check_framing(image_bytes: bytes, venue_name: str, source: str = "Street View") -> FramingCheck:
    """Did we actually land a usable shot of the storefront? Runs on both
    capture paths (capture.py) — `source` is passed through because a Places
    photo is user-submitted and can be anything (food, an interior), not
    necessarily a frontage shot; a found bug had this hardcoded to "Street
    View" even for Places photos, and a food photo with the shop blurred
    behind it slipped through as a result. Less strict on camera angle than
    an earlier version — that strictness was really a workaround for a flat
    Pillow paste's inability to match perspective, and expired once the
    compositor went generative. See design.md §1/§4.
    """
    return _ask(
        FramingCheck,
        [(image_bytes, "image/jpeg")],
        f"""This image was captured from {source} and should show the entrance of
"{venue_name}" in London. Judge it on what it actually shows — do not assume it's a
frontage shot just because that's what it was meant to be.

Accept if ALL of these hold:
- the shopfront/entrance is the main subject of the photo, filling a reasonable part of
  the frame — not a blurred or incidental background behind something else (food, a
  product, a person's face, a menu, an interior)
- a shop entrance/doorway is clearly visible, and it plausibly belongs to this business
- we are looking at the frontage itself, roughly face-on to somewhat angled — an oblique
  view is fine as long as the entrance and the pavement beside it are both legible. Only
  reject on angle if the frontage is so edge-on that you couldn't say where the pavement
  in front of the door is.
- it is not badly occluded by vehicles, trees, or passers-by
- the ground/pavement immediately beside the door is visible, since that's where the
  planter will be placed

Reject if we're evidently looking at the road, a neighbouring building, a blank wall, an
interior, or a close-up of something else (food, a product, a person) with the shopfront
only incidentally visible behind it.

We composite the client's planter onto the pavement beside this entrance, so what matters
is that the doorway and the ground next to it are clearly visible AND are what the photo is
actually of. A rejection isn't a failure — it sends us to a fallback image source, or drops
the venue, either of which is the correct outcome for an unusable photo.""",
    )


def check_mockup(background: bytes, mockup: bytes, venue_name: str,
                 product: catalogue.Product) -> MockupCheck:
    """[4] The reject gate. Three images in, three answers out, verdict ANDed
    in code. Three images because "is the building unaltered?" is unanswerable
    against the mockup alone — needs the original frontage and the product
    reference too. See design.md §5.
    """
    with open(product.cutout, "rb") as f:
        reference = f.read()

    return _ask(
        MockupCheck,
        [(reference, "image/png"), (background, "image/jpeg"), (mockup, "image/jpeg")],
        f"""The FIRST image is our client's real product, photographed for their catalogue.
The SECOND image is the venue's real doorway exactly as we captured it, before any editing.
The THIRD image is a mockup we intend to send to the owner of "{venue_name}": that same
doorway, with that same product composited in beside the entrance. It was generated by an
image model, so it may have quietly changed things it was told not to.

Answer three questions about the THIRD image, comparing it against the first two. Be
strict — the cost of a bad mockup reaching a real business owner is far higher than the
cost of dropping a venue.

1. product_faithful — is the planter in the mockup recognisably the SAME product as the
   FIRST image? Compare form, materials, the weathered rust colour, the stepped
   two-box arrangement, and the planting including the palm. False if it has been
   redesigned, simplified, restyled, duplicated, or swapped for a generic planter. This is
   the client's actual catalogue product; a convincing planter that isn't THEIRS is a
   failure, not a success.

2. scene_unchanged — compare the THIRD image against the SECOND, closely. Is the building
   and everything else exactly as it was? The only permitted differences are the planter
   itself and the shadow it casts. False if the brickwork, windows, signage, lettering,
   door, pavement, sky, vehicles or people have been altered, restyled, relit, warped,
   added or removed. Look especially at signage and lettering — image models rewrite text
   without being asked, and the owner will notice their own shop name being wrong.

3. placement_plausible — does it look like it is really there? It should rest on the
   ground with a contact shadow consistent with the scene's light, sit beside the entrance
   rather than stranded mid-pavement, not block the door, and be plausibly sized: about
   {product.height_m}m tall, against a door of roughly 2m.

Judge it as the venue owner would: they know exactly what their own doorway looks like.""",
    )
