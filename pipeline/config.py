"""Constants for the pipeline. Everything tunable lives here."""

import os

# --- Search area -------------------------------------------------------------
# Bounded to one small area for cost control. Moved twice: Shoreditch ->
# Primrose Hill -> Marylebone -> Belgravia (Elizabeth Street), each time to
# get away from frontage clutter (outdoor seating, A-boards, existing
# planters) rather than a code fix. See design.md §1.
AREA_NAME = "Belgravia (Elizabeth Street), London"
AREA_CENTER = (51.4934, -0.1494)
AREA_RADIUS_M = 400

# Independence test is a hardcoded blocklist. Crude on purpose — a prototype
# on 3 venues doesn't need a franchise-registry lookup. See design.md §1.
CHAIN_BLOCKLIST = {
    "pret", "pret a manger", "costa", "costa coffee", "caffe nero", "cafe nero",
    "starbucks", "gail's", "gails", "greggs", "leon", "itsu", "wasabi",
    "toni & guy", "toni and guy", "supercuts", "regis", "franco manca",
    "honest burgers", "dishoom", "wagamama", "nando's", "nandos", "pizza express",
    "byron", "eat", "paul", "ole & steen", "joe & the juice", "black sheep coffee",
    "mcdonald's", "mcdonalds", "kfc", "burger king", "subway", "wetherspoon",
    "wetherspoons", "jd wetherspoon",
    # Department stores: Places returns these for `includedTypes: [restaurant]`
    # because they contain restaurants.
    "selfridges", "marks & spencer", "marks and spencer", "m&s", "john lewis",
    "harvey nichols", "fenwick", "debenhams", "waitrose", "sainsbury", "tesco",
    # Specialty coffee/food groups — small enough to feel independent, chains.
    "watchhouse", "watch house", "blank street", "grind", "notes", "kaffeine",
    "monmouth", "flat iron", "lina stores", "granger & co", "granger and co",
    "sunday in brooklyn", "boxcar", "le pain quotidien", "gordon ramsay",
}

VENUE_TYPES = ["cafe", "hair_salon", "restaurant"]

# --- Models ------------------------------------------------------------------
# Vision judgement: needs image input + structured-output (json_schema) support.
MODEL = "gpt-4o"

# Compositing model. Same OpenAI key as vision — one vendor, one key. A
# cheaper alternative (Gemini 2.5 Flash Image) was tried and dropped on output
# quality; see design.md §4.
IMAGE_MODEL = "gpt-image-1"

# Discovery RANKS, it does not threshold — no MIN_FIT_SCORE. "Bare frontage"
# is a subjective bar; an absolute pass/fail against it rejects whole real
# high streets. The score decides order, not survival. See design.md §1.
MAX_CANDIDATES_SCORED = 20   # how many we score; caps the vision spend

# How many top-ranked candidates we actually attempt. Attrition between here
# and a sendable image is real (Street View framing failures, gate rejects),
# so this is higher than TARGET_VENUES. See design.md §1/§5.
ATTEMPT_TOP_N = 12
TARGET_VENUES = 3   # what we're aiming to commit

# Cap on gpt-image-1 calls per run — the expensive step. Buffer above
# TARGET_VENUES because the reject gate genuinely rejects real venues; see
# design.md §5.
MAX_GENERATION_ATTEMPTS = 10

# --- Street View capture -----------------------------------------------------
FOV = 60           # lower = tighter crop on the doorway
PITCH = 5          # slight up-tilt; shopfronts sit above the camera's eyeline
IMAGE_SIZE = (640, 640)

# --- Compositing -------------------------------------------------------------
# No pixel-scale constants — the model is shown the product's real dimensions
# and the door in the same frame, and judges the ratio itself. See generate.py.
# The product and its dimensions live in catalogue.py.

# --- Paths -------------------------------------------------------------------
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DIR = os.path.join(ROOT, "output")
ASSETS_DIR = os.path.join(ROOT, "assets")


def google_api_key() -> str:
    key = os.environ.get("GOOGLE_MAPS_API_KEY")
    if not key:
        raise RuntimeError("GOOGLE_MAPS_API_KEY is not set. See README.")
    return key


def openai_api_key() -> str:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise RuntimeError("OPENAI_API_KEY is not set. See README.")
    return key
