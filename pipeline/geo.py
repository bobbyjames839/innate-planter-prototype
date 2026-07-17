"""Bearing math.

The whole frontage problem reduces to this file plus one metadata call: Street
View gives you the camera's real position, and we need to know which way to
point it. Fetching at the venue's own lat/lng with a default heading aims the
camera down the middle of the road.
"""

import math


def bearing(from_lat: float, from_lng: float, to_lat: float, to_lng: float) -> float:
    """Initial great-circle bearing from one point to another, in degrees (0-360).

    Street View's `heading` is degrees clockwise from true north, which is
    exactly what this returns.
    """
    phi1 = math.radians(from_lat)
    phi2 = math.radians(to_lat)
    delta_lambda = math.radians(to_lng - from_lng)

    y = math.sin(delta_lambda) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(delta_lambda)

    return (math.degrees(math.atan2(y, x)) + 360) % 360


def haversine_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Distance in metres. Used to sanity-check the pano-to-venue gap."""
    r = 6371000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)

    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))
