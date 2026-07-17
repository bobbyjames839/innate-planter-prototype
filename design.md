# design.md

Turns a London venue's frontage into "your doorway, with our client's
planters" — end to end on 3 venues, offline, committed to `output/`.

---

## 1. Getting the frontage image

**Framing the shot.** Just pointing Street View at a venue's location aims
the camera down the middle of the road, not at the shop — the camera and the
venue aren't standing in the same spot. Fix: first ask Street View where its
camera actually is, then work out which direction to turn it so it's looking
straight at the venue, and fetch the image with that direction as the
heading.

**When the shot is wrong or unusable.** Sometimes the nearest camera position
just doesn't have a clear view of the entrance — it's facing the wrong
building, or something's blocking it. So every shot gets checked by a vision
model: is the entrance clearly visible, is the ground beside it visible, is
it not badly blocked? If it fails, fall back to the venue's own photo from
Google Places. If that also fails, skip the venue and log why. (A fallback to
scraping the venue's own website photo would be a reasonable third option —
not built, since it's extra effort for little gain across just 3 venues.)

**Imagery rights.** Street View images belong to Google, and their terms
don't really allow editing and reusing them commercially the way we are here
— that's fine for a 3-venue test, not for doing this at scale. Google also
requires their watermark to stay on the image, and we found a real case where
the AI editing step quietly removed it without being asked to — which is
worse than it sounds, because it hides that the image ever came from Google
in the first place. Separately, we're also using a photo of someone's real
shop, commercially, without asking them — reasonable for a small test, but at
scale the proper approach is to license imagery or ask the venue directly.

---

## 2. Compositing the planters

**Getting the size right.** Rather than measuring pixels and doing maths, the
AI model is simply told the product's real-world size in plain terms ("about
2.3m tall, next to a door that's about 2m tall") and shown the product photo
next to the doorway photo — it works out the right scale itself, the same way
a person would by eye. An earlier version tried to calculate this manually
and it was worse: every hand-measured guess added more room for error, when
the model could just look and compare directly.

**Keeping the product accurate, not reinvented.** The main decision behind
this whole build: the AI is shown the client's **actual product photo** and
told to place that exact item into the scene — not just told "add a
planter" in words. Showing it a real photo keeps the result faithful to the
real product; describing it in words leaves room for the AI to invent
something different. Of the three reference photos provided, only one (the
Corten steel steps) was a clean enough photo to use this way — one has a
person stood in front of it, another is cropped so its base is missing. So
one product was prepared once, by hand, and reused across all three venues.

**What makes a result bad enough to reject.** Every generated image is
checked by a vision model against three simple questions, comparing the
product photo, the original doorway photo, and the finished result:

- Is it recognisably the same product — not a different design or a generic
  substitute?
- Is everything else in the photo left the same, including shop signage and
  lettering (a common way these AI edits go wrong)?
- Does the planter look like it's really standing there — right size, right
  spot, not blocking the door?

If any answer is no, the image is rejected and dropped — it isn't retried,
since generating it again and again until one happens to pass isn't really a
fix, it's just gambling on a better roll. A weak point worth being honest
about: this check is good at catching obvious problems, but can miss small
changes elsewhere in the photo.

---

## 3. Choosing the venues

Fully automated, not hand-picked: a list of nearby venues is pulled from
Google Places, well-known chains are filtered out using a simple list of
brand names, and every remaining venue's shopfront photo is scored by a
vision model for how bare/suitable it looks for a planter, with a reason
given either way.

**How the cutoff works.** Rather than setting a strict pass/fail score, the
venues are simply ranked best to worst and the top few are used. An earlier
version used a strict cutoff and it rejected literally every venue tried,
because "bare frontage" is a fairly subjective, rare thing to find — ranking
instead means the best available options always get used, while everything
that scored worse is still logged with its reason.

**Venues selected:**

| Venue | Address | Postcode | Fit | Why it was picked |
|---|---|---|---|---|
| Tomtom Coffee House | 114 Ebury St, Elizabeth St, London SW1W 9QD, UK | SW1W 9QD | 0.50 | Some space near the entrance, but existing seating and a small planter. |
| Wild by Tart | 3-4 Eccleston Yards, London SW1W 9AZ, UK | SW1W 9AZ | 0.50 | Some space beside the door but cluttered. |
| The Thomas Cubitt Pub Belgravia | 44 Elizabeth St, London SW1W 9PA, UK | SW1W 9PA | 0.50 | Existing seating and a narrow pavement, limiting space. |

**Rejected, a sample** (full log: `output/index.json`):

| Venue | Stage | Reason |
|---|---|---|
| Peggy Porschen Belgravia | ranked out | Already densely planted. |
| KFC Victoria Station | ranked out | A station interior, not a real shopfront. |
| Harry's Victoria | image check failed | Street View shot was blocked by a van; Places photo was an interior shot instead of the entrance. |
| McDonald's, Wetherspoons | not attempted | Ranked highly enough to be tried, but the run stopped after 3 venues were completed. Should have been filtered out as chains and weren't — spotted from this log and fixed afterwards. |

---

## What I'd do next

Make the rejection check stricter and more measurable; use a different AI
provider for generating vs. checking images, rather than the same one doing
both; try other AI image models and compare quality; add the website-photo
fallback; use a smarter (non-manual) way of detecting chains; sort out
proper image licensing before doing this at any real scale.

## What I deliberately didn't build

No retry logic, caching, queues, database, or login system — not worth the
effort for a 3-venue test. No logic to choose between multiple products,
since only one photo was usable. The biggest thing cut entirely: an earlier,
non-AI version that manually measured and pasted the product into the photo.
It was dropped because, even though it was technically accurate, it always
looked obviously fake — which only became clear once it was built and
actually looked at.
