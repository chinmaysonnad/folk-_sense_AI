"""Curated folk-indicator catalogue with deterministic validation rules.

Each indicator maps a field sign to a *checkable* prediction. The rule is what
the Validation Engine evaluates against measured weather (or verified pest
records); the language model only ever extracts these fields from the farmer's
words, it never computes reliability.

`patterns` is a multilingual lexicon (English, Kannada, Hindi, Marathi) used by
the offline field extractor. The farmer always confirms/corrects the extraction.
"""

from __future__ import annotations

from typing import Any

METRIC_RAIN_SUM = "rainfall_sum_mm"
METRIC_RAIN_MAX_DAY = "rainfall_max_daily_mm"
METRIC_TEMP_MAX = "temp_max_c"
METRIC_TEMP_MIN = "temp_min_c"
METRIC_PEST_PRESSURE = "verified_pest_pressure"

METRIC_LABELS = {
    METRIC_RAIN_SUM: "total rainfall (mm)",
    METRIC_RAIN_MAX_DAY: "maximum daily rainfall (mm)",
    METRIC_TEMP_MAX: "maximum temperature (C)",
    METRIC_TEMP_MIN: "minimum temperature (C)",
    METRIC_PEST_PRESSURE: "verified pest records",
}

METRIC_UNITS = {
    METRIC_RAIN_SUM: "mm",
    METRIC_RAIN_MAX_DAY: "mm",
    METRIC_TEMP_MAX: "C",
    METRIC_TEMP_MIN: "C",
    METRIC_PEST_PRESSURE: "records",
}


def _indicator(
    code: str,
    name: str,
    kn: str,
    hi: str,
    category: str,
    organism: str,
    behaviour: str,
    hypothesis: str,
    prediction: str,
    window_hours: int,
    metric: str,
    operator: str,
    threshold: float,
    patterns: list[str],
    *,
    requires_pest: bool = False,
    crops: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "code": code,
        "name": name,
        "local_names": {"kn": kn, "hi": hi},
        "category": category,
        "organism": organism,
        "behaviour": behaviour,
        "hypothesis": hypothesis,
        "prediction_statement": prediction,
        "window_hours": window_hours,
        "metric": metric,
        "operator": operator,
        "threshold": threshold,
        "patterns": patterns,
        "requires_pest_verification": requires_pest,
        "crops": crops or [],
    }


INDICATORS: list[dict[str, Any]] = [
    _indicator(
        "ants_move_eggs",
        "Ants carrying eggs to higher ground",
        "ಇರುವೆಗಳು ಮೊಟ್ಟೆಗಳನ್ನು ಎತ್ತರಕ್ಕೆ ಸಾಗಿಸುವುದು",
        "चींटियाँ अंडे ऊँची जगह ले जाना",
        "weather",
        "ants",
        "Ants were seen carrying eggs and larvae up out of the nest to higher ground",
        "Local saying: when ants shift their brood uphill, heavy rain is coming.",
        "Rainfall of at least 10 mm expected within 48 hours",
        48,
        METRIC_RAIN_SUM,
        ">=",
        10.0,
        [
            "ant", "ants", "ant egg", "ant eggs", "brood", "uphill",
            "ಇರುವೆ", "ಇರುವೆಗಳು", "ಮೊಟ್ಟೆ", "iruva", "iruve", "motte",
            "चींटी", "चींटियाँ", "अंडे", "cheenti", "chinti", "ande",
            "मुंगी", "मुंग्या", "अंडी", "mungi", "mungya", "andi",
        ],
    ),
    _indicator(
        "ant_mound_raised",
        "Ants raising a mound around the nest hole",
        "ಇರುವೆಯ ಗೂಡಿನ ಸುತ್ತ ಮಣ್ಣಿನ ದಿಬ್ಬ",
        "चींटी के बिल के चारों ओर मिट्टी का ढेर",
        "weather",
        "ants",
        "Ants built a raised soil mound around the nest entrance",
        "Local saying: a raised ant mound means the nest is being sealed against rain.",
        "Rainfall of at least 5 mm expected within 72 hours",
        72,
        METRIC_RAIN_SUM,
        ">=",
        5.0,
        [
            "ant mound", "ant hill", "mound around the hole", "nest hole",
            "ಇರುವೆ ಗೂಡು", "ಮಣ್ಣಿನ ದಿಬ್ಬ", "gudu",
            "चींटी का ढेर", "बिल", "deemak",
            "मुंगीचे वारूळ", "वारूळ", "गवताळ वारूळ", "warul",
        ],
    ),
    _indicator(
        "birds_low_flight",
        "Unusual low bird movement",
        "ಹಕ್ಕಿಗಳು ತಗ್ಗಿನಲ್ಲಿ ಹಾರುವುದು",
        "पक्षियों का नीचे उड़ना",
        "weather",
        "birds",
        "Birds were flying unusually low and gathering near the ground",
        "Local saying: low bird flight means air pressure is dropping before rain.",
        "Rainfall of at least 5 mm expected within 48 hours",
        48,
        METRIC_RAIN_SUM,
        ">=",
        5.0,
        [
            "bird", "birds", "low flight", "flying low", "flock",
            "ಹಕ್ಕಿ", "ಹಕ್ಕಿಗಳು", "hakki", "pakshi",
            "पक्षी", "चिड़िया", "chidiya", "pakshi",
            "पाखरू", "पाखरे", "pakharu", "pakhare",
        ],
    ),
    _indicator(
        "peacock_call",
        "Peacock calling repeatedly",
        "ನವಿಲು ಪದೇ ಪದೇ ಕೂಗುವುದು",
        "मोर का बार-बार बोलना",
        "weather",
        "peacock",
        "Peacocks were calling repeatedly through the afternoon",
        "Local saying: repeated peacock calls announce approaching rain.",
        "Rainfall of at least 2 mm expected within 24 hours",
        24,
        METRIC_RAIN_SUM,
        ">=",
        2.0,
        ["peacock", "peahen", "ನವಿಲು", "navilu", "मोर", "mor", "मोराचा आवाज"],
    ),
    _indicator(
        "dragonfly_swarm",
        "Dragonflies swarming",
        "ಸೊಳ್ಳೆಪರಿ / ಡ್ರಾಗನ್ ಫ್ಲೈ ಗುಂಪು",
        "व्याध पतंग का झुंड",
        "weather",
        "dragonflies",
        "Dragonflies were swarming in large numbers over the field",
        "Local saying: dragonfly swarms appear when humid air is moving in.",
        "Rainfall of at least 5 mm expected within 48 hours",
        48,
        METRIC_RAIN_SUM,
        ">=",
        5.0,
        [
            "dragonfly", "dragonflies", "swarm of dragonflies",
            "ಡ್ರಾಗನ್ ಫ್ಲೈ", "dragon fly",
            "व्याध पतंग", "dragonfly",
        ],
    ),
    _indicator(
        "frogs_croak",
        "Frogs croaking in a dry spell",
        "ಬರ ಸಮಯದಲ್ಲಿ ಕಪ್ಪೆಗಳು ಕೂಗುವುದು",
        "सूखे में मेंढक का टर्राना",
        "weather",
        "frogs",
        "Frogs started croaking loudly even though the weather was dry",
        "Local saying: frogs calling in dry weather sense rain coming.",
        "Rainfall of at least 5 mm expected within 24 hours",
        24,
        METRIC_RAIN_SUM,
        ">=",
        5.0,
        [
            "frog", "frogs", "croaking", "ಕಪ್ಪೆ", "kappe", "ಮೆಂಢಕ", "मेंढक", "mendhak",
            "बेडूक", "बेडक", "beduk",
        ],
    ),
    _indicator(
        "termite_swarm",
        "Termites swarming after first showers",
        "ಗೆದ್ದಲುಗಳು ಹಾರುವುದು",
        "दीमक का उड़ना",
        "weather",
        "termites",
        "Winged termites were swarming near the field after light showers",
        "Local saying: termite swarms mark the start of a wet spell.",
        "Rainfall of at least 10 mm expected within 72 hours",
        72,
        METRIC_RAIN_SUM,
        ">=",
        10.0,
        [
            "termite", "termites", "ಗೆದ್ದಲು", "geddalu", "दीमक", "deemak",
            "वाळवी", "valvi",
        ],
    ),
    _indicator(
        "cattle_restless",
        "Cattle restless and refusing to graze",
        "ದನಗಳು ಚಡಪಡಿಸುವುದು",
        "पशु बेचैन और चरने से मना करना",
        "weather",
        "cattle",
        "Cattle were restless, lying down early and refusing to graze",
        "Local saying: restless cattle feel the weather change before it arrives.",
        "Rainfall of at least 5 mm expected within 24 hours",
        24,
        METRIC_RAIN_SUM,
        ">=",
        5.0,
        [
            "cattle", "cow", "cows", "buffalo", "restless",
            "ದನ", "ಹಸು", "dana", "गाय", "पशु", "gai",
            "गुरे", "जनावरे", "बैल", "gure", "janavare", "bail",
        ],
    ),
    _indicator(
        "spider_dew_webs",
        "Heavy dew on spider webs at dawn",
        "ಮುಂಜಾನೆ ಜೇಡರ ಬಲೆಯ ಮೇಲೆ ಮಂಜು",
        "भोर में मकड़ी के जाले पर ओस",
        "weather",
        "spiders",
        "Spider webs were heavy with dew at dawn and no rain fell",
        "Local saying: heavy dawn dew means clear, dry weather will continue.",
        "Rainfall below 1 mm expected within 48 hours (dry spell)",
        48,
        METRIC_RAIN_SUM,
        "<",
        1.0,
        [
            "spider", "web", "dew",
            "ಜೇಡ", "ಬಲೆ", "ಮಂಜು", "jeda", "मकड़ी", "जाला", "ओस", "makdi",
            "कोळी", "जाळे", "दव", "koli", "jale", "dav",
        ],
    ),
    _indicator(
        "wind_bamboo_whistle",
        "Wind whistling through bamboo",
        "ಬಿದಿರಿನಲ್ಲಿ ಗಾಳಿ ಶಬ್ದ",
        "बाँस में हवा की सीटी",
        "weather",
        "wind",
        "Wind was whistling loudly through the bamboo clump at the field edge",
        "Local saying: a whistling bamboo wind carries rain behind it.",
        "Rainfall of at least 5 mm expected within 48 hours",
        48,
        METRIC_RAIN_SUM,
        ">=",
        5.0,
        [
            "bamboo", "wind whistle", "wind whistling",
            "ಬಿದಿರು", "ಗಾಳಿ", "bamboo", "बाँस", "हवा",
            "बांबू", "वारा", "सुसाट वारा", "bambu", "vara",
        ],
    ),
    _indicator(
        "early_flowering",
        "Unexpected early flowering",
        "ಅಕಾಲಿಕ ಹೂ ಬಿಡುವಿಕೆ",
        "असामयिक फूल आना",
        "phenology",
        "crop",
        "The crop flowered earlier than the usual calendar for this variety",
        "Local saying: early flowering follows a warm spell and signals heat stress.",
        "Maximum temperature of at least 35 C expected within 7 days",
        168,
        METRIC_TEMP_MAX,
        ">=",
        35.0,
        [
            "early flower", "flowering early", "flowers opened early",
            "ಹೂ ಬಿಟ್ಟ", "ಅಕಾಲಿಕ", "hoovu", "फूल", "phool",
            "लवकर फूल", "फुलणे", "बेमोसमी फूल", "lavkar phul",
        ],
    ),
    _indicator(
        "aphid_buildup",
        "Unusual aphid build-up on shoots",
        "ಚಿಗಟೆ/ಸಸ್ಯಹೇನು ಹೆಚ್ಚಳ",
        "माहू का असामान्य बढ़ना",
        "pest",
        "aphids",
        "Aphids were seen in unusually high numbers on tender shoots and leaves",
        "Local saying: an aphid build-up follows dry, still weather and precedes virus spread.",
        "Verified pest pressure recorded for this crop within 7 days",
        168,
        METRIC_PEST_PRESSURE,
        ">=",
        1.0,
        [
            "aphid", "aphids", "plant lice",
            "ಸಸ್ಯಹೇನು", "ಚಿಗಟೆ", "माहू", "maahu",
            "मावा", "मावे", "mava",
        ],
        requires_pest=True,
        crops=["tomato", "cotton", "groundnut"],
    ),
    _indicator(
        "leaf_hopper_curl",
        "Leaf curling with hoppers",
        "ಎಲೆ ಮುದುರಿಕೆ ಮತ್ತು ಹಾಪರ್ ಕೀಟ",
        "पत्ती मुड़ना और फुदका",
        "pest",
        "leafhoppers",
        "Leaves were curling and hoppers were jumping from the crop canopy",
        "Local saying: curling leaves with hoppers means sucking-pest pressure is building.",
        "Verified pest pressure recorded for this crop within 7 days",
        168,
        METRIC_PEST_PRESSURE,
        ">=",
        1.0,
        [
            "leaf curl", "leaf curling", "hopper", "hoppers",
            "ಎಲೆ ಮುದುರು", "ಹಾಪರ್", "फुदका", "पत्ती मुड़",
            "पान मुरगळणे", "पान मुरड", "तुडतुडे", "pan murgalne", "tudtude",
        ],
        requires_pest=True,
        crops=["paddy", "tomato", "cotton"],
    ),
]

# Everyday spoken words that browser speech-to-text produces for Hindi,
# Marathi and Kannada, beyond the formal names above. Keywords match at the
# start of a word after spelling folding (see interpretation.normalise_indic),
# so a stem such as "चींटि" covers चींटियां / चींटियों.
SPOKEN_PATTERNS: dict[str, list[str]] = {
    "ants_move_eggs": ["चींटि", "चीटि", "चींटे", "ಇರುವೆ"],
    "ant_mound_raised": ["बांबी", "मिट्टी का ढेर", "ಹುತ್ತ"],
    "birds_low_flight": ["चिड़ियां", "परिंदे", "पंछी", "ಪಕ್ಷಿ"],
    "peacock_call": ["मोर बोल", "ನವಿಲುಗಳು"],
    "dragonfly_swarm": ["ड्रैगनफ्लाई", "ड्रैगन फ्लाई", "ड्रेगनफ्लाई", "हेलीकॉप्टर कीड़ा", "चतुर", "ಡ್ರ್ಯಾಗನ್"],
    "frogs_croak": ["मेढक", "टर्र", "ಕಪ್ಪೆಗಳು"],
    "termite_swarm": ["ಈಸಲು"],
    "cattle_restless": ["मवेशी", "भैंस", "गाई", "म्हशी", "गुरं", "ಎಮ್ಮೆ", "ಎತ್ತುಗಳು"],
    "spider_dew_webs": ["जाले", "ಇಬ್ಬನಿ"],
    "wind_bamboo_whistle": ["सीटी", "शिट्टी", "ಸೀಟಿ"],
    "early_flowering": ["बौर", "मंजर", "जल्दी फूल", "मोहोर", "ಹೂವು"],
    "aphid_buildup": ["माहो", "चेपा", "ಹೇನು"],
    "leaf_hopper_curl": ["पत्तियां मुड़", "पत्ते मुड़", "फुदके", "ಜಿಗಿಹುಳು"],
}
for _ind in INDICATORS:
    for _word in SPOKEN_PATTERNS.get(_ind["code"], []):
        if _word not in _ind["patterns"]:
            _ind["patterns"].append(_word)

INDICATOR_BY_CODE: dict[str, dict[str, Any]] = {i["code"]: i for i in INDICATORS}

UNKNOWN_INDICATOR: dict[str, Any] = {
    "code": "unknown_sign",
    "name": "Unclassified field sign",
    "local_names": {"kn": "ವರ್ಗೀಕರಿಸದ ಕ್ಷೇತ್ರ ಚಿಹ್ನೆ", "hi": "अवर्गीकृत क्षेत्र संकेत"},
    "category": "unclassified",
    "organism": "",
    "behaviour": "",
    "hypothesis": "",
    "prediction_statement": "No automatic prediction - please choose the closest indicator",
    "window_hours": 48,
    "metric": METRIC_RAIN_SUM,
    "operator": ">=",
    "threshold": 5.0,
    "patterns": [],
    "requires_pest_verification": False,
    "crops": [],
}


def indicator_choices() -> list[dict[str, Any]]:
    """Indicator list for the farmer-facing confirmation dropdown."""
    out = []
    for ind in INDICATORS:
        out.append(
            {
                "code": ind["code"],
                "name": ind["name"],
                "local_names": ind["local_names"],
                "category": ind["category"],
                "prediction_statement": ind["prediction_statement"],
                "window_hours": ind["window_hours"],
                "requires_pest_verification": ind["requires_pest_verification"],
            }
        )
    out.append(
        {
            "code": UNKNOWN_INDICATOR["code"],
            "name": UNKNOWN_INDICATOR["name"],
            "local_names": UNKNOWN_INDICATOR["local_names"],
            "category": "unclassified",
            "prediction_statement": UNKNOWN_INDICATOR["prediction_statement"],
            "window_hours": 48,
            "requires_pest_verification": False,
        }
    )
    return out
