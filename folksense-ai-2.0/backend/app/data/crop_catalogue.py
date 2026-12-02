"""Curated crop-variety catalogue (durations are curated, never LLM invented).

Each crop defines a stage blueprint as fractions of the variety's total
duration. Seeding expands the blueprint with the variety's own duration range,
so a farmer always sees a date *window* and the source of the schedule.

Sources are practical agronomy references (ICAR package of practices, UAS
Bengaluru / UAS Dharwad crop guides, state department of agriculture variety
bulletins). The catalogue is intentionally small, curated and editable.
"""

from __future__ import annotations

from typing import Any

CROP_SOURCE_ICAR = "ICAR / UAS Bengaluru package of practices (curated)"
CROP_SOURCE_UAS = "UAS Dharwad crop guide (curated)"
CROP_SOURCE_HORT = "ICAR-IIHR horticulture variety bulletin (curated)"
CROP_SOURCE_PLANT = "ICAR-CPCRI / commodity board variety bulletin (curated)"

# Stage blueprint: (name, local names, start_fraction, end_fraction, sensitive,
# sensitivity note, activities)
StageBlueprint = list[dict[str, Any]]


def _stage(
    name: str,
    start: float,
    end: float,
    activities: list[str],
    sensitive: bool = False,
    note: str = "",
    kn: str = "",
    hi: str = "",
) -> dict[str, Any]:
    return {
        "name": name,
        "local_names": {"kn": kn, "hi": hi},
        "start_fraction": start,
        "end_fraction": end,
        "is_sensitive": sensitive,
        "sensitivity_note": note,
        "activities": activities,
    }


PADDY_STAGES: StageBlueprint = [
    _stage(
        "Nursery and transplant establishment",
        0.0,
        0.10,
        ["Check seedling vigour before transplanting", "Maintain 2-3 cm standing water"],
        kn="ಸಸಿ ಮತ್ತು ನಾಟಿ ಹಂತ",
        hi="पौध और रोपाई अवस्था",
    ),
    _stage(
        "Vegetative and tillering",
        0.10,
        0.35,
        ["Top-dress nitrogen in split doses", "Weed and repair field bunds"],
        kn="ಬೆಳವಣಿಗೆ ಮತ್ತು ಪೊದೆ ಹಂತ",
        hi="वानस्पतिक और कल्ले अवस्था",
    ),
    _stage(
        "Panicle initiation",
        0.35,
        0.55,
        ["Keep 5 cm water", "Scout for stem borer and leaf folder"],
        sensitive=True,
        note="Panicle initiation is responsive to water stress",
        kn="ತೆನೆ ಪ್ರಾರಂಭ",
        hi="बाली प्रारंभ",
    ),
    _stage(
        "Flowering",
        0.55,
        0.75,
        ["Avoid spraying at peak flowering", "Watch for unseasonal rain"],
        sensitive=True,
        note="Flowering is sensitive to rain and heat",
        kn="ಹೂ ಬಿಡುವ ಹಂತ",
        hi="फूल अवस्था",
    ),
    _stage(
        "Grain filling",
        0.75,
        0.90,
        ["Keep field moist", "Watch for grain discolouration"],
        sensitive=True,
        note="Grain filling needs assured moisture",
        kn="ಕಾಳು ತುಂಬುವ ಹಂತ",
        hi="दाना भरने की अवस्था",
    ),
    _stage(
        "Maturity and harvest window",
        0.90,
        1.0,
        ["Drain the field about 10 days before harvest", "Arrange harvest labour and drying space"],
        sensitive=True,
        note="Rain at maturity causes lodging and grain damage",
        kn="ಪಕ್ವ ಮತ್ತು ಕೊಯ್ಲು",
        hi="पकाई और कटाई",
    ),
]

RAGI_STAGES: StageBlueprint = [
    _stage("Seedling establishment", 0.0, 0.12, ["Gap fill and thin to healthy plants"], kn="ಸಸಿ ಹಂತ", hi="पौध अवस्था"),
    _stage("Tillering", 0.12, 0.40, ["Weed early", "Apply first top dressing"], kn="ಪೊದೆ ಹಂತ", hi="कल्ले अवस्था"),
    _stage(
        "Earhead emergence",
        0.40,
        0.58,
        ["Watch for blast symptoms", "Keep drainage open"],
        sensitive=True,
        note="Earhead emergence is sensitive to moisture stress",
        kn="ತೆನೆ ಹೊರಡುವ ಹಂತ",
        hi="बाली निकलने की अवस्था",
    ),
    _stage(
        "Flowering",
        0.58,
        0.74,
        ["Avoid water stress", "Monitor for earhead caterpillar"],
        sensitive=True,
        note="Flowering is sensitive to rain and heat",
        kn="ಹೂ ಬಿಡುವ ಹಂತ",
        hi="फूल अवस्था",
    ),
    _stage("Grain filling", 0.74, 0.90, ["Protect from birds", "Keep field weed free"], sensitive=True, note="Grain filling needs moisture", kn="ಕಾಳು ತುಂಬುವ ಹಂತ", hi="दाना भरने की अवस्था"),
    _stage(
        "Maturity and harvest",
        0.90,
        1.0,
        ["Harvest at physiological maturity", "Dry earheads before storage"],
        sensitive=True,
        note="Rain at maturity delays harvest and spoils grain",
        kn="ಪಕ್ವ ಮತ್ತು ಕೊಯ್ಲು",
        hi="पकाई और कटाई",
    ),
]

MAIZE_STAGES: StageBlueprint = [
    _stage("Emergence", 0.0, 0.10, ["Check plant stand", "Control early weeds"], kn="ಮೊಳಕೆ ಹಂತ", hi="अंकुरण अवस्था"),
    _stage("Vegetative (V6-V10)", 0.10, 0.42, ["Top-dress nitrogen at knee height"], kn="ಬೆಳವಣಿಗೆ ಹಂತ", hi="वानस्पतिक अवस्था"),
    _stage(
        "Tasselling",
        0.42,
        0.56,
        ["Scout for fall armyworm", "Avoid water stress"],
        sensitive=True,
        note="Tasselling is sensitive to heat and moisture stress",
        kn="ಗೊಂಚಲು ಹಂತ",
        hi="टसल अवस्था",
    ),
    _stage(
        "Silking",
        0.56,
        0.70,
        ["Protect silking from moisture stress", "Monitor fall armyworm whorls"],
        sensitive=True,
        note="Silking is the most moisture-sensitive window",
        kn="ರೇಷ್ಮೆ ಹಂತ",
        hi="सिल्क अवस्था",
    ),
    _stage("Grain filling (dough)", 0.70, 0.88, ["Keep moisture", "Watch for lodging"], sensitive=True, note="Grain filling needs moisture", kn="ಕಾಳು ತುಂಬುವ ಹಂತ", hi="दाना भरने की अवस्था"),
    _stage(
        "Dent and maturity",
        0.88,
        1.0,
        ["Harvest at black layer stage", "Dry cobs to safe moisture"],
        sensitive=True,
        note="Rain at maturity causes cob rot",
        kn="ಪಕ್ವ ಮತ್ತು ಕೊಯ್ಲು",
        hi="पकाई और कटाई",
    ),
]

TOMATO_STAGES: StageBlueprint = [
    _stage("Transplant establishment", 0.0, 0.12, ["Gap filling after transplant", "Light irrigation"], kn="ನಾಟಿ ಹಂತ", hi="रोपाई अवस्था"),
    _stage("Vegetative", 0.12, 0.34, ["Stake plants", "Remove early suckers"], kn="ಬೆಳವಣಿಗೆ ಹಂತ", hi="वानस्पतिक अवस्था"),
    _stage(
        "Flowering",
        0.34,
        0.52,
        ["Avoid overhead irrigation at flowering", "Scout for thrips and whitefly"],
        sensitive=True,
        note="Flowering is sensitive to rain and heat; fruit set drops above 35 C",
        kn="ಹೂ ಬಿಡುವ ಹಂತ",
        hi="फूल अवस्था",
    ),
    _stage("Fruit set", 0.52, 0.66, ["Maintain steady moisture", "Spray only recommended products"], sensitive=True, note="Fruit set is sensitive to heat stress", kn="ಹಣ್ಣು ಕಟ್ಟುವ ಹಂತ", hi="फल बनने की अवस्था"),
    _stage("Fruit development", 0.66, 0.85, ["Support trusses", "Watch for fruit borer"], sensitive=True, note="Rain can cause fruit cracking and rot", kn="ಹಣ್ಣು ಬೆಳವಣಿಗೆ", hi="फल विकास"),
    _stage(
        "Ripening and harvest",
        0.85,
        1.0,
        ["Harvest at breaker to pink stage for transport", "Keep harvested fruit shaded"],
        sensitive=True,
        note="Rain at ripening causes cracking and market loss",
        kn="ಪಕ್ವ ಮತ್ತು ಕೊಯ್ಲು",
        hi="पकाई और कटाई",
    ),
]

COTTON_STAGES: StageBlueprint = [
    _stage("Establishment", 0.0, 0.14, ["Thin to recommended spacing"], kn="ಸ್ಥಾಪನೆ ಹಂತ", hi="स्थापना अवस्था"),
    _stage("Squaring", 0.14, 0.38, ["Scout for pink bollworm", "Apply first fertilizer dose"], kn="ಮೊಗ್ಗು ಹಂತ", hi="कली अवस्था"),
    _stage(
        "Flowering",
        0.38,
        0.58,
        ["Monitor sucking pests", "Avoid water logging"],
        sensitive=True,
        note="Flowering is sensitive to rain and moisture stress",
        kn="ಹೂ ಬಿಡುವ ಹಂತ",
        hi="फूल अवस्था",
    ),
    _stage("Boll development", 0.58, 0.80, ["Protect bolls from bollworm", "Keep nutrition up"], sensitive=True, note="Rain at boll development causes boll rot", kn="ಹಣ್ಣು ಬೆಳವಣಿಗೆ", hi="कपास टिंडा विकास"),
    _stage(
        "Boll opening and picking",
        0.80,
        1.0,
        ["Pick in dry weather", "Keep picked kapas dry and clean"],
        sensitive=True,
        note="Rain during picking downgrades fibre quality",
        kn="ಕೊಯ್ಲು ಹಂತ",
        hi="कटाई अवस्था",
    ),
]

GROUNDNUT_STAGES: StageBlueprint = [
    _stage("Emergence", 0.0, 0.12, ["Check plant stand", "Weed early"], kn="ಮೊಳಕೆ ಹಂತ", hi="अंकुरण अवस्था"),
    _stage("Vegetative", 0.12, 0.34, ["Earth up rows", "Apply gypsum at pegging"], kn="ಬೆಳವಣಿಗೆ ಹಂತ", hi="वानस्पतिक अवस्था"),
    _stage(
        "Flowering and pegging",
        0.34, 0.58,
        ["Keep soil moist at pegging", "Scout for leaf miner"],
        sensitive=True,
        note="Pegging is highly sensitive to moisture stress",
        kn="ಹೂ ಮತ್ತು ಬೇರು ಇಳಿಯುವ ಹಂತ",
        hi="फूल और सुई अवस्था",
    ),
    _stage("Pod development", 0.58, 0.85, ["Maintain moisture", "Watch for tikka leaf spot"], sensitive=True, note="Pod filling needs moisture", kn="ಕಾಯಿ ಬೆಳವಣಿಗೆ", hi="फली विकास"),
    _stage(
        "Maturity and harvest",
        0.85, 1.0,
        ["Harvest when inner shell shows dark veins", "Dry pods to safe moisture"],
        sensitive=True,
        note="Rain at harvest causes in-shell sprouting and aflatoxin risk",
        kn="ಪಕ್ವ ಮತ್ತು ಕೊಯ್ಲು",
        hi="पकाई और कटाई",
    ),
]

SUGARCANE_STAGES: StageBlueprint = [
    _stage("Germination", 0.0, 0.10, ["Keep soil moist for sprouting", "Gap fill"], kn="ಮೊಳಕೆ ಹಂತ", hi="अंकुरण अवस्था"),
    _stage("Tillering", 0.10, 0.34, ["Earth up", "Control weeds"], kn="ಪೊದೆ ಹಂತ", hi="कल्ले अवस्था"),
    _stage("Grand growth", 0.34, 0.72, ["Propping and tying", "Split nitrogen doses"], sensitive=True, note="Grand growth needs assured moisture", kn="ಬೆಳವಣಿಗೆ ಹಂತ", hi="वृद्धि अवस्था"),
    _stage("Maturity", 0.72, 0.90, ["Stop irrigation before harvest", "Arrange crushing slot"], sensitive=True, note="Water logging before harvest reduces recovery", kn="ಪಕ್ವ ಹಂತ", hi="पकाई अवस्था"),
    _stage("Harvest", 0.90, 1.0, ["Harvest at 10-12 months", "Send to mill within 48 hours"], sensitive=True, note="Delayed crushing after harvest loses sucrose", kn="ಕೊಯ್ಲು ಹಂತ", hi="कटाई अवस्था"),
]

BANANA_STAGES: StageBlueprint = [
    _stage("Establishment", 0.0, 0.12, ["Plant healthy suckers", "Provide support"], kn="ಸ್ಥಾಪನೆ ಹಂತ", hi="स्थापना अवस्था"),
    _stage("Vegetative", 0.12, 0.46, ["Desuckering", "Split fertilizer doses"], kn="ಬೆಳವಣಿಗೆ ಹಂತ", hi="वानस्पतिक अवस्था"),
    _stage("Shooting", 0.46, 0.62, ["Prop the pseudostem", "Scout for pseudostem borer"], sensitive=True, note="Shooting is sensitive to wind and water stress", kn="ಹೂ ಹೊರಡುವ ಹಂತ", hi="फूल निकलने की अवस्था"),
    _stage("Bunch development", 0.62, 0.90, ["Bunch covering", "Maintain irrigation"], sensitive=True, note="Rain and wind at bunch stage cause bruising", kn="ಗೊಂಚಲು ಬೆಳವಣಿಗೆ", hi="गुच्छा विकास"),
    _stage("Harvest", 0.90, 1.0, ["Harvest at 3/4 maturity for transport", "Handle bunches without bruising"], sensitive=True, note="Rain at harvest causes finger scarring", kn="ಕೊಯ್ಲು ಹಂತ", hi="कटाई अवस्था"),
]

ARECANUT_STAGES: StageBlueprint = [
    _stage("Establishment", 0.0, 0.14, ["Provide shade in year one", "Mulch the basin"], kn="ಸ್ಥಾಪನೆ ಹಂತ", hi="स्थापना अवस्था"),
    _stage("Vegetative", 0.14, 0.55, ["Weed basins", "Apply FYM and potash"], kn="ಬೆಳವಣಿಗೆ ಹಂತ", hi="वानस्पतिक अवस्था"),
    _stage("Inflorescence", 0.55, 0.72, ["Watch for inflorescence rot in wet spells"], sensitive=True, note="Heavy rain at inflorescence causes rot", kn="ಹೂಗೊಂಚಲು ಹಂತ", hi="पुष्पगुच्छ अवस्था"),
    _stage("Nut development", 0.72, 0.92, ["Spray for nut borer only on scouting", "Maintain basin moisture"], sensitive=True, note="Moisture stress increases nut drop", kn="ಅಡಿಕೆ ಬೆಳವಣಿಗೆ", hi="सुपारी विकास"),
    _stage("Harvest window", 0.92, 1.0, ["Harvest bunches at correct maturity", "Dry nuts on clean platform"], sensitive=True, note="Rain during drying spoils nut colour", kn="ಕೊಯ್ಲು ಹಂತ", hi="कटाई अवस्था"),
]

COFFEE_STAGES: StageBlueprint = [
    _stage("Establishment", 0.0, 0.16, ["Provide shade", "Mulch and protect from sun"], kn="ಸ್ಥಾಪನೆ ಹಂತ", hi="स्थापना अवस्था"),
    _stage("Vegetative", 0.16, 0.52, ["Prune and desucker", "Apply shade-tree leaf mulch"], kn="ಬೆಳವಣಿಗೆ ಹಂತ", hi="वानस्पतिक अवस्था"),
    _stage(
        "Blossom (flowering)",
        0.52,
        0.66,
        ["Watch blossom showers", "Scout for berry borer"],
        sensitive=True,
        note="Blossom showers decide fruit set; excess rain causes flower drop",
        kn="ಹೂ ಬಿಡುವ ಹಂತ",
        hi="फूल अवस्था",
    ),
    _stage("Berry development", 0.66, 0.88, ["Maintain shade", "Monitor white stem borer"], sensitive=True, note="Berry development needs even moisture", kn="ಕಾಯಿ ಬೆಳವಣಿಗೆ", hi="बेरी विकास"),
    _stage("Ripening and harvest", 0.88, 1.0, ["Pick only ripe berries", "Keep picked fruit on raised beds"], sensitive=True, note="Rain during picking and drying lowers quality", kn="ಕೊಯ್ಲು ಹಂತ", hi="कटाई अवस्था"),
]


CROPS: list[dict[str, Any]] = [
    {
        "crop_key": "paddy",
        "crop_name": "Paddy (rice)",
        "local_names": {"kn": "ಭತ್ತ", "hi": "धान"},
        "stages": PADDY_STAGES,
        "season_notes": "Kharif main season; summer paddy where canal water is available.",
        "varieties": [
            {
                "variety": "Jyothi (BPT-1525)",
                "duration_min_days": 135,
                "duration_max_days": 150,
                "regions": ["Coastal Zone", "Hill Zone", "Southern Dry Zone", "Eastern Dry Zone"],
                "source": CROP_SOURCE_ICAR,
            },
            {
                "variety": "IR-64",
                "duration_min_days": 120,
                "duration_max_days": 130,
                "regions": ["Coastal Zone", "Southern Dry Zone", "Eastern Dry Zone", "Northern Dry Zone"],
                "source": CROP_SOURCE_ICAR,
            },
            {
                "variety": "BPT-5204 (Samba Mahsuri)",
                "duration_min_days": 145,
                "duration_max_days": 160,
                "regions": ["Coastal Zone", "Southern Dry Zone", "Eastern Dry Zone"],
                "source": CROP_SOURCE_ICAR,
            },
            {
                "variety": "Kaveri (IET-13916)",
                "duration_min_days": 115,
                "duration_max_days": 125,
                "regions": ["Northern Dry Zone", "Eastern Dry Zone", "Southern Dry Zone"],
                "source": CROP_SOURCE_UAS,
            },
        ],
    },
    {
        "crop_key": "ragi",
        "crop_name": "Ragi (finger millet)",
        "local_names": {"kn": "ರಾಗಿ", "hi": "रागी"},
        "stages": RAGI_STAGES,
        "season_notes": "Kharif and late-kharif staple; drought tolerant.",
        "varieties": [
            {
                "variety": "GPU-28",
                "duration_min_days": 105,
                "duration_max_days": 115,
                "regions": ["Southern Dry Zone", "Eastern Dry Zone", "Northern Dry Zone"],
                "source": CROP_SOURCE_UAS,
            },
            {
                "variety": "ML-365",
                "duration_min_days": 110,
                "duration_max_days": 120,
                "regions": ["Eastern Dry Zone", "Southern Dry Zone", "Hill Zone"],
                "source": CROP_SOURCE_UAS,
            },
        ],
    },
    {
        "crop_key": "maize",
        "crop_name": "Maize",
        "local_names": {"kn": "ಮೆಕ್ಕೆಜೋಳ", "hi": "मक्का"},
        "stages": MAIZE_STAGES,
        "season_notes": "Kharif and rabi maize; rabi crop needs assured irrigation.",
        "varieties": [
            {
                "variety": "NAH-1137",
                "duration_min_days": 95,
                "duration_max_days": 105,
                "regions": ["Eastern Dry Zone", "Southern Dry Zone", "Northern Dry Zone"],
                "source": CROP_SOURCE_UAS,
            },
            {
                "variety": "CP-838",
                "duration_min_days": 100,
                "duration_max_days": 112,
                "regions": ["Northern Dry Zone", "Eastern Dry Zone"],
                "source": CROP_SOURCE_UAS,
            },
        ],
    },
    {
        "crop_key": "tomato",
        "crop_name": "Tomato",
        "local_names": {"kn": "ಟೊಮೇಟೊ", "hi": "टमाटर"},
        "stages": TOMATO_STAGES,
        "season_notes": "Transplanted across seasons; rain at ripening is the main market risk.",
        "varieties": [
            {
                "variety": "Arka Rakshak",
                "duration_min_days": 110,
                "duration_max_days": 125,
                "regions": ["Eastern Dry Zone", "Southern Dry Zone", "Northern Dry Zone"],
                "source": CROP_SOURCE_HORT,
            },
            {
                "variety": "Arka Samrat",
                "duration_min_days": 115,
                "duration_max_days": 130,
                "regions": ["Eastern Dry Zone", "Southern Dry Zone"],
                "source": CROP_SOURCE_HORT,
            },
        ],
    },
    {
        "crop_key": "groundnut",
        "crop_name": "Groundnut",
        "local_names": {"kn": "ಶೇಂಗಾ", "hi": "मूंगफली"},
        "stages": GROUNDNUT_STAGES,
        "season_notes": "Kharif and summer crop; harvest rain raises aflatoxin risk.",
        "varieties": [
            {
                "variety": "TMV-2",
                "duration_min_days": 100,
                "duration_max_days": 110,
                "regions": ["Northern Dry Zone", "Eastern Dry Zone", "Southern Dry Zone"],
                "source": CROP_SOURCE_UAS,
            },
        ],
    },
    {
        "crop_key": "cotton",
        "crop_name": "Cotton",
        "local_names": {"kn": "ಹತ್ತಿ", "hi": "कपास"},
        "stages": COTTON_STAGES,
        "season_notes": "Kharif cotton in the northern dry zone.",
        "varieties": [
            {
                "variety": "DCH-32",
                "duration_min_days": 165,
                "duration_max_days": 180,
                "regions": ["Northern Dry Zone"],
                "source": CROP_SOURCE_UAS,
            },
        ],
    },
    {
        "crop_key": "sugarcane",
        "crop_name": "Sugarcane",
        "local_names": {"kn": "ಕಬ್ಬು", "hi": "गन्ना"},
        "stages": SUGARCANE_STAGES,
        "season_notes": "Annual crop with 10-12 month crushing cycle.",
        "varieties": [
            {
                "variety": "Co-86032",
                "duration_min_days": 330,
                "duration_max_days": 365,
                "regions": ["Southern Dry Zone", "Northern Dry Zone", "Coastal Zone"],
                "source": CROP_SOURCE_UAS,
            },
        ],
    },
    {
        "crop_key": "banana",
        "crop_name": "Banana",
        "local_names": {"kn": "ಬಾಳೆ", "hi": "केला"},
        "stages": BANANA_STAGES,
        "season_notes": "Perennial-planted horticulture crop, harvested 10-12 months after planting.",
        "varieties": [
            {
                "variety": "Grand Naine (G-9)",
                "duration_min_days": 300,
                "duration_max_days": 330,
                "regions": ["Southern Dry Zone", "Eastern Dry Zone", "Coastal Zone"],
                "source": CROP_SOURCE_HORT,
            },
        ],
    },
    {
        "crop_key": "arecanut",
        "crop_name": "Arecanut",
        "local_names": {"kn": "ಅಡಿಕೆ", "hi": "सुपारी"},
        "stages": ARECANUT_STAGES,
        "season_notes": "Perennial plantation; first bearing from about year four, harvest cycles repeat annually.",
        "varieties": [
            {
                "variety": "Mangala",
                "duration_min_days": 1460,
                "duration_max_days": 1825,
                "regions": ["Coastal Zone", "Hill Zone"],
                "source": CROP_SOURCE_PLANT,
            },
        ],
    },
    {
        "crop_key": "coffee",
        "crop_name": "Coffee (arabica)",
        "local_names": {"kn": "ಕಾಫಿ", "hi": "कॉफ़ी"},
        "stages": COFFEE_STAGES,
        "season_notes": "Shade-grown perennial; blossom showers drive fruit set.",
        "varieties": [
            {
                "variety": "Sln.9",
                "duration_min_days": 1095,
                "duration_max_days": 1460,
                "regions": ["Hill Zone"],
                "source": CROP_SOURCE_PLANT,
            },
        ],
    },
]


def expand_stages(variety_row: dict[str, Any], blueprint: StageBlueprint) -> list[dict[str, Any]]:
    """Expand a fraction blueprint into day ranges for one variety.

    Starts at day 0 (planting day) and ends exactly at `duration_max_days`, so
    the stage schedule always agrees with the harvest window.
    """
    dmin = int(variety_row["duration_min_days"])
    dmax = int(variety_row["duration_max_days"])
    mid = (dmin + dmax) / 2
    rows: list[dict[str, Any]] = []
    for seq, stage in enumerate(blueprint):
        start_day = int(round(stage["start_fraction"] * mid))
        end_day = int(round(stage["end_fraction"] * mid))
        if seq == 0:
            start_day = 0
        if seq == len(blueprint) - 1:
            end_day = dmax
        if end_day <= start_day:
            end_day = start_day + 1
        rows.append(
            {
                "seq": seq,
                "name": stage["name"],
                "local_names": stage["local_names"],
                "start_day": start_day,
                "end_day": end_day,
                "is_sensitive": bool(stage["is_sensitive"]),
                "sensitivity_note": stage["sensitivity_note"],
                "activities": list(stage["activities"]),
            }
        )
    return rows


def iter_catalogue_rows():
    """Yield (crop, variety, stages) tuples for seeding."""
    for order, crop in enumerate(CROPS):
        for variety in crop["varieties"]:
            yield crop, variety, expand_stages(variety, crop["stages"]), order
