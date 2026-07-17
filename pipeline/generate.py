"""Stage 3: composite the client's product into the frontage. One generative call.

Reference-conditioned on the real product cutout, not a text description — the
model is handed the actual product photo and told to place THAT, so fidelity
comes from the reference image, not the prompt. `input_fidelity="high"` keeps
gpt-image-1 from re-imagining the frontage. The reject gate (vision.py) is what
catches it if generation drifts anyway. See design.md §4 for the full argument,
including why a flat Pillow paste was tried first and dropped, and why Gemini
2.5 Flash Image was tried as a cheaper alternative and dropped on quality.
"""

import base64
import io

from openai import OpenAI
from PIL import Image

from . import catalogue, config, vision

_client = OpenAI()


def _instruction(product: catalogue.Product) -> str:
    """The edit instruction. Placement is asked for, not computed — the model
    can see the doorway, so it judges scale/position itself rather than a
    hand-built pixel-scale chain. See design.md §4."""
    return f"""The first image is the street frontage of a small independent business in London.
The second image is a product photograph, cut out on a transparent background.

Place the product from the second image onto the pavement in the first image, beside the
entrance, as if it had really been installed there and photographed.

THE PRODUCT — reproduce it exactly as shown in the second image. This is a real product from
a real catalogue: {product.description} Keep its true shape, proportions, material, rust
colour and planting. Do not redesign it, do not substitute a generic planter, and do not
change how many pieces there are.

SIZE — it stands about {product.height_m}m tall to the top of the palm, runs about
{product.wall_length_m}m along the wall, and projects about {product.depth_m}m out from the
wall. Judge this against the entrance door beside it, which is about 2m tall.

POSITION — on the ground, flush against the building line, immediately beside the entrance
so that it dresses the doorway. Not stranded in the middle of the pavement, not at the far
end of the frontage, and not blocking the door or the walking route.

INTEGRATION — this is the part that has to convince. Match the frontage's own perspective,
camera angle and lighting. Give it a contact shadow where it meets the ground, falling the
way every other shadow in the scene falls. It must read as photographed, not pasted.

LEAVE EVERYTHING ELSE EXACTLY AS IT IS. The building, its brickwork, windows, signage,
lettering, door, the pavement, the sky, parked cars, people — all unchanged, same colours,
same detail, same framing. The only difference between the input photograph and your output
is that the product is now standing beside the entrance, plus the shadow it casts. Do not
tidy, restyle, relight or improve the building. Do not add any other object.

SIGNAGE IS OFF LIMITS. Every letter, word and logo on the shopfront — the fascia sign, any
window lettering, any menu boards — must be pixel-for-pixel the same text in the same font in
the same place as the first image. Do not re-render, re-draw, sharpen, straighten or
"improve" any text anywhere in the frame, even if it looks imperfect in the original. Treat
all lettering as a fixed, untouchable layer underneath your edit."""


def _canvas_size(width: int, height: int) -> str:
    """Nearest size gpt-image-1 supports (square, 3:2, 2:3)."""
    ratio = width / height
    if ratio > 1.2:
        return "1536x1024"
    if ratio < 0.83:
        return "1024x1536"
    return "1024x1024"


def build(background: bytes, venue_name: str, log) -> tuple[bytes, dict] | None:
    """Generate the mockup, then run it past the reject gate. [3] + [4].

    One generation, one gate check, no retry loop — see design.md §5 for why.

    Returns (jpeg, metadata) or None.
    """
    product = catalogue.THE_PRODUCT
    original = Image.open(io.BytesIO(background))

    with open(product.cutout, "rb") as f:
        cutout_bytes = f.read()

    response = _client.images.edit(
        model=config.IMAGE_MODEL,
        image=[
            ("frontage.jpg", background, "image/jpeg"),
            ("product.png", cutout_bytes, "image/png"),
        ],
        prompt=_instruction(product),
        size=_canvas_size(original.width, original.height),
        input_fidelity="high",
        quality="high",
        output_format="jpeg",
    )

    rendered = base64.b64decode(response.data[0].b64_json)

    # Resized back to the captured frontage's own resolution so before/after
    # share a resolution.
    resized = Image.open(io.BytesIO(rendered)).convert("RGB").resize(
        original.size, Image.LANCZOS)
    buffer = io.BytesIO()
    resized.save(buffer, "JPEG", quality=90)
    mockup = buffer.getvalue()

    gate = vision.check_mockup(background, mockup, venue_name, product)
    if not gate.ok:
        log.reject(venue_name, f"gate: {gate.failure}", gate.reason)
        return None

    log.keep(venue_name, "sendable", gate.reason)
    return mockup, {
        "product": {"key": product.key, "name": product.name, "height_m": product.height_m},
        "method": "reference-conditioned generative composite",
        "model": config.IMAGE_MODEL,
        "gate": {
            "product_faithful": gate.product_faithful,
            "scene_unchanged": gate.scene_unchanged,
            "placement_plausible": gate.placement_plausible,
            "issues": gate.issues,
            "reason": gate.reason,
        },
    }
