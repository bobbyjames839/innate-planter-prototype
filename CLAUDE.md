# CLAUDE.md

Project context for Claude Code. Read this before writing anything.

## What this is

A take-home technical test for a contract role. We build a prototype that turns a
London venue into a convincing "your doorway, but with our client's planters" image.
The client sells design-led outdoor planters to cafes/salons/restaurants; this is the
capability probe at the heart of their prospecting engine.

**This is a TEST, not production.** It runs on 3 venues we pick. It is graded on
*quality of thinking and technical decision-making*, explicitly **over completeness**.
The `design.md` write-up carries most of the marks. The code exists to prove the
decisions are real, not to be a finished product.

Deadline: **Friday 17 July, 5pm BST.** Time is the binding constraint.

## The one rule: every step must be defensible on a call

Do not build anything you can't explain in a sentence on a call. If a step is clever but
you couldn't justify why it's there, cut it. A simple pipeline you fully understand beats a
sophisticated one you half-understand. This is the actual grading criterion, so treat it as
the design constraint, not scope discipline in the abstract.

## Scope discipline (read this twice)

The biggest failure mode is gold-plating. Do NOT build the 5,000-venue production system.
Build the smallest thing that demonstrates each decision is sound.

- Get it working end-to-end on 3 venues, then STOP. Do not polish.
- One or two rejected attempts before a fallback is a *good* outcome to show, not a bug.
- If a choice is defensible in prose, it does not also need to be exhaustively built.
- No retries, caching, queues, auth, database, or config system. Not in scope.
- When in doubt, write the decision into `design.md` rather than coding around it.

## The approach (and why it's generative)

A flat 2D paste (Pillow cutout + shadow) cannot match scene lighting, perspective, or
grounding - it always looks stuck-on, which is where the earlier attempt topped out. Every
serious product in this space (virtual staging, AI product placement) is generative for
exactly this reason: the model composites the real product into the scene AND generates the
shadows, reflections and lighting that sell it.

The trap the brief warns about is *prompt-only* generation ("add some planters") - that
reinvents the product and gets spotted as fake. We avoid it the way the good tools do:
**reference-condition on the client's real product cutout**, not a text description. Real
product in = faithful product out. That single choice is the defensible heart of the build.

## The pipeline

```
ASSET PREP (once, offline)
  -> background-remove the cleanest product photo, commit the PNG (see [0])

BOUND AREA (e.g. Shoreditch)
  -> [1] Places search -> candidates -> chain blocklist
       -> per candidate: Street View thumbnail -> VLM "bare frontage" SCORE 0-1
       -> take the top 3 by score (RANK, don't hard-reject); log the rest
  -> [2] per venue: Street View metadata -> real pano lat/lng
       -> heading = bearing(pano -> venue) -> Street View Static image (heading, fov~60)
       -> VLM accept/reject: "clear, front-on entrance?"  fail -> Places photo -> skip
  -> [3] GENERATIVE COMPOSITE
       -> input: frontage image + real product cutout (as reference) + placement instruction
       -> model returns the composited "planters installed" image
  -> [4] VLM reject-gate: faithful product? building unaltered? grounded? -> keep or drop
  -> [5] output/ : {venue.json, before.jpg, after.jpg}
  -> [6] static viewer on Vercel (displays pre-generated output only)
```

## Tech stack

- **Pipeline:** Python (matches my FastAPI comfort zone).
- **Compositing model:** a reference-conditioned image editor - OpenAI `gpt-image-1` via
  `images.edit`, with `input_fidelity="high"`. Takes the frontage + real product cutout as
  reference images and composites in one call. (Nano Banana Pro / Flux Kontext are the
  obvious alternatives and would drop straight in; gpt-image-1 wins on it being the same
  key the vision calls already need. One vendor, one key. Revisit on output quality.)
- **Vision judgement (frontage score, accept/reject, final gate):** OpenAI `gpt-4o` via
  `beta.chat.completions.parse` (structured JSON out, schema-constrained).
- **Frontend:** dumb static before/after viewer. Next.js on Vercel OR plain HTML. No logic.
- **Critical:** the pipeline runs OFFLINE, commits results to `output/`, the site just
  displays them. NOTHING runs on page load.

## Key technical decisions (do not re-litigate these)

### [0] Product asset prep - once, offline
The provided reference photos are compromised (one has a person, one is cropped, all shot at
angles). Prep the asset ONCE from the cleanest photo - the Corten steel two-tier planter
(`corten-steps-source-removebg-preview.png`): full product, front-on, no person. Background-
remove once, commit the PNG, reuse for all three venues (same product, three doorways).
- Why fine: the product set is fixed, so this is asset prep, not the graded pipeline. Manual
  touch-up on a one-time asset is acceptable.
- At scale you'd use object segmentation (Grounded-SAM); cite it in design.md, don't build it.
- A clean cutout is what keeps the product faithful through generation - the model conditions
  on real pixels, not a prompt.

### [1] Venue discovery - RANK, don't hard-reject
"Cannot find valid places" = the vision gate thresholding everything out. Fix by ranking.
- Google Places API (new): `searchText` / `searchNearby`, bounded to a small area (cost).
  Pull a generous batch so there's something to rank.
- "Independent" = hardcoded chain blocklist (Pret, Costa, Nero, Gail's, etc.).
- "Bare frontage" needs vision, not metadata: Street View thumbnail -> VLM score `fit 0-1 + reason`.
- **Take the top 3 by score. No absolute threshold.** Guarantees 3 venues; the ranking IS the
  graded automation; log the low-scorers as rejects for the write-up.
- Debug: zero candidates *before* vision = the Places call (bound/query/key). Candidates that
  all die = the threshold (which ranking removes).

### [2] Frontage capture - the part most people get wrong
- Naive fetch at venue lat/lng = camera points at the middle of the road. Wrong.
- Two calls:
  1. Street View **metadata endpoint** -> the ACTUAL pano location (camera on the road) + `pano_id`.
     Requested location != camera location; that gap is the whole problem.
  2. Compute **bearing from pano -> venue** to aim the camera at the storefront:
     ```
     theta = atan2( sin(dlon)*cos(phi2),
                    cos(phi1)*sin(phi2) - sin(phi1)*cos(phi2)*cos(dlon) )
     ```
- Street View Static API with that heading, `fov~60`, slight up pitch.
- VLM accept/reject: "clear, mostly front-on entrance, not badly occluded?"
- **Fallback** (explicitly graded): Places business photo -> skip. Keep it to two options -
  implement the Places-photo fallback for real, describe the rest in prose. (Dropped the
  website-og:image fallback: it adds scraping complexity for little demo value and is easy to
  describe instead of build.)

### [3] Generative composite - the core capability
One call to a reference-conditioned image model.
- **Inputs:** the frontage image, the real product cutout as a reference image, and a tight
  instruction: place THIS planter at the entrance, on the ground, correct scale and
  perspective, generate a matching contact shadow, and **leave the building and everything
  else unchanged.**
- **Fidelity comes from the reference, not the prompt.** We pass the actual product image so
  the model reproduces the real Corten planter, not a generic one. This is the line the brief
  is testing - say it exactly like this on the call.
- **Placement:** let the model place it from the instruction ("at the entrance, on the
  ground"). Do NOT build a separate geometric door-detector or a placement-correction loop -
  the model handles placement, and a hand-rolled anchoring system is exactly the kind of
  complex step that's hard to justify and easy to get wrong. If placement is off, that's what
  the reject-gate [4] catches.

### [4] Reject-gate - the safety loop the brief asks for
Before a composite is "sendable," check it. Keep this simple and explainable - one VLM call
answering a short checklist:
- Is it recognisably the client's product (not reinvented)?
- Is the building / rest of the scene unchanged?
- Is the planter grounded (not floating), plausibly scaled, not blocking the door?
Fail any -> drop the venue. Log the reason. **No retry** - re-rolling a stochastic model
until it passes its own check is shopping for a verdict, not correcting anything.
- **THREE images in, not one** (`vision.check_mockup`): product reference + the original
  frontage + the mockup. "Is the building unaltered?" is unanswerable against the output
  alone; a one-image gate can only ask "does this look plausible", which is exactly the
  question a drifted generation passes.
- **The three answers are ANDed in code, not by the model.** A gate that lets the thing
  being gated decide whether it passed isn't a gate.
- This VLM gate is enough to defend "how do you know it's their product and the building's
  unaltered" on the call. (A pixel-diff / embedding-similarity check is a nice-to-mention in
  design.md as the mechanical version, but don't build it - the VLM check is explainable and
  sufficient for a 3-venue prototype.)
- This closes the loop the brief asks for ("never reach a venue owner").
- **Known limitation, found in testing, do not paper over it:** the gate passed a mockup
  that had silently dropped Google's attribution watermark and shifted the framing. A
  generative edit re-renders the WHOLE image, so nothing is ever literally unchanged -
  `scene_unchanged` really means "not *noticeably* changed", and the gate catches gross
  edits, not subtle global drift. Do NOT add a watermark check to the gate: it would fail
  100% of outputs, and a gate that always fails is not a gate. It's a property of the
  approach -> `design.md` (see landmines).

## design.md - the three landmines (must be sharp)

- **Imagery rights:** Street View imagery is Google's; the ToS restricts reuse/modification/
  commercial redistribution - fine for a prototype, but a real 5,000/week system needs owned
  or licensed capture. Plus we depict someone's property commercially without consent
  (privacy/GDPR edges). State plainly.
  - **Sharpen it with the finding above:** going generative makes this *worse*, not better,
    and we have the evidence. The model re-renders the frame and drops Google's attribution
    watermark - which the ToS explicitly requires you keep. So the output is a modified,
    de-attributed derivative of Google's imagery, sent commercially to a stranger's
    business. That's the strongest version of this argument and it's a real observation
    from a real run, not a hypothetical. Cite it.
- **Fidelity method:** reference-conditioning on the real cutout (not prompting), + the
  reject-gate. This is how we satisfy "actual product, building unaltered" while going generative.
- **Rejection criteria:** the [4] checklist, framed as an automated gate.
- **Input-quality finding:** the provided product photos were inconsistent, so assets were
  prepped once from the cleanest shot; at scale the client supplies proper packshots.

Also cover, at a depth a second engineer could build from: venue ranking (incl. what was
ranked out), heading/framing derivation and wrong-way handling, and fallback logic.

## Repo structure

```
/pipeline      Python: discovery -> capture -> generative composite -> reject-gate
/web           static before/after viewer
/output        3 committed results (venue.json, before.jpg, after.jpg)
/assets        committed product PNG prepped once (see [0])
design.md      the thinking (most of the marks)
README.md      setup, assumptions, required API keys
```

## Conventions

- Readable > clever. A second engineer should build from this.
- Every automated decision logs its reasoning (esp. vision score + reject-gate).
- Keep API keys in env vars; document them in README. Never commit keys.
- Small, honest commits.

## Cut order (build top-down, drop from the bottom)

1. **Unblock discovery.** Places -> rank -> top 3. Nothing works until this does.
2. Spine: capture (bearing-correct) -> generative composite -> reject-gate -> committed output
   -> deployed viewer. (non-negotiable)
3. Sharp `design.md` covering all required sections + the landmines. (carries the marks)
4. Places-photo fallback implemented for real.

## Definition of done

3 venues, each with a before/after committed to `output/`, a deployed viewer link, a sharp
`design.md`, and a `README` that runs. The spine (Places rank -> front-on capture ->
reference-conditioned generative composite -> reject-gate) works end-to-end. Then stop.
