"""Agro-climatic zone centroids used for weather, baselines and grouping."""

from __future__ import annotations

# Approximate centroids (representative point per zone) for Open-Meteo lookups
# when a farmer has not shared exact coordinates.
REGION_CENTROIDS: dict[str, tuple[float, float]] = {
    "Coastal Zone": (13.34, 74.75),
    "Hill Zone": (13.32, 75.77),
    "Northern Dry Zone": (15.85, 75.90),
    "Eastern Dry Zone": (13.13, 77.60),
    "Southern Dry Zone": (12.31, 76.65),
}

DEFAULT_CENTROID = (13.13, 77.60)


def coords_for_region(region: str | None) -> tuple[float, float]:
    if region and region in REGION_CENTROIDS:
        return REGION_CENTROIDS[region]
    return DEFAULT_CENTROID


def coords_for(
    latitude: float | None,
    longitude: float | None,
    region: str | None,
) -> tuple[float, float]:
    if latitude is not None and longitude is not None:
        return float(latitude), float(longitude)
    return coords_for_region(region)
