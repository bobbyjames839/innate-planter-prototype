"""The client's product asset.

Of the brief's three reference photos, only the Corten steps shot is a clean,
front-on, unoccluded source for a cutout (the trough photo has a person in
front of it; the cylinder is cropped at its base). So there's one prepped
asset, not three, reused across all venues — product PLACEMENT is what's
being tested, not product SELECTION. See design.md §3.

The cutout must show the COMPLETE product, base included — it's handed to the
compositor as "reproduce this", so whatever it doesn't show, the model invents.
"""

import dataclasses
import os

from . import config


@dataclasses.dataclass(frozen=True)
class Product:
    key: str
    name: str
    cutout: str
    height_m: float       # real height of everything in the cutout, base to tip
    wall_length_m: float   # how much frontage it occupies along the wall
    depth_m: float          # how far it projects OUT from the wall into the walkway
    confidence: str         # "good" | "rough" | "weak" — how far to trust height_m
    description: str        # style/material context for the placement prompt


# ROUGH confidence, +/-25%: no reference object is co-planar with the product
# in its source photo, so height/depth are estimated off cafe chairs and a
# flight of steps in the background. These now feed prose in two prompts
# (generate.py's instruction, vision.check_mockup) rather than a pixel-scale
# chain, so the error is guidance, not a multiplier. wall_length_m (runs along
# the wall) vs depth_m (projects into the walkway) are kept separate because
# conflating them into one footprint figure caused false "doesn't fit"
# rejections. One spec sheet from the client replaces both with facts.
THE_PRODUCT = Product(
    key="corten-steps",
    name="Corten steel steps",
    cutout=os.path.join(config.ASSETS_DIR, "corten-steps.png"),
    height_m=2.30,
    wall_length_m=1.10,   # the box pair's combined length along the frontage
    depth_m=0.42,          # how far it projects into the walkway, flush to a wall
    confidence="rough",
    description=(
        "A stepped pair of Corten steel boxes in warm weathered rust, planted with a "
        "young fan palm reaching well above the boxes, plus low flowering planting on the "
        "lower step. Architectural and sculptural — it reads as a deliberate design feature, "
        "not decoration. Sits FLUSH AGAINST a wall to one side of an entrance — it does not "
        "need to stand freely in open floor space, and its full length runs along the wall, "
        "not out into the walkway. Looks best against brick, stone, or period frontage where "
        "the rust tone has something to talk to."
    ),
)


def missing_cutouts() -> list[Product]:
    return [] if os.path.exists(THE_PRODUCT.cutout) else [THE_PRODUCT]
