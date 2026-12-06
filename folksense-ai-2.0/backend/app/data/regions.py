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

# District headquarters, so a farmer without GPS gets weather for their own
# district instead of a single point for the whole agro-climatic zone.
DISTRICT_CENTROIDS: dict[str, tuple[float, float]] = {
    "Uttara Kannada": (14.81, 74.13),
    "Dakshina Kannada": (12.87, 74.88),
    "Udupi": (13.34, 74.75),
    "Chikkamagaluru": (13.32, 75.77),
    "Hassan": (13.01, 76.10),
    "Kodagu": (12.42, 75.74),
    "Shivamogga": (13.93, 75.57),
    "Bagalkot": (16.18, 75.70),
    "Bijapur": (16.83, 75.71),
    "Gadag": (15.43, 75.63),
    "Koppal": (15.35, 76.15),
    "Raichur": (16.20, 77.36),
    "Yadgir": (16.77, 77.14),
    "Belagavi": (15.85, 74.50),
    "Dharwad": (15.46, 75.01),
    "Kalaburagi": (17.33, 76.83),
    "Vijayanagara": (15.27, 76.39),
    "Bengaluru Rural": (13.29, 77.54),
    "Bengaluru Urban": (12.97, 77.59),
    "Chikkaballapur": (13.43, 77.73),
    "Kolar": (13.14, 78.13),
    "Ramanagara": (12.72, 77.28),
    "Tumakuru": (13.34, 77.10),
    "Chamarajanagara": (11.93, 76.94),
    "Chitradurga": (14.23, 76.40),
    "Davanagere": (14.46, 75.92),
    "Mandya": (12.52, 76.90),
    "Mysuru": (12.30, 76.64),
}


def coords_for_region(region: str | None) -> tuple[float, float]:
    if region and region in REGION_CENTROIDS:
        return REGION_CENTROIDS[region]
    return DEFAULT_CENTROID


# farmer-typed district names vary in case and spacing
_DISTRICT_KEYS = {name.casefold(): name for name in DISTRICT_CENTROIDS}


def resolve_location(
    latitude: float | None,
    longitude: float | None,
    region: str | None,
    district: str | None = None,
) -> dict:
    """Best available point for weather, with a plain description of it.

    Order: saved GPS -> district headquarters -> agro-climatic zone centre.
    """
    if latitude is not None and longitude is not None:
        lat, lon = float(latitude), float(longitude)
        return {
            "latitude": lat,
            "longitude": lon,
            "source": "gps",
            "label": f"Your location ({lat:.4f}, {lon:.4f})",
        }
    name = _DISTRICT_KEYS.get(" ".join((district or "").split()).casefold())
    if name:
        lat, lon = DISTRICT_CENTROIDS[name]
        return {
            "latitude": lat,
            "longitude": lon,
            "source": "district",
            "label": f"{name} (district centre)",
        }
    lat, lon = coords_for_region(region)
    return {
        "latitude": lat,
        "longitude": lon,
        "source": "zone",
        "label": f"{region or 'Eastern Dry Zone'} (zone centre)",
    }


def coords_for(
    latitude: float | None,
    longitude: float | None,
    region: str | None,
    district: str | None = None,
) -> tuple[float, float]:
    loc = resolve_location(latitude, longitude, region, district)
    return loc["latitude"], loc["longitude"]
