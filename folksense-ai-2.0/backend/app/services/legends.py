"""Farmer legends and proverbs: loading and turning them into chatbot signs.

Drop any file named backend/data/farmer_legends_*.json in place and restart the
backend (or run `python -m app.scripts.load_legends` to check it first). Each
file is a JSON list of entries:

    id, category, observed, behaviour, proverb_text, meaning_en,
    prediction, time_scale ("short_term" | "seasonal")
    optional: name_hi, name_kn, meaning_hi, meaning_kn

Rules:
- proverb_text is kept exactly as written (never corrected or translated).
- Every legend is a traditional belief: hit_rate is always None and the status
  is "traditional belief, not yet measured". Measured indicator hit rates are
  never touched.
- Files are read in name order; a later file with the same id replaces the
  earlier entry (upsert by id).
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

logger = logging.getLogger("folksense.legends")

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
FILE_GLOB = "farmer_legends_*.json"
REQUIRED = ("id", "observed", "time_scale")  # plus meaning_en OR prediction; proverb_text may be null or absent
EXCLUDE_PREFIX = "do not use"  # conflict_note starting with this keeps the entry out of every answer
PATCH_FILE = "legend_patches_source_explanations.json"
LAST_EXCLUDED: list[str] = []  # ids left out at the last load (for the loader report)
EXCLUDED_ENTRIES: dict[str, dict] = {}  # kept only to recognise (and refuse) messages about them
TIME_SCALES = ("short_term", "seasonal")
LANGUAGE_FIELDS = ("name_hi", "name_kn", "meaning_hi", "meaning_kn")
STATUS = "traditional belief, not yet measured"
SOURCE = "farmer legend"

# Words farmers may type for the English words used in the legends. This is a
# matching glossary only; it never changes or translates a proverb.
GLOSSARY: dict[str, list[str]] = {
    "camel": ["camel", "ऊँट", "ऊंट", "उंट", "ಒಂಟೆ", "oont", "unt"],
    "restless": ["restless", "bechain", "बेचैन", "बैचेन", "ಚಡಪಡ", "ಅಶಾಂತ", "running", "agitated"],
    "moon": ["moon", "चाँद", "चांद", "चंद्र", "चंद्रमा", "ಚಂದ್ರ", "ಚಂದಿರ", "chand", "chaand"],
    "purnima": ["purnima", "poornima", "punam", "full moon", "पूर्णिमा", "पूनम", "ಹುಣ್ಣಿಮೆ", "ಪೂರ್ಣಿಮೆ"],
    "ashadha": ["ashadha", "ashadh", "asadh", "asadha", "aashadh", "आषाढ़", "आषाढ", "असाढ़", "असाढ", "ಆಷಾಢ"],
    "clear": ["clear", "cloudless", "साफ", "निर्मल", "ಸ್ಪಷ್ಟ", "ನಿರ್ಮಲ", "bright"],
    "ashwin": ["ashwin", "ashvin", "asoj", "aasoj", "aasojan", "आश्विन", "असोज", "आसोज", "ಆಶ್ವಯುಜ"],
    "nakshatra": ["nakshatra", "nakshatras", "नक्षत्र", "ನಕ್ಷತ್ರ"],
    "adra": ["adra", "ardra", "aadra", "आर्द्रा", "आद्रा", "अद्रा", "ಆರ್ದ್ರಾ", "ಆರಿದ್ರಾ"],
    "punarvasu": ["punarvasu", "punarbasu", "पुनर्वसु", "ಪುನರ್ವಸು"],
    "agastya": ["agastya", "agasti", "agastay", "अगस्त्य", "अगस्ती", "ಅಗಸ್ತ್ಯ"],
    "star": ["star", "tara", "तारा", "सितारा", "ತಾರೆ", "ನಕ್ಷತ್ರ"],
    "akha": ["akha", "akshaya", "akha teej", "akshaya tritiya", "आखा तीज", "अखा तीज", "अक्षय तृतीया", "ಅಕ್ಷಯ ತೃತೀಯ"],
    "teej": ["teej", "tritiya", "तीज", "तृतीया", "ತೃತೀಯ"],
    "guru": ["guru", "jupiter", "गुरु", "बृहस्पति", "ಗುರು"],
    "rohini": ["rohini", "रोहिणी", "ರೋಹಿಣಿ"],
    "conjunction": ["conjunction", "yog", "yoga", "योग", "संयोग", "ಯೋಗ"],
    "sky": ["sky", "aasman", "asman", "akash", "aakash", "आसमान", "आकाश", "अंबर", "अम्बर", "ಆಕಾಶ", "ಬಾನು"],
    "green": ["green", "hara", "हरा", "हरी", "हरे", "ಹಸಿರು"],
    "yellow": ["yellow", "peela", "pila", "पीला", "पीली", "पीले", "ಹಳದಿ"],
    "red": ["red", "laal", "lal", "लाल", "ಕೆಂಪು", "orange"],
    "clouds": ["cloud", "clouds", "cloudy", "badal", "megh", "बादल", "मेघ", "ಮೋಡ", "ಮುಗಿಲು"],
    "lightning": ["lightning", "bijli", "बिजली", "ಮಿಂಚು"],
    "navami": ["navami", "nomi", "नवमी", "ನವಮಿ"],
    "overnight": ["overnight", "all night", "night", "raat", "रात", "रातभर", "ರಾತ್ರಿ"],
    "appears": ["appear", "appears", "appeared", "rise", "rises", "rising", "risen", "rose", "seen", "visible", "दिखा", "दिखाई", "उगा", "निकला", "ಕಾಣಿಸ", "ಉದಯ"],
    "light": ["drizzle", "हल्की बारिश", "बूंदाबांदी", "ತುಂತುರು"],
    "bharani": ["bharani", "भरणी", "ಭರಣಿ"],
    "anuradha": ["anuradha", "अनुराधा", "ಅನುರಾಧಾ"],
    "mrigashira": ["mrigashira", "mrigshira", "mrigsira", "mrig", "मृगशिरा", "मृगशीर्ष", "ಮೃಗಶಿರ"],
    "uttara": ["uttara", "uttra", "उत्तरा", "ಉತ್ತರಾ"],
    "sankranti": ["sankranti", "sankranthi", "संक्रांति", "ಸಂಕ್ರಾಂತಿ"],
    "halo": ["halo", "ring", "circle", "kundal", "घेरा", "कुंडल", "मंडल", "खळे", "ಕೊಡೆ", "ಬಳೆ", "ವೃತ್ತ"],
    "sun": ["sun", "suraj", "sooraj", "सूरज", "सूर्य", "ಸೂರ್ಯ"],
    "rainbow": ["rainbow", "indradhanush", "इंद्रधनुष", "इन्द्रधनुष", "ಕಾಮನಬಿಲ್ಲು"],
    "sunrise": ["sunrise", "dawn", "early morning", "सूर्योदय", "सुबह", "ಸೂರ್ಯೋದಯ", "ಮುಂಜಾನೆ"],
    "sunset": ["sunset", "dusk", "सूर्यास्त", "शाम", "ಸೂರ್ಯಾಸ್ತ", "ಸಂಜೆ"],
    "eagle": ["eagle", "kite", "cheel", "चील", "गरुड़", "ಹದ್ದು", "ಗರುಡ"],
    "ground": ["ground", "land", "zameen", "ज़मीन", "जमीन", "धरती", "ನೆಲ"],
    "sit": ["sit", "sits", "sitting", "sat", "बैठ", "ಕುಳಿತ"],
    "feather": ["feather", "feathers", "pankh", "पंख", "ಗರಿ", "mackerel"],
    "partridge": ["partridge", "teetar", "titar", "तीतर", "ತಿತ್ತಿರಿ", "ಕೌಜುಗ"],
    "thunder": ["thunder", "thundering", "garaj", "गरज", "गड़गड़ाहट", "ಗುಡುಗು", "storm", "तूफान", "ಬಿರುಗಾಳಿ"],
    "morning": ["morning", "subah", "सुबह", "सवेरे", "ಬೆಳಿಗ್ಗೆ"],
    "friday": ["friday", "shukrawar", "शुक्रवार", "ಶುಕ್ರವಾರ"],
    "saturday": ["saturday", "shaniwar", "शनिवार", "ಶನಿವಾರ"],
    "snake": ["snake", "snakes", "saanp", "sanp", "सांप", "साँप", "ಹಾವು", "reptile", "reptiles"],
    "frog": ["frog", "frogs", "mendhak", "मेंढक", "मेढक", "ಕಪ್ಪೆ"],
    "insects": ["insect", "insects", "keede", "कीड़े", "कीट", "ಕೀಟ", "ಹುಳು"],
    "leaving": ["coming out", "out of", "leaving", "emerging", "निकल", "बाहर", "ಹೊರಗೆ", "ಹೊರ ಬರು"],
    "lapwing": ["lapwing", "titudi", "titodi", "tithari", "टिटहरी", "टिटोडी", "टिटुडी", "ಟಿಟ್ಟಿಭ"],
    "nest": ["nest", "nests", "nesting", "ghonsla", "घोंसला", "घोसला", "ಗೂಡು"],
    "khejri": ["khejri", "khejda", "khejra", "shami", "खेजड़ी", "खेजड़ा", "शमी", "ಬನ್ನಿ"],
    "flower": ["flower", "flowers", "flowered", "flowering", "bloom", "phool", "फूल", "ಹೂ"],
    "fly": ["fly", "flies", "makhi", "मक्खी", "ನೊಣ"],
    "heat": ["heat", "hot", "garmi", "गर्मी", "तपन", "ಸೆಖೆ", "ಬಿಸಿಲು"],
    # animals, birds, insects, plants
    "peacock": ["peacock", "peahen", "peafowl", "mor", "मोर", "मोरनी", "ನವಿಲು", "navilu"],
    "papiho": ["papiho", "papiha", "papeeha", "pipiha", "hawk-cuckoo", "hawk cuckoo", "पपीहा", "पपैया", "पपीहो"],
    "dance": ["dance", "dances", "dancing", "nach", "नाच", "नाचना", "नाचते", "ಕುಣಿ", "ನರ್ತನ"],
    "calling": ["call", "calls", "calling", "bol", "बोल", "आवाज", "पुकार", "ಕೂಗು"],
    "sparrow": ["sparrow", "chidiya", "goraiya", "गौरैया", "चिड़िया", "चिडिया", "चिमणी", "ಗುಬ್ಬಚ್ಚಿ", "ಗುಬ್ಬಿ"],
    "bathing": ["bath", "bathe", "bathes", "bathing", "नहा", "नहाना", "नहाती", "ಸ್ನಾನ"],
    "water": ["water", "pani", "पानी", "जल", "ನೀರು"],
    "dust": ["dust", "dhool", "धूल", "धूर", "ಧೂಳು"],
    "fox": ["fox", "lomdi", "लोमड़ी", "लोमडी", "लोमड़ियाँ", "ನರಿ"],
    "jackal": ["jackal", "siyar", "gidad", "सियार", "गीदड़", "गीदड", "ನರಿ"],
    "den": ["den", "burrow", "hole", "mand", "मांद", "बिल", "ಬಿಲ", "ಗುಹೆ"],
    "high": ["high", "higher", "uphill", "upland", "ऊँच", "ऊंच", "ऊँचाई", "टीले", "ಎತ್ತರ", "ದಿಬ್ಬ"],
    "chameleon": ["chameleon", "girgit", "गिरगिट", "ಓತಿಕ್ಯಾತ", "ಊಸರವಳ್ಳಿ"],
    "spider": ["spider", "makdi", "मकड़ी", "मकडी", "ಜೇಡ"],
    "cricket": ["cricket", "jhingur", "झींगुर", "ಜೀರುಂಡೆ"],
    "ant": ["ant", "ants", "cheenti", "chinti", "चींटी", "चींटियाँ", "चींटियां", "मुंगी", "ಇರುವೆ"],
    "eggs": ["egg", "eggs", "ande", "अंडे", "अंडा", "अंडी", "ಮೊಟ್ಟೆ"],
    "neem": ["neem", "nim", "नीम", "निंबोली", "निबोली", "ಬೇವು", "ಬೇವಿನ"],
    "fruit": ["fruit", "fruits", "phal", "फल", "निंबोली", "ಹಣ್ಣು", "ಕಾಯಿ"],
    "drying": ["dry", "drying", "dried", "sukh", "सूख", "ಒಣಗು", "ಒಣ"],
    "howling": ["howl", "howls", "howling", "हुआँ", "हुआं", "रो रहे", "ರೋದನ", "ಊಳಿಡು", "ಊಳಿಡುತ್ತ"],
    "daytime": ["day", "daytime", "daylight", "afternoon", "दिन", "दोपहर", "ಹಗಲು", "ಮಧ್ಯಾಹ್ನ"],
    "active": ["active", "busy", "many", "सक्रिय", "बहुत", "ಚುರುಕು"],
    "loud": ["loud", "loudly", "noisy", "ज़ोर", "जोर", "तेज", "ಜೋರು"],
    "cold": ["cold", "chilly", "thand", "ठंड", "ठण्ड", "सर्दी", "ಚಳಿ"],
    # animals and words from the published-paper table
    "butea": ["butea", "palash", "palas", "dhak", "tesu", "पलाश", "ढाक", "टेसू", "ಮುತ್ತುಗ"],
    "goat": ["goat", "goats", "bakri", "bakra", "बकरी", "बकरा", "बकरियाँ", "ಮೇಕೆ", "ಆಡು"],
    "sheep": ["sheep", "bhed", "भेड़", "भेड", "भेड़ें", "ಕುರಿ"],
    "owl": ["owl", "owls", "ullu", "उल्लू", "ಗೂಬೆ"],
    "weaver": ["weaver", "baya", "बया", "ಗೀಜಗ"],
    "termite": ["termite", "termites", "deemak", "dimak", "दीमक", "ಗೆದ್ದಲು"],
    "dragonfly": ["dragonfly", "dragonflies", "thumbi", "ड्रैगनफ्लाई"],
    "caterpillar": ["caterpillar", "caterpillars", "illi", "इल्ली", "सूंडी", "ಕಂಬಳಿಹುಳು"],
    "fish": ["fish", "fishes", "machli", "machhli", "मछली", "मछलियाँ", "ಮೀನು"],
    "crow": ["crow", "crows", "kauwa", "kaua", "कौआ", "कौवा", "ಕಾಗೆ"],
    "ear": ["ear", "ears", "kaan", "कान", "ಕಿವಿ"],
    "flap": ["flap", "flaps", "flapping", "shaking", "हिला", "फड़फड़", "ಅಲ್ಲಾಡ"],
    "huddle": ["huddle", "huddling", "huddled", "together", "सटकर", "ಒಟ್ಟಿಗೆ"],
    "climb": ["climb", "climbs", "climbed", "climbing", "चढ़", "चढ", "ಹತ್ತು", "ಹತ್ತಿ"],
    "tree": ["tree", "trees", "ped", "पेड़", "पेड", "ಮರ"],
    "hoot": ["hoot", "hoots", "hooting", "घू", "ಗೂಕ್"],
    "cry": ["cry", "cries", "crying", "रो", "ಅಳು"],
    "low": ["low", "lower", "bottom", "neeche", "नीचे", "ಕೆಳಗೆ"],
    "well": ["well", "kuan", "kuwan", "कुआँ", "कुआं", "ಬಾವಿ"],
    "shore": ["shore", "bank", "banks", "kinara", "किनारा", "किनारे", "ದಡ"],
    "swarm": ["swarm", "swarms", "group", "jhund", "झुंड", "ಗುಂಪು"],
    # moving in a line or a mass (ants, termites): one behaviour in several sources
    "procession": ["march", "marches", "marching", "stream", "masses", "mass", "row", "rows", "line", "lines", "queue",
                   "कतार", "ಸಾಲು"],
    # wind directions (compound directions are joined first, see canon_directions)
    "wind": ["wind", "breeze", "hawa", "हवा", "बयार", "वारा", "ಗಾಳಿ"],
    "northwest": ["northwest", "वायव्य", "उत्तर-पश्चिम", "उत्तर पश्चिम", "ವಾಯವ್ಯ"],
    "northeast": ["northeast", "ईशान", "उत्तर-पूर्व", "उत्तर पूर्व", "ಈಶಾನ್ಯ"],
    "southwest": ["southwest", "नैऋत्य", "दक्षिण-पश्चिम", "दक्षिण पश्चिम", "ನೈಋತ್ಯ"],
    "southeast": ["southeast", "आग्नेय", "दक्षिण-पूर्व", "दक्षिण पूर्व", "ಆಗ್ನೇಯ"],
    "east": ["east", "easterly", "purva", "purvai", "पूर्व", "पूरब", "पुरवाई", "पुरवैया", "ಪೂರ್ವ", "ಮೂಡಣ"],
    "west": ["west", "westerly", "pachhua", "पश्चिम", "पछुआ", "पछुवा", "ಪಶ್ಚಿಮ", "ಪಡುವಣ"],
    "north": ["north", "उत्तर", "ಉತ್ತರ"],
    "south": ["south", "दक्षिण", "ದಕ್ಷಿಣ"],
    # Hindu months (no calendar data in the app: never convert to dates)
    "chaitra": ["chaitra", "chait", "चैत्र", "चैत", "ಚೈತ್ರ"],
    "vaishakh": ["vaishakh", "baisakh", "vaisakh", "वैशाख", "बैसाख", "ವೈಶಾಖ"],
    "jyeshtha": ["jyeshtha", "jeth", "jyeshth", "ज्येष्ठ", "जेठ", "ಜ್ಯೇಷ್ಠ"],
    "shravan": ["shravan", "sawan", "savan", "shravana", "श्रावण", "सावन", "ಶ್ರಾವಣ"],
    "bhadrapad": ["bhadrapad", "bhadon", "bhadrapada", "bhadva", "भाद्रपद", "भादों", "भादो", "ಭಾದ್ರಪದ"],
    "kartik": ["kartik", "kartika", "कार्तिक", "ಕಾರ್ತಿಕ"],
    "margashirsha": ["margashirsha", "agahan", "aghan", "मार्गशीर्ष", "अगहन", "ಮಾರ್ಗಶಿರ"],
    "paush": ["paush", "pausha", "poos", "पौष", "पूस", "ಪುಷ್ಯ"],
    "magh": ["magh", "maagh", "माघ", "ಮಾಘ"],
    "phalgun": ["phalgun", "phagun", "falgun", "फाल्गुन", "फागुन", "ಫಾಲ್ಗುಣ"],
}

# Marathi words, and Kannada / Marathi typed in Roman letters (voice typing or
# a phone keyboard), for the same English keys. Matching only: these never
# become sign names and never change a proverb.
GLOSSARY_MORE: dict[str, list[str]] = {
    "sky": ["आभाळ", "aabhal", "abhal", "aakasha", "akasha", "aakasa", "baanu"],
    "red": ["तांबडा", "तांबडे", "तांबडं", "लालसर", "tambda", "tambde", "kempu", "kempagide", "lalsar"],
    "clouds": ["ढग", "ढगाळ", "dhag", "dhagal", "moda", "modagalu", "mugilu"],
    "moon": ["chandra", "chandira"],
    "sun": ["surya", "soorya"],
    "rainbow": ["इंद्रधनुष्य", "indradhanushya", "kamanabillu"],
    "lightning": ["वीज", "विजा", "vij", "vija", "minchu"],
    "thunder": ["गडगडाट", "gadgadat", "gudugu"],
    "wind": ["vara", "vaara", "gaali", "gali"],
    "sparrow": ["chimni", "chimani", "gubbi", "gubbachchi"],
    "ant": ["मुंग्या", "mungi", "mungya", "iruve"],
    "frog": ["बेडूक", "बेडकं", "बेडूक", "beduk", "bedak", "kappe"],
    "snake": ["साप", "saap", "haavu", "havu"],
    "crow": ["कावळा", "कावळे", "kavla", "kawla", "kaage", "kage"],
    "owl": ["घुबड", "ghubad", "goobe"],
    "spider": ["कोळी", "jeda"],
    "termite": ["वाळवी", "valvi", "geddalu"],
    "insects": ["किडे", "कीटक", "kide", "keetak", "kita", "hulu"],
    "eggs": ["motte"],
    "tree": ["झाड", "झाडं", "झाडे", "jhad", "zad"],
    "nest": ["घरटे", "घरटं", "gharte", "gudu", "goodu"],
    "fox": ["कोल्हा", "कोल्हे", "kolha"],
    "jackal": ["nari"],
    "water": ["पाणी", "neeru"],
    "morning": ["सकाळ", "सकाळी", "sakal", "sakali", "beligge"],
    "sunset": ["संध्याकाळ", "sandhyakal", "sanje"],
    "overnight": ["रात्र", "रात्री", "ratra", "ratri", "raatri"],
    "heat": ["उकाडा", "उष्णता", "ukada", "bisilu", "sekhe"],
    "cold": ["थंडी", "thandi", "chali"],
    "dragonfly": ["चतुर", "chatur"],
    "fish": ["मासा", "मासे", "masa", "mase", "meenu"],
    "camel": ["ont"],
    "halo": ["khale", "kode"],
    "goat": ["शेळी", "शेळ्या", "sheli", "meke", "aadu"],
    "sheep": ["मेंढी", "मेंढ्या", "mendhi", "kuri"],
    "peacock": ["navilu", "mor"],
}
for _key, _words in GLOSSARY_MORE.items():
    for _w in _words:
        if _w and _w not in GLOSSARY[_key]:
            GLOSSARY[_key].append(_w)

MONTH_KEYS = ("chaitra", "vaishakh", "jyeshtha", "ashadha", "shravan", "bhadrapad", "ashwin",
              "kartik", "margashirsha", "paush", "magh", "phalgun")
NAKSHATRA_KEYS = ("adra", "punarvasu", "rohini", "bharani", "anuradha", "mrigashira", "uttara")
FESTIVAL_KEYS = ("akha",)
NON_LIVING_CATEGORIES = {
    "moon", "star", "nakshatra", "calendar", "sky_colour", "sky", "clouds", "clouds_lightning",
    "rainfall_month", "month", "wind", "weather", "temperature", "lunar_nakshatra",
    "lunar_calendar", "rainbow", "solar_lunar_halo", "thunder",
}

CATEGORY_FAMILY = {"clouds_lightning": "clouds", "rainfall_month": "month", "sky": "sky_colour", "lunar_nakshatra": "nakshatra"}

# related_ids in the files that use another name for a built-in sign
RELATED_ALIASES = {"ants_eggs_uphill": "ants_move_eggs", "peacock_calling": "peacock_call"}

_COMPOUND = [
    (re.compile(r"north[\s-]*west", re.I), "northwest"),
    (re.compile(r"north[\s-]*east", re.I), "northeast"),
    (re.compile(r"south[\s-]*west", re.I), "southwest"),
    (re.compile(r"south[\s-]*east", re.I), "southeast"),
    (re.compile(r"उत्तर[\s-]*पश्चिम"), "northwest"),
    (re.compile(r"उत्तर[\s-]*पूर्व"), "northeast"),
    (re.compile(r"दक्षिण[\s-]*पश्चिम"), "southwest"),
    (re.compile(r"दक्षिण[\s-]*पूर्व"), "southeast"),
]


def canon_directions(text: str) -> str:
    """'north-west' -> 'northwest' so it does not also count as plain 'west'."""
    for rx, word in _COMPOUND:
        text = rx.sub(word, text or "")
    return text

SKY_COLOURS = ("green", "yellow", "red")
TIME_OF_DAY = ["morning", "evening", "sunrise", "sunset", "dawn", "dusk", "सुबह", "शाम", "सवेरे", "ಬೆಳಿಗ್ಗೆ", "ಸಂಜೆ", "ಮುಂಜಾನೆ"]

_STOP = {
    "a", "an", "the", "on", "of", "in", "and", "with", "each", "even", "during", "period",
    "present", "is", "are", "be", "full", "month", "rain", "rainy", "behaviour", "behavior",
    "indicates", "indicate", "considered", "valuable", "brings", "marks", "end", "season",
    "abundant", "scanty", "normal", "absence", "production", "falls", "stays", "impending",
    "rainfall", "skies", "harvest", "crop", "yield", "good", "heavy", "dry", "weather",
    "animal", "calendar", "colour", "color", "for", "to", "that", "this",
}
_GLOSS_INDEX = {k: k for k in GLOSSARY}
_GLOSS_INDEX.update({"cloud": "clouds", "cloudy": "clouds", "nakshatras": "nakshatra", "camels": "camel", "stars": "star", "skies": "sky", "appear": "appears", "rises": "appears"})
for _key, _words in GLOSSARY.items():
    for _w in _words:
        if _w.isascii() and " " not in _w and "-" not in _w and len(_w) > 2:
            _GLOSS_INDEX.setdefault(_w, _key)


def _tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z]+", canon_directions(text or "").lower())
    keep = {"ant", "den", "fox", "day", "sky", "red"}
    return [t for t in words if (len(t) >= 3 or t in keep) and t not in _STOP]


def _singular(word: str) -> str:
    for suffix in ("es", "s"):
        if word.endswith(suffix) and len(word) > 4 and word[: -len(suffix)] in _GLOSS_INDEX:
            return word[: -len(suffix)]
    return word[:-1] if word.endswith("s") and word[:-1] in _GLOSS_INDEX else word


def family_of(entry: dict) -> str:
    """Main creature/thing of a legend, used for per-organism matching."""
    for t in _tokens(entry.get("observed", "")):
        key = _GLOSS_INDEX.get(t) or _GLOSS_INDEX.get(_singular(t))
        if key:
            return key
    toks = _tokens(entry.get("observed", ""))
    return _singular(toks[0]) if toks else entry["id"]


def period_keys(entry: dict) -> list[str]:
    """Hindu months / nakshatras the legend names."""
    text = " ".join(str(entry.get(k) or "") for k in ("observed", "behaviour", "meaning_en"))
    allowed = FESTIVAL_KEYS if entry.get("category") == "calendar" else MONTH_KEYS + NAKSHATRA_KEYS
    found = []
    for t in _tokens(text):
        key = _GLOSS_INDEX.get(t) or _GLOSS_INDEX.get(_singular(t))
        if key in allowed and key not in found:
            found.append(key)
    return found


PERIOD_LABELS = {"akha": "Akha Teej"}


def _expand(tokens: list[str]) -> list[str]:
    out: list[str] = []
    for t in tokens:
        key = _GLOSS_INDEX.get(t)
        for w in ([t] + GLOSSARY[key]) if key else [t]:
            if w not in out:
                out.append(w)
    return out


def _reading_type(prediction: str, meaning: str) -> str:
    p = f"{prediction} {meaning}".lower()
    if "heavy rain" in p:
        return "heavy_rain"
    if any(w in p for w in ("dry", "drought", "famine", "absence of rain", "scanty")) and "abundant" not in p:
        return "dry"
    if "end of monsoon" in p or "end of the rainy" in p:
        return "season"
    if any(w in p for w in ("rain", "monsoon")):
        return "rain"
    return "yield"


def load_files(data_dir: Path = DATA_DIR) -> tuple[dict[str, dict], list[str]]:
    """Read every farmer_legends_*.json; return ({id: entry}, warnings)."""
    entries: dict[str, dict] = {}
    warnings: list[str] = []
    excluded: list[str] = []
    EXCLUDED_ENTRIES.clear()
    for path in sorted(data_dir.glob(FILE_GLOB)):
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"{path.name}: could not read ({exc})")
            continue
        if not isinstance(rows, list):
            warnings.append(f"{path.name}: expected a JSON list")
            continue
        for i, row in enumerate(rows):
            if not isinstance(row, dict):
                warnings.append(f"{path.name}[{i}]: not an object, skipped")
                continue
            missing = [k for k in REQUIRED if not str(row.get(k) or "").strip()]
            if not str(row.get("meaning_en") or "").strip() and not str(row.get("prediction") or "").strip():
                missing.append("meaning_en or prediction")
            if missing:
                warnings.append(f"{path.name}[{i}] {row.get('id', '?')}: missing {', '.join(missing)}, skipped")
                continue
            if row["time_scale"] not in TIME_SCALES:
                warnings.append(f"{path.name} {row['id']}: time_scale must be short_term or seasonal, skipped")
                continue
            if str(row.get("conflict_note") or "").strip().lower().startswith(EXCLUDE_PREFIX):
                excluded.append(row["id"])
                EXCLUDED_ENTRIES[row["id"]] = {**row, "file": path.name,
                                                "meaning_en": str(row.get("meaning_en") or row.get("prediction") or "")}
                warnings.append(f"{path.name} {row['id']}: EXCLUDED from answers (conflict_note starts with 'DO NOT USE')")
                entries.pop(row["id"], None)
                continue
            if row["id"] in entries:
                warnings.append(f"{path.name} {row['id']}: replaces the entry from {entries[row['id']]['file']}")
            meaning = str(row.get("meaning_en") or "").strip()
            entries[row["id"]] = {
                **{k: "" for k in LANGUAGE_FIELDS},
                **row,
                # no meaning_en: restate the file's own prediction, nothing added
                "meaning_en": meaning or f"Indicates: {str(row['prediction']).strip()}.",
                "meaning_from_prediction": not meaning,
                # a row without a proverb_text field is an observation from a study, not a proverb
                "has_proverb_field": "proverb_text" in row,
                "file": path.name,
                "source": SOURCE,
                "hit_rate": None,
                "status": STATUS,
            }
    LAST_EXCLUDED[:] = excluded
    return entries, warnings


def load_patches(data_dir: Path = DATA_DIR) -> tuple[list[dict], list[str]]:
    """legend_patches_source_explanations.json: {"patches": [{"id", "cited_work"?, "source_explanation"?}]}"""
    path = data_dir / PATCH_FILE
    if not path.exists():
        return [], []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        return [], [f"{PATCH_FILE}: could not read ({exc})"]
    rows = data.get("patches") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return [], [f"{PATCH_FILE}: expected {{\"patches\": [...]}}"]
    return [r for r in rows if isinstance(r, dict) and r.get("id")], []


# observed words that are too generic to identify the creature on their own
GENERIC_OBSERVED = {"bird", "small", "black", "colony", "colonies", "fruit", "large", "tree"}


def to_sign(entry: dict) -> dict[str, Any]:
    """Shape a legend like the chatbot's other catalogue signs."""
    category_words = [
        w for w in entry.get("category", "").split("_")
        if w not in ("animal", "bird", "insect", "reptile", "plant", "tree", "rainfall", "month", "calendar", "colour")
    ]
    # "sky" alone (e.g. "(mackerel sky)") must not pull cloud sayings into "sky is red"
    sky_ok = entry.get("category", "") in ("sky_colour", "sky")
    observed = [s for s in (_singular(t) for t in _tokens(entry["observed"])) if s != "sky" or sky_ok]
    specific = [s for s in observed if s not in GENERIC_OBSERVED]
    organism = _expand((specific or observed) + category_words)
    proverb = entry.get("proverb_text") if isinstance(entry.get("proverb_text"), str) and entry["proverb_text"].strip() else None
    proverb_words = [w for w in re.findall(r"[a-z]+", proverb.lower()) if len(w) >= 5] if proverb else []
    note = str(entry.get("conflict_note") or "").strip()
    behaviour = _expand([_singular(t) for t in _tokens(entry.get("behaviour", "")) + _tokens(entry["meaning_en"])])
    category = entry.get("category", "")
    return {
        # sky colours, moon, wind, nakshatra... group by category; creatures by name
        "family": CATEGORY_FAMILY.get(category, category) if category in NON_LIVING_CATEGORIES else family_of(entry),
        "living": category not in NON_LIVING_CATEGORIES,
        "related_ids": [str(r) for r in (entry.get("related_ids") or []) if str(r).strip()],
        "conflict_note": note,
        "conflict_kind": conflict_kind(note, proverb, entry.get("has_proverb_field", True)),
        # optional fields from published-paper tables (null allowed)
        "cited_work": entry.get("cited_work") or None,
        "source_explanation": entry.get("source_explanation") or None,
        "lead_time": entry.get("lead_time") or None,
        "period_keys": period_keys(entry),
        # optional schema fields: science_support (strong|partial|none|unknown, default unknown)
        # and science_note; legend_science_notes.json overrides them by id
        "science_from_legend": {
            k: entry[k] for k in ("science_support", "science_note")
            if entry.get(k) and (k != "science_support" or entry[k] in ("strong", "partial", "none", "unknown"))
        },
        "code": entry["id"],
        "name": (lambda o: o[:1].upper() + o[1:])(entry.get("observed", entry["id"]).strip()) + (
            f": {entry['behaviour']}" if entry.get("behaviour") else ""
        ),
        "local_names": {"hi": entry.get("name_hi", ""), "kn": entry.get("name_kn", "")},
        "organism_terms": organism + [w for w in proverb_words if w not in organism],
        "behaviour_terms": [w for w in behaviour if w not in organism],
        # what the creature does (behaviour field only, no meaning words): used to
        # tell "the same sign in several sources" from different signs of one creature
        "behaviour_core": [w for w in _expand([_singular(t) for t in _tokens(entry.get("behaviour", ""))]) if w not in organism],
        "readings": [{"type": _reading_type(entry.get("prediction", ""), entry["meaning_en"]), "text": entry["meaning_en"]}],
        "follow_up": "",
        "region": "",
        "legend": {
            "category": entry.get("category", ""),
            "proverb_text": proverb,
            "meaning_en": entry["meaning_en"],
            "meaning_hi": entry.get("meaning_hi", ""),
            "meaning_kn": entry.get("meaning_kn", ""),
            "prediction": entry.get("prediction", ""),
            "time_scale": entry["time_scale"],
            "lead_time": entry.get("lead_time") or None,
            "record_type": "proverb" if entry.get("has_proverb_field", True) else "observation",
            "meaning_from_prediction": bool(entry.get("meaning_from_prediction")),
            "cited_work": entry.get("cited_work") or None,
            "source": SOURCE if entry.get("has_proverb_field", True) else (
                f"published study ({entry['cited_work']})" if entry.get("cited_work") else "published study table"
            ),
            "hit_rate": None,
            "status": STATUS,
            "file": entry["file"],
        },
    }


def conflict_kind(note: str, proverb: str | None, has_proverb_field: bool = True) -> str:
    """contradiction: two sayings disagree; ask_which: similar signs read
    differently, so ask the farmer which one; unconfirmed: a detail is unclear;
    missing_text: the original wording is not recorded."""
    if not note:
        return ""
    low = note.lower()
    if "contradict" in low:
        return "contradiction"
    if re.search(r"\bask (which|whether)\b|\bcompare\b", low):
        return "ask_which"
    if "proverb text missing" in low or (proverb is None and has_proverb_field):
        return "missing_text"
    return "unconfirmed"


def needs_translation(entries: dict[str, dict]) -> list[dict[str, Any]]:
    return [
        {"id": e["id"], "file": e["file"], "missing": [f for f in LANGUAGE_FIELDS if not str(e.get(f) or "").strip()]}
        for e in entries.values()
        if any(not str(e.get(f) or "").strip() for f in LANGUAGE_FIELDS)
    ]


def add_language_fields(data_dir: Path = DATA_DIR) -> list[str]:
    """Add empty name_hi/name_kn/meaning_hi/meaning_kn keys where missing.

    Only adds missing keys; every existing value (proverb_text included) is
    written back unchanged.
    """
    changed = []
    for path in sorted(data_dir.glob(FILE_GLOB)):
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if not isinstance(rows, list):
            continue
        touched = False
        for row in rows:
            if isinstance(row, dict):
                for f in LANGUAGE_FIELDS:
                    if f not in row:
                        row[f] = ""
                        touched = True
        if touched:
            path.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            changed.append(path.name)
    return changed


def mentions_any(text: str, words: list[str]) -> bool:
    from .interpretation import _pattern_hit

    lowered = (text or "").lower()
    return any(_pattern_hit(w, lowered) for w in words)


def sky_follow_up(text: str) -> str:
    """Ask for the colour and the time of day when the farmer left them out."""
    has_colour = mentions_any(text, [w for c in SKY_COLOURS for w in GLOSSARY[c]])
    has_time = mentions_any(text, TIME_OF_DAY)
    if not has_colour:
        return "What colour was the sky: green, yellow or red? And was it in the morning or the evening?"
    if not has_time:
        return "Did you see this sky colour in the morning or in the evening?"
    return ""
