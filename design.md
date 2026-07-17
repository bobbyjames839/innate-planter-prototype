# design.md

Turns a London venue's frontage into "your doorway, with our client's
planters" — end to end on 3 venues, offline, committed to `output/`.

---

## 1. Getting the frontage image

**Framing from a location.** Fetching Street View at the venue's own lat/lng
with a default heading points the camera down the road — venue coordinates
and camera coordinates aren't the same place. Fix, two calls:

1. Street View **metadata** endpoint → the pano's actual road position + `pano_id`.
2. **Bearing(pano → venue)** as the heading:
   `theta = atan2(sin(dlon)*cos(phi2), cos(phi1)*sin(phi2) - sin(phi1)*cos(phi2)*cos(dlon))`

Then the Static API at that heading, `fov=60`, slight up-pitch.

**Wrong-way handling.** Geocodes are wrong often enough to matter (rooftop
centroids, the unit next door), so every frame goes through a VLM
accept/reject: clear entrance, pavement visible, not badly occluded. Reject →
fall back to the venue's Google **Places business photo** (same check — it's
user-submitted and can be anything, so this is what catches an unusable one).
Both fail → skip, logged with a reason. A website `og:image` fallback would
be a reasonable third rung; not built, marginal gain at 3-venue scale.

**Imagery rights.** Street View imagery is Google's; the Maps Platform ToS
restricts modification/redistribution outside a Google Maps context — a
composited image emailed to a prospect is exactly that, commercially. It also
requires attribution to stay on the image, and a real finding here: the
compositor silently erased Google's watermark on one run, unasked. That's
worse than it sounds — it doesn't just risk breaching the ToS, it hides the
breach, since the output stops looking like Street View. Separately, we're
depicting someone's property commercially, attached to their name, without
their involvement — GDPR-adjacent once it's in a sales email, even where not
unlawful outright. Fine for a 3-venue pilot; at volume, needs commissioned or
licensed capture, or asking the venue directly.

---

## 2. Compositing the planters

**Scale from a reference object.** No pixel-measurement chain. The model gets
the frontage and the product cutout together, the product's real dimensions
in prose ("~2.3m tall, against a door of ~2m"), and judges the ratio itself
against the door in frame — the same reference a person would use. An earlier
version built the pixel chain (measure door → px/metre → scale) instead, and
it was worse: every hand-measured assumption compounded, when the model could
already see the door and compare directly.

**Staying faithful to the reference, not reinterpreted.** The core decision:
**reference-condition on the client's real product cutout, not a text
description.** `gpt-image-1` (`images.edit`, `input_fidelity="high"`) gets the
actual product photo as a second input image and is told to place *that* —
fidelity comes from the reference pixels, not the prompt. "Add a planter"
invents one; "place this one" doesn't. Only one of the brief's three
reference photos (the Corten steel steps) was clean enough to use as a cutout
source — the trough has a person in front of it, the cylinder is cropped at
its base — so one product, prepped once by hand, reused across venues. That's
asset prep, not a gap in automation: the brief asks for automated venue/
framing selection, not automated product selection from a range.

**Rejection criteria.** A three-question VLM gate runs on every generation,
given the product reference, the original frontage, *and* the mockup:

- `product_faithful` — same product (form, material, colour, shape), not
  redesigned or substituted.
- `scene_unchanged` — everything but the planter and its shadow untouched.
  Checks signage/lettering specifically — image models rewrite text unasked.
- `placement_plausible` — grounded, correctly scaled, beside the entrance,
  not blocking it.

Verdict is **ANDed in code, not decided by the model.** Fail any → drop, no
retry — re-rolling a stochastic model until it passes its own check is
shopping for a verdict, not correcting anything. This is the bar for "should
never reach a venue owner": wrong product, a visibly altered building, or
implausible placement.

Known weakness: catches gross edits, not subtle drift (the watermark case
above passed as `scene_unchanged: true`). Worth adding a mechanical check
(embedding similarity / pixel-diff) and calibrating against human labels
before trusting it unsupervised — reasonable at 3 venues, not at 5,000/week.

---

## 3. Choosing the venues

Automated: Google Places `searchNearby`, bounded to a small area (cost),
filtered by a hardcoded chain blocklist (crude — catches named brands, not
ones nobody thought of), then every candidate's Street View thumbnail is
scored 0–1 for "bare frontage" by a VLM, reason logged either way.

**Accept/reject bar: rank, don't threshold.** No minimum score. An earlier
absolute cutoff (0.5 + hard drop on "already planted") returned **zero**
sendable venues on real high streets — too strict a bar on a subjective
judgement. Ranking keeps the model's judgement doing real work without
letting it zero the output: the score decides order, not survival. Top N
attempted; the rest logged as ranked-out.

**Venues selected:**

| Venue | Address | Postcode | Fit | Why it was picked |
|---|---|---|---|---|
| Tomtom Coffee House | 114 Ebury St, Elizabeth St, London SW1W 9QD, UK | SW1W 9QD | 0.50 | Some space near the entrance, but existing seating and a small planter. |
| Wild by Tart | 3-4 Eccleston Yards, London SW1W 9AZ, UK | SW1W 9AZ | 0.50 | Some space beside the door but cluttered. |
| The Thomas Cubitt Pub Belgravia | 44 Elizabeth St, London SW1W 9PA, UK | SW1W 9PA | 0.50 | Existing seating and a narrow pavement, limiting space. |

**Rejected, a sample** (full log: `output/index.json`):

| Venue | Stage | Reason |
|---|---|---|
| Peggy Porschen Belgravia | ranked out — fit 0.00 | Densely planted with existing planters. |
| KFC Victoria Station | ranked out — fit 0.00 | Station interior, not a shopfront. |
| Harry's Victoria | framing (both sources) | Van-occluded Street View; Places photo was an interior. |
| McDonald's, Wetherspoons | not attempted | Ranked into the top 12, never reached (cap hit at 3). Should've been chain-blocklisted, weren't — found via this log, fixed after. A hand-written blocklist only catches brands its author remembered. |

---

## What I'd do next

Harden the reject gate (mechanical checks + human-label calibration); split
compositor and grader across model vendors (both OpenAI currently); benchmark
compositors on fidelity/drift rather than picking on key-management
convenience; `og:image` capture fallback; brand-frequency clustering instead
of a hand-written blocklist; settle imagery licensing before any real volume.

## What I deliberately didn't build

No retries, caching, queues, database, config system, auth — cost without
benefit at 3 venues. No product-selection logic (moot with one usable asset).
Biggest cut: a full non-generative compositor (measure door → scale → paste →
drawn shadow), dropped once reference-conditioned generation proved more
faithful in the way that matters and far more convincing — visible only after
building it and looking at the output.
