"""Stage 1: find candidate venues and filter them down to ~3.

Two filters, in cheap-to-expensive order: a name blocklist (free) then a vision
score (costs a Street View fetch and a model call). Ordering matters — there's
no point paying to look at a Pret.
"""

import dataclasses
import requests

from . import config, geo, vision

PLACES_SEARCH_URL = "https://places.googleapis.com/v1/places:searchNearby"
STREETVIEW_IMAGE_URL = "https://maps.googleapis.com/maps/api/streetview"
STREETVIEW_META_URL = "https://maps.googleapis.com/maps/api/streetview/metadata"

FIELD_MASK = ",".join([
    "places.id",
    "places.displayName",
    "places.location",
    "places.formattedAddress",
    "places.addressComponents",  # the brief wants postcodes listed per venue
    "places.photos",
])


@dataclasses.dataclass
class Candidate:
    place_id: str
    name: str
    address: str
    postcode: str
    lat: float
    lng: float
    photo_ref: str | None
    fit: float | None = None
    reason: str | None = None
    already_planted: bool = False


def _postcode(place: dict) -> str:
    """Pull the postcode out of Places' address components.

    Parsing it back out of `formattedAddress` would work most of the time, which
    is exactly the kind of "most of the time" that turns into a support ticket.
    """
    for component in place.get("addressComponents", []):
        if "postal_code" in component.get("types", []):
            return component.get("longText", "")
    return ""


def search() -> list[Candidate]:
    """Pull independent-ish venues from Places, bounded to one small area."""
    response = requests.post(
        PLACES_SEARCH_URL,
        headers={
            "Content-Type": "application/json",
            "X-Goog-Api-Key": config.google_api_key(),
            "X-Goog-FieldMask": FIELD_MASK,
        },
        json={
            "includedTypes": config.VENUE_TYPES,
            "maxResultCount": 20,
            "locationRestriction": {
                "circle": {
                    "center": {
                        "latitude": config.AREA_CENTER[0],
                        "longitude": config.AREA_CENTER[1],
                    },
                    "radius": float(config.AREA_RADIUS_M),
                }
            },
        },
        timeout=30,
    )
    response.raise_for_status()

    candidates = []
    for place in response.json().get("places", []):
        photos = place.get("photos") or []
        candidates.append(Candidate(
            place_id=place["id"],
            name=place["displayName"]["text"],
            address=place.get("formattedAddress", ""),
            postcode=_postcode(place),
            lat=place["location"]["latitude"],
            lng=place["location"]["longitude"],
            photo_ref=photos[0]["name"] if photos else None,
        ))
    return candidates


def is_chain(name: str) -> bool:
    lowered = name.lower()
    return any(chain in lowered for chain in config.CHAIN_BLOCKLIST)


def thumbnail(candidate: Candidate) -> bytes | None:
    """A small, bearing-corrected Street View frame, just good enough to
    score — same metadata-then-bearing trick as the full capture in stage 2.
    `source=outdoor` matters: without it the metadata endpoint sometimes hands
    back an indoor photosphere as the "nearest" pano with no signal it isn't
    street-level (confirmed empirically — cost 3 wasted vision calls once)."""
    meta = requests.get(
        STREETVIEW_META_URL,
        params={"location": f"{candidate.lat},{candidate.lng}", "source": "outdoor",
               "key": config.google_api_key()},
        timeout=15,
    ).json()

    if meta.get("status") != "OK":
        return None

    pano = meta["location"]
    heading = geo.bearing(pano["lat"], pano["lng"], candidate.lat, candidate.lng)

    response = requests.get(
        STREETVIEW_IMAGE_URL,
        params={
            "size": "320x320",
            "pano": meta["pano_id"],
            "heading": round(heading, 2),
            "fov": config.FOV,
            "pitch": config.PITCH,
            "source": "outdoor",
            "key": config.google_api_key(),
        },
        timeout=15,
    )
    return response.content if response.ok else None


def shortlist(log) -> list[Candidate]:
    """Score every candidate, then RANK — no absolute threshold (see config,
    design.md §1). Only structural hard-rejects here: chain name, or no Street
    View pano to score at all. Everything else is scored and ranked, top N
    attempted."""
    scored: list[Candidate] = []

    for candidate in search():
        if len(scored) >= config.MAX_CANDIDATES_SCORED:
            break

        if is_chain(candidate.name):
            log.reject(candidate.name, "chain blocklist", "matches a known chain name")
            continue

        image = thumbnail(candidate)
        if image is None:
            log.reject(candidate.name, "no street view", "no Street View pano near this location")
            continue

        verdict = vision.score_frontage(image, candidate.name)
        candidate.fit = verdict.fit
        candidate.reason = verdict.reason
        candidate.already_planted = verdict.has_existing_planting
        scored.append(candidate)

    # Rank by fit. Already-planted frontages aren't hard-dropped any more — the
    # scoring prompt already penalises them, so they sink on their own merits
    # rather than by a separate rule that can't be argued with.
    scored.sort(key=lambda c: c.fit or 0.0, reverse=True)

    attempted = scored[: config.ATTEMPT_TOP_N]
    for candidate in attempted:
        note = " (already planted)" if candidate.already_planted else ""
        log.keep(candidate.name, f"ranked in — fit {candidate.fit:.2f}{note}", candidate.reason)
    for candidate in scored[config.ATTEMPT_TOP_N:]:
        log.reject(candidate.name, f"ranked out — fit {candidate.fit:.2f}", candidate.reason)

    return attempted
