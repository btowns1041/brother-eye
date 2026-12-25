"""Distance and speed between GPS reports: the detector's hot loop.

"Hot loop" means the code that runs once for every report. The same math exists
three times: plain Python, numpy, and C++ (native/geo.cpp). step_distances uses
C++ when it has been built and numpy otherwise, so the C++ part is optional.
docs/METRICS.md compares their speeds.
"""

import math

import numpy as np

try:
    from brother_eye_native import step_distances as _native
except ImportError:
    _native = None

EARTH_RADIUS_M = 6_371_000


def haversine_m(lat_a, lon_a, lat_b, lon_b) -> float:
    """Distance over the earth's surface in metres, for one pair of points."""
    lat_a, lat_b = math.radians(lat_a), math.radians(lat_b)
    d_lat = lat_b - lat_a
    d_lon = math.radians(lon_b - lon_a)
    h = math.sin(d_lat / 2) ** 2 + math.cos(lat_a) * math.cos(lat_b) * math.sin(d_lon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(h))


def step_distances_python(latitudes, longitudes) -> list[float]:
    """Distance from each report to the next, one at a time."""
    return [
        haversine_m(latitudes[i], longitudes[i], latitudes[i + 1], longitudes[i + 1])
        for i in range(len(latitudes) - 1)
    ]


def step_distances_numpy(latitudes, longitudes) -> np.ndarray:
    """The same, on whole arrays at once."""
    lat = np.radians(np.asarray(latitudes, dtype=float))
    lon = np.radians(np.asarray(longitudes, dtype=float))
    cos_lat = np.cos(lat)
    h = (
        np.sin(np.diff(lat) / 2) ** 2
        + cos_lat[:-1] * cos_lat[1:] * np.sin(np.diff(lon) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(h))


def step_distances(latitudes, longitudes) -> np.ndarray:
    """Distance from each report to the next, the fastest way available."""
    if _native is None:
        return step_distances_numpy(latitudes, longitudes)
    return _native(np.asarray(latitudes, dtype=float), np.asarray(longitudes, dtype=float))
