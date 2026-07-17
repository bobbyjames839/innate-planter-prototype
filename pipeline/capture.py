"""Stage 2: get a usable, front-on photo of the venue's entrance.

Naive Street View (venue lat/lng, default heading) points the camera down the
road — the venue's coordinates aren't the camera's. So: ask the metadata
endpoint where the camera actually is, compute the bearing from camera ->
venue, use that as the heading, then have a vision model confirm we landed on
the storefront. See design.md §2.
"""

import dataclasses
import requests

from . import config, geo, vision
from .discovery import Candidate, STREETVIEW_IMAGE_URL, STREETVIEW_META_URL

PLACES_PHOTO_URL = "https://places.googleapis.com/v1/{name}/media"


@dataclasses.dataclass
class Capture:
    image: bytes
    source: str          # "street_view" | "places_photo"
    heading: float | None
    pano_id: str | None
    pano_distance_m: float | None
    reason: str


def _street_view(candidate: Candidate) -> tuple[bytes, dict] | None:
    """Bearing-corrected Street View fetch. Two calls: metadata, then image.
    `source=outdoor` excludes indoor photospheres the metadata endpoint would
    otherwise happily return as the "nearest" pano."""
    meta = requests.get(
        STREETVIEW_META_URL,
        params={"location": f"{candidate.lat},{candidate.lng}", "source": "outdoor",
               "key": config.google_api_key()},
        timeout=15,
    ).json()

    if meta.get("status") != "OK":
        return None

    # The camera's real position on the road — NOT what we asked for.
    pano = meta["location"]
    heading = geo.bearing(pano["lat"], pano["lng"], candidate.lat, candidate.lng)
    distance = geo.haversine_m(pano["lat"], pano["lng"], candidate.lat, candidate.lng)

    width, height = config.IMAGE_SIZE
    response = requests.get(
        STREETVIEW_IMAGE_URL,
        params={
            "size": f"{width}x{height}",
            "pano": meta["pano_id"],
            "heading": round(heading, 2),
            "fov": config.FOV,
            "pitch": config.PITCH,
            "source": "outdoor",
            "key": config.google_api_key(),
        },
        timeout=20,
    )
    if not response.ok:
        return None

    return response.content, {
        "heading": round(heading, 2),
        "pano_id": meta["pano_id"],
        "pano_distance_m": round(distance, 1),
    }


def _places_photo(candidate: Candidate) -> bytes | None:
    """Fallback: the business's own Places photo. Usually a marketing shot
    rather than a straight-on frontage, so it clears framing less often — but
    it's the difference between a venue and a gap when Street View has none."""
    if not candidate.photo_ref:
        return None

    response = requests.get(
        PLACES_PHOTO_URL.format(name=candidate.photo_ref),
        params={"maxWidthPx": config.IMAGE_SIZE[0], "key": config.google_api_key()},
        timeout=20,
    )
    return response.content if response.ok else None


def capture(candidate: Candidate, log) -> Capture | None:
    """Try Street View, then the Places photo, then give up. A website
    og:image scrape would be the third rung — not built, see design.md."""
    result = _street_view(candidate)
    if result is not None:
        image, meta = result
        check = vision.check_framing(image, candidate.name)
        if check.accept:
            log.keep(candidate.name, f"street view @ {meta['heading']}°", check.reason)
            return Capture(image=image, source="street_view", reason=check.reason, **meta)
        log.reject(candidate.name, "street view framing", check.reason)
    else:
        log.reject(candidate.name, "street view", "no pano returned for this location")

    image = _places_photo(candidate)
    if image is not None:
        check = vision.check_framing(image, candidate.name, source="a Places business photo")
        if check.accept:
            log.keep(candidate.name, "places photo fallback", check.reason)
            return Capture(
                image=image, source="places_photo", heading=None, pano_id=None,
                pano_distance_m=None, reason=check.reason,
            )
        log.reject(candidate.name, "places photo framing", check.reason)
    else:
        log.reject(candidate.name, "places photo", "no business photo available")

    return None
