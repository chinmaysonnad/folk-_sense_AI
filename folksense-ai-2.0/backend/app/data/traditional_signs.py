"""Folk signs used only by the chatbot, on top of the measured indicator catalogue.

These are traditional beliefs with NO measured hit rate in our data. They are
not part of the validation engine (no thresholds), so the chatbot must always
present them as "a traditional belief, not yet measured in our data".

Each reading has a type:
  rain    - predicts rain soon (checked against the forecast)
  dry     - predicts a dry spell (checked against the forecast)
  pest    - points to insects or pests in the field (not a weather claim)
  season  - a whole-season hint (the short forecast cannot confirm it)
"""

from __future__ import annotations

from typing import Any

TRADITIONAL_SIGNS: list[dict[str, Any]] = [
    {
        "code": "peacock_gathering",
        "name": "Peacocks gathering or dancing in the field",
        "local_names": {"hi": "खेत में मोरों का झुंड / मोर का नाचना", "kn": "ಹೊಲದಲ್ಲಿ ನವಿಲುಗಳ ಹಿಂಡು / ನವಿಲು ಕುಣಿತ"},
        "organism_terms": ["peacock", "peahen", "peafowl", "mor", "मोर", "मोरनी", "ನವಿಲು", "navilu", "मोराचा"],
        "behaviour_terms": [
            "swarm", "swarming", "gather", "gathering", "flock", "many", "lot", "lots", "dance", "dancing",
            "eating", "pecking", "feeding", "field", "crowd",
            "झुंड", "नाच", "बहुत", "सारे", "चुग", "खा रहे",
            "ಹಿಂಡು", "ಗುಂಪು", "ಕುಣಿ", "ತುಂಬಾ", "ಹೆಚ್ಚು",
        ],
        "readings": [
            {"type": "rain", "text": "Folk saying: when peacocks come out into the open and dance, rain clouds are close and showers are coming, especially around the start of the monsoon."},
            {"type": "pest", "text": "Farmers also read a flock of peacocks feeding in one field as a sign that insects, grubs, locusts or worms are plentiful there, because the birds come to hunt them."},
        ],
        "follow_up": "Are the peacocks pecking insects off the crop and soil, or eating seeds and young shoots?",
        "region": "Across India",
    },
    {
        "code": "crow_nest_height",
        "name": "Crows building nests high or low in trees",
        "local_names": {"hi": "कौवे का घोंसला ऊँचा या नीचा", "kn": "ಕಾಗೆಯ ಗೂಡು ಎತ್ತರ ಅಥವಾ ತಗ್ಗು"},
        "organism_terms": ["crow", "crows", "कौवा", "कौआ", "कौवे", "कौए", "कावळा", "ಕಾಗೆ", "kaage", "kauwa"],
        "behaviour_terms": ["nest", "nests", "nesting", "high", "low", "top", "घोंसला", "ऊँच", "ऊंच", "नीच", "घरटे", "ಗೂಡು", "ಎತ್ತರ", "ತಗ್ಗ"],
        "readings": [
            {"type": "season", "text": "Folk saying: crows nesting high on the treetop before the monsoon mean a good rainy season; nests built low on the branches mean weak or late rain."},
        ],
        "follow_up": "Are the crows building their nests near the treetop or low on the branches?",
        "region": "Across India",
    },
    {
        "code": "sparrow_dust_bath",
        "name": "Sparrows bathing in dust",
        "local_names": {"hi": "चिड़िया का धूल में नहाना", "kn": "ಗುಬ್ಬಚ್ಚಿ ಧೂಳಿನಲ್ಲಿ ಸ್ನಾನ"},
        "organism_terms": ["sparrow", "sparrows", "गौरैया", "चिड़िया", "चिड़ियां", "चिमणी", "ಗುಬ್ಬಚ್ಚಿ", "gubbachi", "chidiya"],
        "behaviour_terms": ["dust", "bath", "bathing", "rolling", "धूल", "धूर", "नहा", "माती", "ಧೂಳು", "ಸ್ನಾನ"],
        "readings": [
            {"type": "rain", "text": "Ghagh-Bhaddari saying: when sparrows bathe in the dust, rain is coming soon."},
        ],
        "follow_up": "",
        "region": "North India (Ghagh-Bhaddari sayings), also told widely",
    },
    {
        "code": "partridge_clouds",
        "name": "Clouds patterned like partridge feathers",
        "local_names": {"hi": "तीतर पंखी बादल", "kn": "ಗರಿಯಂತಹ ತುಂಡು ಮೋಡಗಳು"},
        "organism_terms": ["cloud", "clouds", "बादल", "बादरी", "ढग", "ಮೋಡ", "megh", "मेघ"],
        "behaviour_terms": ["partridge", "feather", "feathers", "patch", "patches", "scales", "rippled", "तीतर", "पंख", "ಗರಿ"],
        "readings": [
            {"type": "rain", "text": "Ghagh-Bhaddari saying 'तीतर पंखी बादरी': clouds spread like partridge feathers bring rain."},
        ],
        "follow_up": "What do the clouds look like: small rippled patches like feathers, or thick dark clouds?",
        "region": "North India (Ghagh-Bhaddari sayings)",
    },
    {
        "code": "east_wind",
        "name": "Steady east wind (purvai) in the rainy season",
        "local_names": {"hi": "पुरवाई / पूर्वी हवा", "kn": "ಮೂಡಣ ಗಾಳಿ"},
        "organism_terms": ["east wind", "easterly", "purvai", "purva", "पुरवाई", "पुरवैया", "पुरवइया", "पूर्वी हवा", "पूर्वेचा वारा", "ಮೂಡಣ ಗಾಳಿ", "ಪೂರ್ವದ ಗಾಳಿ"],
        "behaviour_terms": [],
        "readings": [
            {"type": "rain", "text": "Folk saying: a steady east wind (purvai) in the rainy season carries rain clouds in."},
        ],
        "follow_up": "",
        "region": "North and central India",
    },
    {
        "code": "west_wind",
        "name": "Strong west wind (pachhua) in the rainy season",
        "local_names": {"hi": "पछुआ हवा", "kn": "ಪಡುವಣ ಗಾಳಿ"},
        "organism_terms": ["west wind", "westerly", "pachhua", "पछुआ", "पछुवा", "पश्चिमी हवा", "पश्चिमेचा वारा", "ಪಡುವಣ ಗಾಳಿ", "ಪಶ್ಚಿಮದ ಗಾಳಿ"],
        "behaviour_terms": [],
        "readings": [
            {"type": "dry", "text": "Folk saying: a strong west wind (pachhua) in the rains drives the clouds away and brings a dry spell."},
        ],
        "follow_up": "",
        "region": "North and central India",
    },
    {
        "code": "moon_halo",
        "name": "Ring (halo) around the moon",
        "local_names": {"hi": "चाँद के चारों ओर घेरा (चंद्र कुंडल)", "kn": "ಚಂದ್ರನ ಸುತ್ತ ಕೊಡೆ / ಬಳೆ"},
        "organism_terms": ["moon", "चाँद", "चांद", "चंद्र", "चंद्रमा", "ಚಂದ್ರ", "ಚಂದಿರ", "chand"],
        "behaviour_terms": ["ring", "halo", "circle", "घेरा", "कुंडल", "गोल", "खळे", "ಕೊಡೆ", "ಬಳೆ", "ವೃತ್ತ"],
        "readings": [
            {"type": "rain", "text": "Folk saying: a ring around the moon means rain within a day or two."},
        ],
        "follow_up": "",
        "region": "Across India",
    },
    {
        "code": "amaltas_bloom",
        "name": "Golden shower tree (amaltas) in full bloom",
        "local_names": {"hi": "अमलतास का पूरा फूलना", "kn": "ಕಕ್ಕೆ ಮರ ಹೂ ಬಿಡುವುದು"},
        "organism_terms": ["amaltas", "golden shower", "cassia fistula", "अमलतास", "बहावा", "ಕಕ್ಕೆ", "kakke"],
        "behaviour_terms": ["bloom", "blooming", "flower", "flowering", "flowers", "फूल", "फुल", "ಹೂ"],
        "readings": [
            {"type": "season", "text": "Folk belief: when the amaltas tree is in full yellow bloom, the monsoon arrives about 45 days later."},
        ],
        "follow_up": "",
        "region": "Across India",
    },
]

# Extra behaviour words for the measured indicator catalogue, so that the
# chatbot can tell e.g. "peacocks calling" from "peacocks gathering".
INDICATOR_BEHAVIOUR: dict[str, list[str]] = {
    "ants_move_eggs": ["egg", "eggs", "brood", "carry", "carrying", "moving", "shift", "uphill", "higher", "अंडे", "अंडा", "अंडी", "ऊँच", "ऊंच", "ಮೊಟ್ಟೆ", "ಎತ್ತರ"],
    "ant_mound_raised": ["mound", "heap", "hill", "ढेर", "बांबी", "वारूळ", "ದಿಬ್ಬ", "ಹುತ್ತ"],
    "birds_low_flight": ["low", "flying low", "near the ground", "नीचे", "खाली", "ತಗ್ಗ"],
    "peacock_call": ["call", "calling", "calls", "cry", "crying", "scream", "screaming", "loud", "loudly", "sound", "noise", "बोल", "आवाज", "आवाज़", "पुकार", "ಕೂಗು", "ಕೂಗು"],
    "dragonfly_swarm": ["swarm", "swarming", "many", "lot", "झुंड", "बहुत", "ಗುಂಪು", "ತುಂಬಾ"],
    "frogs_croak": ["croak", "croaking", "calling", "sound", "noise", "loud", "टर्र", "आवाज", "ओरड", "ಕೂಗು", "ವಟಗುಟ್ಟ"],
    "termite_swarm": ["swarm", "swarming", "flying", "wings", "winged", "उड़", "उड", "ಹಾರು"],
    "cattle_restless": ["restless", "not eating", "refusing", "not grazing", "बेचैन", "ಚಡಪಡ"],
    "spider_dew_webs": ["dew", "web", "webs", "ओस", "जाले", "दव", "ಮಂಜು", "ಇಬ್ಬನಿ"],
    "wind_bamboo_whistle": ["whistle", "whistling", "सीटी", "शिट्टी", "ಸೀಟಿ"],
    "early_flowering": ["early", "जल्दी", "लवकर", "ಅಕಾಲಿಕ"],
    "aphid_buildup": [],
    "leaf_hopper_curl": [],
}
