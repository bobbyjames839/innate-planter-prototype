# design.md

A prototype that turns a London venue's frontage into "your doorway, with our
client's planters" — end to end on 3 venues, offline, committed to `output/`.

---

## 1. Getting the frontage image

**Deriving a usable framing from a location.** Fetching Street View at the
venue's own lat/lng and using the default heading points the camera down the
middle of the road — the venue's coordinates and the camera's coordinates are
different places. Fix: two calls.

1. The Street View **metadata** endpoint returns the pano's *actual* position
   on the road (not what was asked for) plus a `pano_id`.
2. **Bearing from that pano position to the venue** becomes the heading:
   ```
   theta = atan2( sin(dlon)*cos(phi2),
                  cos(phi1)*sin(phi2) - sin(phi1)*cos(phi2)*cos(dlon) )
   ```
   Then the Static API at that heading, `fov=60`, slight up-pitch.

**When the imagery faces the wrong way or doesn't show the entrance.** The
bearing is only as good as the venue's geocode, which is wrong often enough to
matter (rooftop centroids, the unit next door). So every captured frame goes
through a VLM accept/reject: clear entrance, pavement beside it visible, not
badly occluded. On reject: fall back to the venue's **Google Places business
photo**, same accept/reject check (user-submitted, so it can be anything —
food, an interior — and this check is what catches that). If both fail: skip
the venue, logged with a reason. A website `og:image` fallback is a reasonable
third rung, described but not built — a scrape/parse per venue for marginal
gain at 3-venue scale.

**Imagery rights — my written position.** Street View imagery is Google's,
licensed through the Maps Platform ToS, and that licence is narrower than this
use case: it restricts modification and redistribution outside a Google Maps
context, and a composited image emailed to a prospect is exactly that,
commercially. It also requires attribution to remain on the image — and a real
finding from this build is that the generative compositing step (§2) silently
erased Google's watermark on one run, without being asked to. That's worse
than it sounds: it doesn't just risk breaching the ToS, it makes the breach
invisible, because the output no longer looks like Street View. Separately:
we're depicting someone's real property, commercially, attached to their name,
without their involvement — not straightforwardly unlawful (UK law is relaxed
about photographing buildings from public land) but GDPR-adjacent once it's
attached to a named business in a sales email. For a 3-venue pilot this is a
bounded, acceptable risk. At volume it isn't: the real answer is commissioned
or licensed capture, or asking the venue directly — which also produces better
input images and turns the privacy question into a consented one.

---

## 2. Compositing the planters

**Estimating real-world scale from a reference object.** No pixel-measurement
chain. The compositing model is given the frontage and the product cutout in
the same call, told the product's real dimensions in prose ("about 2.3m tall,
against a door of roughly 2m"), and asked to judge the ratio itself — using the
door in the frame as the reference object, the same way a person would. An
earlier version of this pipeline *did* build the pixel chain (measure the door
→ px-per-metre → scale the cutout) and it was worse: every hand-measured
assumption (door height, product height) compounded into a harder failure than
letting a model that can already see the door make the comparison directly.

**Keeping the product faithful rather than letting the model reinterpret it.**
This is the central decision of the build: **reference-condition on the
client's real product cutout, not a text description.** The compositing model
(`gpt-image-1`, `images.edit`, `input_fidelity="high"`) is handed the actual
product photo as a second input image and told to place *that* — fidelity
comes from the reference pixels, not the prompt. Prompting "add a planter"
invents a planter; handing over the real photo and saying "place this one"
doesn't. Of the brief's three reference photos, only the Corten steel steps
shot was clean enough to use as a cutout source (the white trough has a person
in front of it; the black cylinder is cropped at its base) — so one product,
prepped once by hand, reused across all three venues. This is asset prep, not
a gap in automation: the brief asks for automated venue/framing selection, not
automated product selection from a range.

**Rejection criteria.** A three-question VLM gate (`vision.check_mockup`) runs
on every generation, given the product reference, the original frontage, *and*
the mockup — "is the building unaltered" is unanswerable from the mockup
alone. It asks, and answers independently:

- `product_faithful` — recognisably the same product (form, material, colour,
  the stepped two-box shape, the palm), not redesigned or substituted.
- `scene_unchanged` — the building and everything else exactly as it was,
  bar the planter and its shadow. Explicitly checks signage/lettering, since
  image models rewrite text unasked and an owner notices their own shop name
  being wrong fastest.
- `placement_plausible` — grounded, correctly scaled, beside the entrance,
  not blocking it.

The verdict is **ANDed in code, not decided by the model** — a gate that lets
the thing being graded decide if it passed isn't a gate. Fail any → drop, no
retry: re-rolling a stochastic model until it passes its own check is shopping
for a verdict, not correcting anything. This is what should never reach a
venue owner: a wrong product, a visibly altered building, or an implausible
placement — anything a careful look at their own doorway would catch.

Known weakness: it catches gross edits, not subtle global drift (the watermark
case above passed cleanly as `scene_unchanged: true`). Worth hardening with a
mechanical check (embedding similarity / pixel-diff) and calibration against
human labels before trusting it unsupervised — not built here, reasonable at 3
venues, not at 5,000/week.

---

## 3. Choosing the venues

Automated, not curated: Google Places `searchNearby`, bounded to a small area
(cost control), filtered by a hardcoded chain blocklist (crude — catches named
brands, not ones nobody thought of; brand-frequency clustering is the real
answer at scale), then every surviving candidate's Street View thumbnail is
scored 0–1 for "bare frontage" by a VLM, with a reason logged either way.

**Accept/reject bar: rank, don't threshold.** No minimum fit score. An earlier
version had one (0.5, plus a hard drop on "already planted") and it returned
**zero** sendable venues on real high streets — "bare frontage" is a rare,
subjective bar, and an absolute cutoff against it rejects whole streets,
including venues that were merely the least-bare of a workable set. Ranking
keeps the model's judgement doing real work (it still scores and explains
every candidate) without letting it zero the output — the score decides
order, not survival. Top N are attempted; the rest are logged as ranked-out.

**Venues selected** (from `output/venues.md`, generated by the run, not
hand-transcribed):

| Venue | Address | Postcode | Fit | Why it was picked |
|---|---|---|---|---|
| Tomtom Coffee House | 114 Ebury St, Elizabeth St, London SW1W 9QD, UK | SW1W 9QD | 0.50 | There's some space near the entrance, but it already has seating and a small planter. |
| Wild by Tart | 3-4 Eccleston Yards, London SW1W 9AZ, UK | SW1W 9AZ | 0.50 | There is some space beside the door but it appears cluttered. |
| The Thomas Cubitt Pub Belgravia | 44 Elizabeth St, London SW1W 9PA, UK | SW1W 9PA | 0.50 | The frontage has existing seating and a narrow pavement, limiting space for planters. |

**A sample of what was rejected, and why** (full log: `output/index.json`):

| Venue | Stage | Reason |
|---|---|---|
| La Poule Au Pot | ranked out — fit 0.20 | Frontage already occupied with planters and seating. |
| Peggy Porschen Belgravia | ranked out — fit 0.00 | Densely planted with existing planters and decorations. |
| KFC Victoria Station | ranked out — fit 0.00 | Station interior, not a shopfront with exterior pavement space. |
| Eccleston Yards | street view framing | Focus is on the street, not a specific entrance. |
| Harry's Victoria | street view + places photo framing | Entrance occluded by a van; Places photo was a dining-room interior. |
| McDonald's, Wetherspoons | not attempted | Ranked into the top 12 but never reached (attempt cap hit at 3 committed). Both should have been chain-blocklisted and weren't — found via this log, fixed after the fact. Didn't affect the 3 committed venues, but a real gap in a hand-written list: it only catches brands its author remembered. |

---

## What I'd do next

- Harden the reject gate (mechanical checks + human-label calibration).
- Split the compositor and the grader across different model vendors —
  currently both are OpenAI.
- Benchmark compositors on fidelity/drift (gpt-image-1 vs Nano Banana vs Flux
  Kontext) rather than picking on key-management convenience.
- Website `og:image` capture fallback; brand-frequency clustering instead of
  a hand-written chain blocklist.
- Settle imagery licensing before any real volume — a commercial
  conversation, not an engineering one.

## What I deliberately didn't build

No retries, caching, queues, database, config system, auth — cost without
benefit at 3 venues. No product-selection logic (moot with one usable asset).
The biggest cut: an entire working non-generative compositor (measure the
door in pixels → scale → paste → drawn shadow), deleted once a generative,
reference-conditioned approach proved both more faithful in the way that
matters and far more convincing — the paste was perfectly faithful and
perfectly unconvincing, and that trade only became visible by building it and
looking at the output.
