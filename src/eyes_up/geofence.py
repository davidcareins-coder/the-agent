"""Geofence: hard position limits, enforced in code.

Overwatch (DJI Mini) flies ONLY inside the home yard, never looks beyond it,
and never above the altitude cap. Watchdog (Spot) works ONLY inside the
house. A target outside the allowed area is refused and logged — the robot
never moves there, in sim or in real life.

Coordinates are metres relative to the house centre (0, 0).
"""

from __future__ import annotations

from dataclasses import dataclass

# Home yard, metres from house centre. A typical suburban lot.
YARD = {"x_min": -15.0, "x_max": 15.0, "y_min": -20.0, "y_max": 10.0}
# House footprint, metres from house centre.
HOUSE = {"x_min": -8.0, "x_max": 8.0, "y_min": -6.0, "y_max": 6.0}
# Well under the FAA 400 ft (~122 m) ceiling; keeps the drone low and local.
ALTITUDE_CAP_M = 30.0


@dataclass
class GeofenceResult:
    allowed: bool
    reason: str


def _inside(bounds: dict, x: float, y: float) -> bool:
    return bounds["x_min"] <= x <= bounds["x_max"] and bounds["y_min"] <= y <= bounds["y_max"]


def check_overwatch(x: float, y: float, altitude_m: float) -> GeofenceResult:
    """Overwatch may only operate inside the yard and under the altitude cap."""
    if not _inside(YARD, x, y):
        return GeofenceResult(
            False,
            f"Overwatch target ({x}, {y}) is outside the yard "
            f"[{YARD['x_min']}..{YARD['x_max']}, {YARD['y_min']}..{YARD['y_max']}]. "
            "Overwatch never looks beyond the yard.",
        )
    if altitude_m > ALTITUDE_CAP_M:
        return GeofenceResult(
            False,
            f"Overwatch altitude {altitude_m} m exceeds the {ALTITUDE_CAP_M} m cap.",
        )
    if altitude_m < 0:
        return GeofenceResult(False, f"Negative altitude {altitude_m} m is impossible.")
    return GeofenceResult(True, "Inside yard, under altitude cap.")


def check_watchdog(x: float, y: float) -> GeofenceResult:
    """Watchdog may only operate inside the house."""
    if not _inside(HOUSE, x, y):
        return GeofenceResult(
            False,
            f"Watchdog target ({x}, {y}) is outside the house "
            f"[{HOUSE['x_min']}..{HOUSE['x_max']}, {HOUSE['y_min']}..{HOUSE['y_max']}]. "
            "Watchdog maps only inside the home.",
        )
    return GeofenceResult(True, "Inside the house.")
