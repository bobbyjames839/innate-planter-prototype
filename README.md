# Planter mockup prototype

Turns a London venue into "your doorway, but with our client's planters". Runs on
a handful of venues in one bounded area, offline, and commits the results.

**Live viewer:** https://innate-planter-prototype.netlify.app

**The reasoning is in [`design.md`](design.md).** This file is just setup.

```
pipeline/   discovery(rank) → capture → generative composite → reject gate
web/        static before/after viewer
output/     committed results (venue.json, before.jpg, after.jpg per venue)
design.md   the thinking
```

## How it fits together

```
bounded area (400m circle)
  └─ Places searchNearby ─ chain blocklist ─ Street View thumbnail
       └─ vision: "bare frontage? fit 0-1" ── RANK all, attempt top N, log every reason
            └─ Street View metadata → real pano lat/lng
                 └─ heading = bearing(pano → venue), fov 60
                      └─ vision: "clear entrance, pavement visible?"
                           └─ fail → Places photo → skip
                                └─ generative composite: frontage + REAL product cutout
                                   │                     → gpt-image-1 images.edit
                                   └─ reject gate: product faithful? scene unchanged?
                                                   placement plausible?
                                                        └─ fail → drop (no retry)
                                                           pass → output/
```

Discovery **ranks**, it doesn't threshold — there's no minimum score, because
"bare frontage" is a subjective bar and an absolute pass/fail against it rejects
whole real high streets. The model still scores and explains every candidate; the
score decides order, not survival.

The composite is **generative, and reference-conditioned on the client's real
product cutout** — not on a text description. That distinction is the whole game:
prompting a model to "add a planter" invents a planter, while handing it the
actual product photo and saying "place *this*" doesn't. Fidelity comes from the
reference image; the prompt only handles placement and integration. design.md §4
argues this at length, including the non-generative version I built first and
threw away, and a cheaper compositor (Gemini 2.5 Flash Image) that was tried and
dropped on output quality.

Nothing is guaranteed by construction any more, so the **reject gate** does that
work instead: it sees the product reference, the original frontage *and* the
mockup, answers three questions (is it still their product, is the building still
theirs, does it look like it's really there), and the verdict is ANDed in code.
Fail any → the venue is dropped, no retry. design.md §5, including where it's
weak.

One product, the Corten steel steps — the only one of the brief's three reference
photos that yielded a clean cutout (see design.md §3).

The pipeline runs **offline**. The site displays committed results and calls
nothing on page load.

## Setup

Python 3.11+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # then fill it in
```

If `python` is not available on your machine, use `python3`.

### API keys

Both go in `.env`, which is gitignored. Never commit keys.

| Variable | What it's for |
|---|---|
| `GOOGLE_MAPS_API_KEY` | Places API (new), Street View Static API, Street View metadata — enable all three on the one key |
| `OPENAI_API_KEY` | Vision (`gpt-4o`): frontage scoring, framing checks, reject gate. **And the composite** (`gpt-image-1`): the generative step |

The compositing model is `IMAGE_MODEL` in `pipeline/config.py`, currently
`gpt-image-1` at `quality="high"`. It's on the OpenAI key purely so there's one
vendor and one key. Gemini 2.5 Flash Image was tried as a cheaper alternative and
dropped — cheaper per image, but visibly worse output on real venues. design.md §4
still argues you should probably split the compositor and the grader across
different model families eventually, just not for cost reasons.

Street View **metadata** requests are free. Images and Places calls are not, which
is why the search is bounded to one small area and candidate scoring is capped
(`MAX_CANDIDATES_SCORED` in `pipeline/config.py`).

### The product cutout

The pipeline needs one PNG:

```
assets/corten-steps.png
```

It must be **RGBA with a clean alpha** and must show the **complete product,
base included**. That second condition is load-bearing: the PNG is handed to the
compositing model as a reference image with the instruction "reproduce this", so
whatever it doesn't show, the model invents — and inventing is the one thing the
whole design exists to prevent. `python -m pipeline.run` refuses to start if it's
missing.

**Prepared by hand, once — not by the pipeline, and there's only one because
only one of the brief's three reference photos was actually usable as a cutout
source.** The white trough photo has a pedestrian walking directly in front of
it — background removal keeps foreground subjects, so every attempt kept the
person too. The black cylinder is cropped at the bottom of the frame — its base
never made it into the photo, so no tool recovers it. Only the Corten steps
photo is a clean, front-on, unoccluded shot. Full evidence and the reasoning
for going single-product rather than fighting the other two is in design.md §3.

The brief's three reference photos are committed at full resolution under
`assets/reference/`, extracted from the PDF — they're the source for the cutout,
and the record of why the other two didn't work.

The product's real dimensions live in `pipeline/catalogue.py` as `THE_PRODUCT`.
**The height is measured to the top of the palm, not the vessel** — the product
is sold planted up, so the piece is the box plus the palm in it. The committed
value is an estimate (`confidence="rough"`, ±25%, method in design.md §3). It
now feeds the compositing instruction and the gate's scale question as prose
("about 2.3m, against a door of roughly 2m") rather than driving a pixel scale
chain, which makes a ±25% error much less violent than it used to be — but one
spec sheet from the client still replaces it with a fact.

## Run it

```bash
set -a && source .env && set +a
.venv/bin/python -m pipeline.run
```

Writes per venue to `output/<slug>/`:

- `before.jpg` — the captured frontage
- `after.jpg` — the generated mockup
- `venue.json` — location, fit score and rank reason, camera heading, the
  compositing method and model, and the reject gate's three answers with its
  reasoning

plus:

- `output/index.json` — the full decision log, kept and dropped alike
- `output/venues.md` — the venue table design.md needs (name, address, postcode,
  fit, gate verdict, rejects), generated rather than hand-transcribed

Expect it to reject some venues. That's the system working, not failing; the log
says why for each one.

## View it

```bash
python -m http.server 8000     # from the repo root, then open localhost:8000/web/
```

Deployed at https://innate-planter-prototype.netlify.app (Netlify; `netlify.toml`
redirects `/` to the viewer). `vercel.json` is also present and would work
identically on Vercel. Either way: `/output/index.json` is read directly, no build
step, no framework, no runtime.

## Assumptions

- **One bounded area, 400m.** Currently Belgravia (Elizabeth Street) — boutiques
  and galleries rather than cafes/restaurants, so less frontage clutter (outdoor
  seating, A-boards) than the areas tried first. Change `AREA_NAME` /
  `AREA_CENTER` / `AREA_RADIUS_M` in `pipeline/config.py`; the area is a config
  value, not a code change.
- **"Independent" = not on a ~35-name blocklist.** Crude on purpose; design.md §1.
- **Discovery ranks, it doesn't threshold.** There is no minimum fit score, on
  purpose — design.md §1 explains why an absolute bar returned zero venues.
- **The composite is generative**, and therefore nothing is guaranteed unaltered
  by construction — the reject gate checks instead. A generative edit re-renders
  the whole frame, so "the building is unchanged" means "not noticeably changed",
  not "identical". Observed in practice: an early mockup silently lost Google's
  attribution watermark and the gate passed it. design.md §4 and §6 — read those
  before repeating "the building is untouched" to anyone.
- **The product height in `catalogue.py` is an estimate** read off the reference
  photo, not a measurement. It's prompt guidance now rather than a multiplier,
  but confirm it.
- **One product, not three.** Two of the brief's reference photos weren't usable
  as cutout sources — see design.md §3. The cutout is a hand-prepared asset, not
  a pipeline stage.
- **Street View imagery is Google's**, and this is a prototype. A production system
  at 5,000 venues/week needs owned or licensed capture — design.md §6, which is
  the section worth reading before anyone plans a rollout.
