# design.md

A prototype that turns a London venue frontage into "your doorway, with our
client's planters". Runs offline, commits to `output/`; the site is a dumb
viewer. Below is an outline of what was built and why — expand where useful.

---

## 1. Venue discovery — rank, don't threshold

- Places API `searchNearby`, bounded to a small area (Belgravia / Elizabeth
  Street currently — moved twice before this, each time away from frontage
  clutter: outdoor seating, A-boards, existing planters. Cost reason too:
  unbounded search = unbounded spend).
- "Independent" = a hardcoded chain blocklist. Crude on purpose — catches
  what it was told to, not brands nobody thought of (found live: department
  stores and a specialty coffee chain slipped through until added by name).
  At scale: brand-frequency clustering instead.
- "Bare frontage" isn't in any metadata — a VLM scores a Street View
  thumbnail, `fit 0-1 + reason`.
- **Ranks, doesn't threshold.** No minimum score. An earlier absolute cutoff
  (0.5 + hard-drop on "already planted") returned 0 sendable venues across
  real high streets — too strict a bar on a subjective judgement. Ranking
  keeps the model's judgement in the loop without letting it zero the output.
- Output: `output/venues.md`, generated per run, not hand-written.

### Venues selected

| Venue | Address | Postcode | Fit | Why it was picked |
|---|---|---|---|---|
| Tomtom Coffee House | 114 Ebury St, Elizabeth St, London SW1W 9QD, UK | SW1W 9QD | 0.50 | There's some space near the entrance, but it already has seating and a small planter. |
| Wild by Tart | 3-4 Eccleston Yards, London SW1W 9AZ, UK | SW1W 9AZ | 0.50 | There is some space beside the door but it appears cluttered. |
| The Thomas Cubitt Pub Belgravia | 44 Elizabeth St, London SW1W 9PA, UK | SW1W 9PA | 0.50 | The frontage has existing seating and a narrow pavement, limiting space for planters. |

### Mockups that passed the gate

| Venue | Product | Method | Gate verdict |
|---|---|---|---|
| Tomtom Coffee House | Corten steel steps | reference-conditioned generative composite | The planter matches the original product, the scene is unchanged, and the placement is plausible without blocking the entrance. |
| Wild by Tart | Corten steel steps | reference-conditioned generative composite | The planter matches the original product, the scene remains unchanged apart from the planter, and its placement is plausible and appropriately scaled against the door. |
| The Thomas Cubitt Pub Belgravia | Corten steel steps | reference-conditioned generative composite | The mockup accurately depicts the client's planter without altering the scene, and the placement is realistic and appropriate. |

### Rejected, and why (a sample — full log in `output/index.json`)

| Venue | Stage | Reason |
|---|---|---|
| La Poule Au Pot | ranked out — fit 0.20 | Frontage already occupied with planters and seating. |
| Peggy Porschen Belgravia | ranked out — fit 0.00 | Densely planted with existing planters and decorations. |
| KFC Victoria Station | ranked out — fit 0.00 | Station interior, not a shopfront with exterior pavement space. |
| Eccleston Yards | street view framing | Focus is on the street, not a specific entrance. |
| Harry's Victoria | street view + places photo framing | Entrance occluded by a van; Places photo was a dining room interior, not the entrance. |
| McDonald's, Wetherspoons | not attempted | Ranked in the top 12 but never reached — attempt cap hit at 3 committed venues. Both should have been chain-blocklisted and weren't; found via this log and fixed after the run (see `config.CHAIN_BLOCKLIST`) — didn't affect the 3 committed venues, but a real gap in a hand-written list, same argument as the department-store finding above. |

## 2. Frontage capture

- Naive Street View (venue lat/lng, default heading) points at the road, not
  the shopfront — venue coordinates != camera coordinates.
- Fix: Street View **metadata** call for the camera's real position, then
  **bearing(camera -> venue)** as the heading. Then Static API at that
  heading, `fov=60`, slight up-pitch.
- `source=outdoor` matters — without it the metadata endpoint can hand back
  an indoor photosphere as the "nearest" pano.
- VLM accept/reject on the frame: clear entrance, pavement visible, not
  badly occluded. Deliberately not strict on camera angle any more — that
  strictness existed to protect a flat-paste compositor that no longer
  exists (see §4).
- Fallback: Street View -> Places business photo -> drop, logged. A found
  bug: the framing check used to assume "this is Street View" even for
  Places photos (which are user-submitted and can be anything — food,
  interiors); fixed by passing the actual source into the prompt.
- Not built: website `og:image` fallback — a scrape/parse per venue, marginal
  gain at this scale.

## 3. Product asset

- Of the brief's 3 reference photos, only the Corten steps shot is usable as
  a cutout source (the trough photo has a person in front of it; the
  cylinder is cropped at its base — no segmentation recovers that).
- Decision: one product, prepped once, offline, reused across venues.
  Product *placement* is what's being tested, not product *selection* from
  a range.
- Cutout must show the complete product, base included — it's the reference
  image handed to the compositor as "reproduce this"; anything it doesn't
  show, the model invents.
- At scale: Grounded-SAM (text-prompted segmentation) instead of manual
  cutout prep; ideally the client just supplies packshots.

## 4. Compositing — and why generative

- **Tried first and dropped: a flat Pillow paste** (cutout -> measure door
  in pixels -> scale -> paste at a ground anchor -> drawn shadow). Faithful
  by construction, but always reads as stuck-on — can't match scene
  lighting/perspective. Cost several real bugs (scale chain compounding
  estimates, a mismeasured product height, a mixed-up wall-length/depth
  figure) before being scrapped in favour of generation.
- **The actual risk with "just generate":** prompt-only generation invents
  a planter that isn't the client's ("add some planters" != their product).
- **The fix: reference-condition on the real product cutout, not a text
  description.** The model gets handed the actual product photo and told to
  place *that*. Fidelity comes from the reference image, not the prompt.
  This is the central, defensible decision of the build.
- Mechanism: one call to `gpt-image-1` (`images.edit`), frontage + product
  cutout as reference images, `input_fidelity="high"`, a detailed placement
  instruction (product fidelity, real-world scale in prose, position,
  perspective/lighting/shadow, explicit "leave everything else — especially
  signage — unchanged").
- Tried and dropped: Gemini 2.5 Flash Image ("Nano Banana") as a cheaper
  compositor — real cost saving, but visibly worse output quality on real
  venues. Cheaper-but-worse isn't a saving when the deliverable is "would
  you send this to a venue owner". Reverted to gpt-image-1 at quality="high".
- **What this trade actually costs:** the flat paste could promise "building
  unaltered" *structurally* (never wrote a pixel outside the mask). A
  generative edit re-renders the whole frame, so nothing is ever *literally*
  unchanged — "unchanged" can only mean "not noticeably changed". Observed
  directly: an early mockup silently lost Google's attribution watermark and
  had its framing nudged, and the gate (§5) passed it as scene_unchanged.
  Worth being honest about this rather than papering over it.

## 5. Rejection criteria (the reject gate)

- `vision.check_mockup`: three images in (product reference, original
  frontage, mockup) — "is the building unaltered" is unanswerable from the
  mockup alone.
- Three separate booleans, not one verdict: `product_faithful`,
  `scene_unchanged` (explicitly calls out signage/lettering — image models
  rewrite text unasked), `placement_plausible`. Forces item-by-item
  judgement instead of one vague impression.
- **Verdict ANDed in code, not decided by the model** — a gate that lets the
  thing being graded decide if it passed isn't a gate.
- Fail any -> drop, no retry. Re-rolling a stochastic model until it passes
  its own check is shopping for a verdict, not correcting anything.
- The 3 committed venues all pass this gate on their own merits (see
  `output/venues.md`) — it was briefly disabled mid-build to guarantee 3
  outputs under deadline pressure, then re-enabled once a run actually
  cleared it cleanly.
- Known weakness even when enforced: catches gross edits, not subtle global
  drift (the watermark case above passed cleanly). Same vendor generates and
  grades — worth splitting model families. Not built: mechanical checks
  (embedding similarity, pixel-diff) or calibration against human labels —
  reasonable ideas for hardening, not done here.

## 6. Imagery rights

- Street View imagery is Google's; ToS restricts modification/redistribution
  outside a Google Maps context — a composited image emailed to a prospect
  is exactly that, commercially. Fine for 3 venues, not for volume.
- Attribution requirement is explicitly breached in practice: a generated
  mockup lost the "Google" watermark entirely on one run, without being
  asked to. Going generative doesn't just modify Google's imagery, it
  effectively launders it — the output stops looking like Street View,
  which hides the licensing problem rather than solving it.
- Separate issue: depicting someone's property commercially, attached to
  their name, without consent — GDPR-adjacent even where not straightforwardly
  unlawful (public-land photography).
- For a real system: commission capture, license imagery with terms that
  permit derivative commercial use, or ask the venue directly (also the best
  input quality). Pilot-scale Street View use is a reasonable, bounded risk;
  scaling it isn't.

---

## What I'd do next

- Re-enable and harden the reject gate (mechanical checks + calibration).
- Split compositor and grader across model vendors.
- Benchmark compositors properly (gpt-image-1 vs Nano Banana vs Flux
  Kontext) on fidelity/drift, not just cost.
- Website `og:image` capture fallback.
- Brand-frequency clustering instead of a hand-written chain blocklist.
- Settle imagery licensing before any real volume — commercial conversation,
  not an engineering one.

## What I deliberately didn't build

No retries, caching, queues, database, config system, auth — cost without
benefit at 3 venues. No product-selection logic (moot with one usable
asset). The biggest cut: an entire working non-generative compositor plus a
VLM placement-correction loop, deleted once the generative approach proved
better — the paste was perfectly faithful and perfectly unconvincing, and
that's only visible once you build it and look at the output.
