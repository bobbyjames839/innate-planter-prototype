# Planter mockup prototype

Turns a London venue into "your doorway, but with these planters". Runs on
a handful of venues in one bounded area, offline, and commits the results.

**Live viewer:** https://innate-planter-prototype.netlify.app

```
pipeline/   discovery(rank) → capture → generative composite → reject gate
web/        static before/after viewer
output/     committed results (venue.json, before.jpg, after.jpg per venue)
```

```
bounded area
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
| `OPENAI_API_KEY` | `gpt-4o` (vision: scoring, framing, reject gate) and `gpt-image-1` (the composite) |

### The product cutout

The pipeline needs one PNG: `assets/corten-steps.png` — RGBA, clean alpha, showing
the complete product including its base. `python -m pipeline.run` refuses to start
if it's missing. Prepared by hand, once: of the three reference photos only
the Corten steps shot is clean enough to condition on, so one product is reused
across all venues. The original product reference photos are kept under
`assets/reference/`.

## Run it

```bash
set -a && source .env && set +a
.venv/bin/python -m pipeline.run
```

Writes per venue to `output/<slug>/`: `before.jpg`, `after.jpg`, `venue.json`
(location, fit score, camera heading, compositing method, reject gate verdict).
Plus `output/index.json` (the full decision log) and `output/venues.md` (the
venue table, generated rather than hand-transcribed).

Expect it to reject some venues — that's the system working, not failing; the
log says why for each one.

## View it

```bash
python -m http.server 8000     # from the repo root, then open localhost:8000/web/
```

Deployed at https://innate-planter-prototype.netlify.app (Netlify; `netlify.toml`
redirects `/` to the viewer). Static files, `/output/index.json` read directly,
no build step, no framework, no runtime.
