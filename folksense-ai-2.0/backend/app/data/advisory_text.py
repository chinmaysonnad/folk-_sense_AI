"""Curated offline advisory text (English, Kannada, Hindi, Marathi).

Used only when no LLM key is configured, so a farmer still receives a
language-matched action plan instead of an empty screen. When a Gemini key is
present the LLM writes advice tailored to the farmer's own words.
"""

from __future__ import annotations

OFFLINE: dict[str, dict[str, dict]] = {
    "en": {
        "weather": {
            "problem": (
                "You observed: “{observation}”. Locally this sign is read as “{indicator}”. {rain}"
            ),
            "rain_wet": (
                "The forecast for your field shows about {rain} mm of rain in the next three "
                "days, so prepare for wet weather."
            ),
            "rain_dry": (
                "The forecast shows about {rain} mm in the next three days; rain is not certain "
                "even though the sign appeared."
            ),
            "rain_unknown": "No forecast is available for your field right now, so plan for both cases.",
            "steps": [
                "Finish spraying, fertilizer top-dressing and drying of grain before the rain arrives.",
                "Clear field drains and bund channels so water does not stand in the field.",
                "Move harvested bundles, fodder and seed bags under cover or onto a raised platform.",
                "Delay irrigation for two or three days and check the forecast before watering again.",
                "If the crop is flowering or near harvest, arrange labour and drying space now.",
                "Photograph any damage so it can be shown to the extension officer.",
            ],
            "prevention": [
                "Keep drains and bund channels cleared before the rains and after every heavy shower.",
                "Store seed, fodder and fertilizer on pallets, never on the bare floor.",
                "Keep tarpaulin and a harvest labour plan ready as the crop matures.",
            ],
            "watch": (
                "Compare the sign with the official forecast each morning. If the rain does not "
                "come inside the prediction window, the app will score the sign as a false alarm."
            ),
            "consult": (
                "Contact your agriculture officer or Krishi Vigyan Kendra if the rain is very "
                "heavy, or if the crop wilts, yellows or shows pest damage."
            ),
        },
        "pest": {
            "problem": (
                "You observed: “{observation}”. This is recorded as “{indicator}” on your {crop}. {rain}"
            ),
            "rain_wet": "Rain is likely in the next three days ({rain} mm), so spray only when the leaves are dry.",
            "rain_dry": "Little rain is expected in the next three days ({rain} mm), so pest pressure may build.",
            "rain_unknown": "No forecast is available for your field right now.",
            "steps": [
                "Scout ten plants in a zig-zag across the field and count insects on leaves, shoots and undersides.",
                "Remove and destroy heavily infested shoots and the weeds that shelter the insects.",
                "Wash the underside of the leaves with a strong water jet early in the morning for light infestations.",
                "For mild pressure use a recommended neem-based or soap spray and follow the label exactly.",
                "For chemical control ask the agriculture officer which active ingredient suits this crop stage, then follow the label dose.",
                "Count again after five to seven days and photograph the field before and after.",
            ],
            "prevention": [
                "Avoid excess nitrogen, which produces the soft growth sucking pests prefer.",
                "Keep field borders and bunds weed-free so pests have fewer shelters.",
                "Rotate crops and choose a resistant variety where the catalogue offers one.",
            ],
            "watch": (
                "Watch new shoots and the underside of young leaves. The app scores this as a pest "
                "claim only against verified pest records, so it stays out of the hit rate until then."
            ),
            "consult": (
                "Take photographs and a few affected leaves to the agriculture officer or KVK if the "
                "count keeps rising after one week."
            ),
        },
    },
    "kn": {
        "weather": {
            "problem": "ನೀವು ಹೇಳಿದ್ದು: “{observation}”. ಈ ಚಿಹ್ನೆಯನ್ನು ಸ್ಥಳೀಯವಾಗಿ “{indicator}” ಎಂದು ಗುರುತಿಸಲಾಗಿದೆ. {rain}",
            "rain_wet": "ನಿಮ್ಮ ಜಮೀನಿನ ಮುಂದಿನ ಮೂರು ದಿನಗಳ ಮುನ್ಸೂಚನೆಯಲ್ಲಿ ಸುಮಾರು {rain} ಮಿ.ಮೀ. ಮಳೆ ಇದೆ; ಮಳೆಗೆ ಸಿದ್ಧರಾಗಿ.",
            "rain_dry": "ಮುಂದಿನ ಮೂರು ದಿನಗಳಲ್ಲಿ ಸುಮಾರು {rain} ಮಿ.ಮೀ. ಮಳೆ ಮಾತ್ರ ಸಿಗಬಹುದು; ಚಿಹ್ನೆ ಕಂಡರೂ ಮಳೆ ಖಚಿತವಲ್ಲ.",
            "rain_unknown": "ಈಗ ನಿಮ್ಮ ಜಮೀನಿಗೆ ಮುನ್ಸೂಚನೆ ಲಭ್ಯವಿಲ್ಲ; ಎರಡೂ ಸಂದರ್ಭಗಳಿಗೆ ಸಿದ್ಧರಾಗಿ.",
            "steps": [
                "ಮಳೆ ಬರುವ ಮೊದಲು ಸಿಂಪಡಣೆ, ಗೊಬ್ಬರ ಹಾಕುವುದು ಮತ್ತು ಧಾನ್ಯ ಒಣಗಿಸುವುದನ್ನು ಮುಗಿಸಿ.",
                "ಜಮೀನಿನ ಕಾಲುವೆ ಮತ್ತು ಬದುಗಳನ್ನು ಸ್ವಚ್ಛಗೊಳಿಸಿ, ನೀರು ನಿಲ್ಲದಂತೆ ನೋಡಿಕೊಳ್ಳಿ.",
                "ಕಟಾವು ಮಾಡಿದ ಹೊಂಡ, ಮೇವು ಮತ್ತು ಬೀಜದ ಚೀಲಗಳನ್ನು ಮುಚ್ಚಿ ಅಥವಾ ಎತ್ತರದ ಜಾಗದಲ್ಲಿ ಇಡಿ.",
                "ಎರಡು-ಮೂರು ದಿನ ನೀರಾವರಿ ಮುಂದೂಡಿ, ಮತ್ತೆ ಮುನ್ಸೂಚನೆ ನೋಡಿ ನೀರು ಹಾಕಿ.",
                "ಬೆಳೆ ಹೂವಿನ ಹಂತದಲ್ಲಿದ್ದರೆ ಅಥವಾ ಕಟಾವಿಗೆ ಸಮೀಪವಿದ್ದರೆ ಈಗಲೇ ಕೂಲಿ ಮತ್ತು ಒಣಗಿಸುವ ಜಾಗ ಏರ್ಪಡಿಸಿ.",
                "ಹಾನಿ ಆದರೆ ಫೋಟೋ ತೆಗೆದಿಡಿ, ಕೃಷಿ ಅಧಿಕಾರಿಗೆ ತೋರಿಸಲು.",
            ],
            "prevention": [
                "ಮಳೆಗಾಲದ ಮೊದಲು ಮತ್ತು ಪ್ರತಿ ಭಾರೀ ಮಳೆಯ ನಂತರ ಕಾಲುವೆಗಳನ್ನು ಸ್ವಚ್ಛವಾಗಿಡಿ.",
                "ಬೀಜ, ಮೇವು, ಗೊಬ್ಬರವನ್ನು ನೇರ ನೆಲದ ಮೇಲೆ ಅಲ್ಲ, ಚಪ್ಪಡಿ ಮೇಲೆ ಇಡಿ.",
                "ಬೆಳೆ ಬೆಳೆಯುತ್ತಿದ್ದಂತೆ ಟಾರ್ಪಾಲ್ ಮತ್ತು ಕಟಾವಿನ ಕೂಲಿ ಯೋಜನೆ ಸಿದ್ಧವಾಗಿಡಿ.",
            ],
            "watch": "ಪ್ರತಿದಿನ ಅಧಿಕೃತ ಮುನ್ಸೂಚನೆಯೊಂದಿಗೆ ಚಿಹ್ನೆಯನ್ನು ಹೋಲಿಸಿ; ನಿರೀಕ್ಷಿತ ಸಮಯದಲ್ಲಿ ಮಳೆ ಬಾರದಿದ್ದರೆ ಆ್ಯಪ್ ಅದನ್ನು ತಪ್ಪು ಎಂದು ದಾಖಲಿಸುತ್ತದೆ.",
            "consult": "ಮಳೆ ತೀವ್ರವಾಗಿದ್ದರೆ ಅಥವಾ ಬೆಳೆ ಬಾಡಿ, ಹಳದಿಯಾಗಿ, ಕೀಟ ಹಾನಿ ಕಂಡರೆ ಕೃಷಿ ಅಧಿಕಾರಿ ಅಥವಾ ಕೆ.ವಿ.ಕೆ. ಸಂಪರ್ಕಿಸಿ.",
        },
        "pest": {
            "problem": "ನೀವು ಹೇಳಿದ್ದು: “{observation}”. ಇದನ್ನು ನಿಮ್ಮ {crop} ಬೆಳೆಯಲ್ಲಿ “{indicator}” ಎಂದು ದಾಖಲಿಸಲಾಗಿದೆ. {rain}",
            "rain_wet": "ಮುಂದಿನ ಮೂರು ದಿನಗಳಲ್ಲಿ ಮಳೆ ಸಾಧ್ಯತೆ ಇದೆ ({rain} ಮಿ.ಮೀ.); ಎಲೆ ಒಣಗಿದಾಗ ಮಾತ್ರ ಸಿಂಪಡಿಸಿ.",
            "rain_dry": "ಮುಂದಿನ ಮೂರು ದಿನಗಳಲ್ಲಿ ಮಳೆ ಕಡಿಮೆ ({rain} ಮಿ.ಮೀ.); ಕೀಟದ ಪ್ರಮಾಣ ಹೆಚ್ಚಬಹುದು.",
            "rain_unknown": "ಈಗ ನಿಮ್ಮ ಜಮೀನಿಗೆ ಮುನ್ಸೂಚನೆ ಲಭ್ಯವಿಲ್ಲ.",
            "steps": [
                "ಜಮೀನಿನಲ್ಲಿ ಹತ್ತು ಸಸ್ಯಗಳನ್ನು ಪರಿಶೀಲಿಸಿ, ಎಲೆ, ಚಿಗುರು ಮತ್ತು ಎಲೆಯ ಕೆಳಭಾಗದಲ್ಲಿ ಕೀಟಗಳನ್ನು ಎಣಿಸಿ.",
                "ಹೆಚ್ಚು ಕೀಟ ಬಿದ್ದ ಚಿಗುರು ಮತ್ತು ಕೀಟಗಳಿಗೆ ಆಶ್ರಯ ನೀಡುವ ಕಳೆಗಳನ್ನು ತೆಗೆದು ನಾಶ ಮಾಡಿ.",
                "ಸ್ವಲ್ಪ ಪ್ರಮಾಣದಲ್ಲಿ ಬೆಳಿಗ್ಗೆ ಬಲವಾದ ನೀರಿನ ಸಿಂಪಡಣೆಯಿಂದ ಎಲೆಯ ಕೆಳಭಾಗ ತೊಳೆಯಿರಿ.",
                "ಕಡಿಮೆ ಪ್ರಮಾಣಕ್ಕೆ ಶಿಫಾರಸು ಮಾಡಿದ ಬೇವು ಅಥವಾ ಸಾಬೂನು ಸಿಂಪಡಣೆ ಬಳಸಿ, ಲೇಬಲ್ ಪಾಲಿಸಿ.",
                "ರಾಸಾಯನಿಕ ಬೇಕಾದರೆ ಈ ಹಂತಕ್ಕೆ ಯಾವ ಔಷಧ ಸರಿ ಎಂದು ಕೃಷಿ ಅಧಿಕಾರಿಯನ್ನು ಕೇಳಿ, ಲೇಬಲ್ ಪ್ರಮಾಣ ಪಾಲಿಸಿ.",
                "ಐದರಿಂದ ಏಳು ದಿನಗಳ ನಂತರ ಮತ್ತೆ ಎಣಿಸಿ, ಮೊದಲು ಮತ್ತು ನಂತರದ ಫೋಟೋ ತೆಗೆಯಿರಿ.",
            ],
            "prevention": [
                "ಹೆಚ್ಚು ಸಾರಜನಕ ಗೊಬ್ಬರ ಬೇಡ; ಅದು ಕೀಟಗಳಿಗೆ ಇಷ್ಟವಾದ ಮೆದು ಬೆಳವಣಿಗೆ ಕೊಡುತ್ತದೆ.",
                "ಜಮೀನಿನ ಅಂಚು ಮತ್ತು ಬದುಗಳನ್ನು ಕಳೆಮುಕ್ತವಾಗಿಡಿ.",
                "ಬೆಳೆ ಬದಲಾವಣೆ ಮಾಡಿ, ಕ್ಯಾಟಲಾಗ್‌ನಲ್ಲಿ ಇದ್ದರೆ ರೋಗ ನಿರೋಧಕ ತಳಿ ಆರಿಸಿ.",
            ],
            "watch": "ಹೊಸ ಚಿಗುರು ಮತ್ತು ಎಳೆಯ ಎಲೆಯ ಕೆಳಭಾಗ ನೋಡಿ; ದೃಢೀಕೃತ ಕೀಟ ದಾಖಲೆ ಇದ್ದರೆ ಮಾತ್ರ ಆ್ಯಪ್ ಇದನ್ನು ಗಣನೆಗೆ ತೆಗೆದುಕೊಳ್ಳುತ್ತದೆ.",
            "consult": "ಒಂದು ವಾರದ ನಂತರವೂ ಕೀಟ ಹೆಚ್ಚುತ್ತಿದ್ದರೆ ಫೋಟೋ ಮತ್ತು ಕೆಲವು ಎಲೆಗಳನ್ನು ಕೃಷಿ ಅಧಿಕಾರಿ ಅಥವಾ ಕೆ.ವಿ.ಕೆ.ಗೆ ತೋರಿಸಿ.",
        },
    },
    "hi": {
        "weather": {
            "problem": "आपने कहा: “{observation}”. इस संकेत को यहाँ “{indicator}” माना जाता है। {rain}",
            "rain_wet": "आपके खेत के अगले तीन दिन के पूर्वानुमान में लगभग {rain} मि.मी. बारिश है, इसलिए बारिश की तैयारी करें।",
            "rain_dry": "अगले तीन दिनों में लगभग {rain} मि.मी. बारिश का अनुमान है; संकेत दिखने पर भी बारिश पक्की नहीं है।",
            "rain_unknown": "अभी आपके खेत का पूर्वानुमान उपलब्ध नहीं है, इसलिए दोनों स्थितियों के लिए तैयार रहें।",
            "steps": [
                "बारिश से पहले छिड़काव, खाद डालना और अनाज सुखाना पूरा कर लें।",
                "खेत की नालियाँ और मेड़ की नालियाँ साफ करें ताकि पानी खेत में न रुके।",
                "कटी फसल, चारा और बीज की बोरियाँ ढककर या ऊँची जगह पर रखें।",
                "दो-तीन दिन सिंचाई टालें और दोबारा पूर्वानुमान देखकर पानी दें।",
                "फसल फूल या कटाई के समय हो तो अभी मजदूरी और सुखाने की जगह तय करें।",
                "नुकसान हो तो फोटो लेकर रखें, कृषि अधिकारी को दिखाने के लिए।",
            ],
            "prevention": [
                "बारिश से पहले और हर तेज बारिश के बाद नालियाँ साफ रखें।",
                "बीज, चारा और खाद जमीन पर नहीं, पटिये या ऊँचे स्थान पर रखें।",
                "फसल पकते समय तिरपाल और कटाई की मजदूरी की योजना तैयार रखें।",
            ],
            "watch": "हर सुबह आधिकारिक पूर्वानुमान से संकेत की तुलना करें। तय समय में बारिश न आए तो ऐप इसे गलत अनुमान के रूप में दर्ज करेगा।",
            "consult": "बारिश बहुत तेज हो, या फसल मुरझाए, पीली पड़े या कीट का नुकसान दिखे तो कृषि अधिकारी या कृषि विज्ञान केंद्र से संपर्क करें।",
        },
        "pest": {
            "problem": "आपने कहा: “{observation}”. इसे आपकी {crop} फसल में “{indicator}” के रूप में दर्ज किया गया है। {rain}",
            "rain_wet": "अगले तीन दिनों में बारिश की संभावना है ({rain} मि.मी.), इसलिए पत्ते सूखने पर ही छिड़काव करें।",
            "rain_dry": "अगले तीन दिनों में बारिश कम है ({rain} मि.मी.), इसलिए कीट बढ़ सकते हैं।",
            "rain_unknown": "अभी आपके खेत का पूर्वानुमान उपलब्ध नहीं है।",
            "steps": [
                "खेत में दस पौधे ज़िग-ज़ैग तरीके से देखें और पत्तों, टहनियों और पत्तों के नीचे कीट गिनें।",
                "ज़्यादा प्रभावित टहनियाँ और कीटों को आश्रय देने वाले खरपतवार हटाकर नष्ट करें।",
                "हल्के प्रकोप में सुबह तेज पानी की धार से पत्तों के नीचे का हिस्सा धोएँ।",
                "कम प्रकोप के लिए सुझाया गया नीम या साबुन छिड़काव करें और लेबल का पालन करें।",
                "रासायनिक नियंत्रण के लिए कृषि अधिकारी से इस अवस्था के लिए उपयुक्त दवा पूछें, फिर लेबल की मात्रा मानें।",
                "पाँच से सात दिन बाद फिर गिनें और पहले-बाद की फोटो लें।",
            ],
            "prevention": [
                "ज़्यादा नाइट्रोजन खाद से बचें, इससे कोमल बढ़वार होती है जो रस चूसने वाले कीटों को भाती है।",
                "खेत की मेड़ और सीमाएँ खरपतवार-मुक्त रखें।",
                "फसल चक्र अपनाएँ और कैटलॉग में हो तो रोग-रोधी किस्म चुनें।",
            ],
            "watch": "नई टहनियाँ और छोटे पत्तों के नीचे देखें। ऐप इसे सत्यापित कीट रिकॉर्ड के आधार पर ही गिनता है।",
            "consult": "एक हफ्ते बाद भी कीट बढ़ते रहें तो फोटो और कुछ पत्ते लेकर कृषि अधिकारी या कृषि विज्ञान केंद्र जाएँ।",
        },
    },
    "mr": {
        "weather": {
            "problem": "तुम्ही सांगितले: “{observation}”. हे लक्षण स्थानिक पातळीवर “{indicator}” असे वाचले जाते. {rain}",
            "rain_wet": "तुमच्या शेतासाठी पुढील तीन दिवसांत सुमारे {rain} मि.मी. पाऊस अंदाज आहे, त्यामुळे पावसाची तयारी करा.",
            "rain_dry": "पुढील तीन दिवसांत सुमारे {rain} मि.मी. पाऊस अपेक्षित आहे; लक्षण दिसले तरी पाऊस निश्चित नाही.",
            "rain_unknown": "सध्या तुमच्या शेताचा अंदाज उपलब्ध नाही, त्यामुळे दोन्ही परिस्थितीसाठी तयार राहा.",
            "steps": [
                "पाऊस येण्यापूर्वी फवारणी, खत देणे आणि धान्य वाळवणे पूर्ण करा.",
                "शेतातील पाण्याचे वाटे आणि बांधाच्या चर साफ करा, पाणी साचू देऊ नका.",
                "कापलेले पीक, चारा आणि बियाण्याच्या पोती झाकून किंवा उंच जागी ठेवा.",
                "दोन-तीन दिवस पाणी देणे पुढे ढकला आणि पुन्हा अंदाज पाहून पाणी द्या.",
                "पीक फुलोऱ्यात किंवा कापणीजवळ असेल तर आत्ताच मजुरी आणि वाळवण्याची जागा ठरवा.",
                "नुकसान झाल्यास फोटो घ्या, कृषी अधिकाऱ्यांना दाखवण्यासाठी.",
            ],
            "prevention": [
                "पावसाळ्यापूर्वी आणि प्रत्येक जोरदार पावसानंतर पाण्याचे वाटे साफ ठेवा.",
                "बियाणे, चारा व खत जमिनीवर न ठेवता पाटीवर किंवा उंच जागी ठेवा.",
                "पीक परिपक्व होताना तरपाल आणि कापणीची मजुरी योजना तयार ठेवा.",
            ],
            "watch": "दररोज अधिकृत अंदाजाशी लक्षणाची तुलना करा; ठरलेल्या वेळेत पाऊस न आल्यास ॲप ते चुकीचे म्हणून नोंदवेल.",
            "consult": "पाऊस खूप जोरदार असेल किंवा पीक कोमेजले, पिवळे झाले, कीड दिसली तर कृषी अधिकारी किंवा कृषी विज्ञान केंद्राशी संपर्क साधा.",
        },
        "pest": {
            "problem": "तुम्ही सांगितले: “{observation}”. हे तुमच्या {crop} पिकावर “{indicator}” असे नोंदवले आहे. {rain}",
            "rain_wet": "पुढील तीन दिवसांत पावसाची शक्यता आहे ({rain} मि.मी.); पाने सुकल्यावरच फवारणी करा.",
            "rain_dry": "पुढील तीन दिवसांत पाऊस कमी आहे ({rain} मि.मी.); कीड वाढू शकते.",
            "rain_unknown": "सध्या तुमच्या शेताचा अंदाज उपलब्ध नाही.",
            "steps": [
                "शेतात दहा झाडे झिग-झॅग पद्धतीने तपासा आणि पाने, फुटवे व पानांच्या खालील बाजूवर कीड मोजा.",
                "जास्त प्रादुर्भाव असलेले फुटवे आणि कीडांना आश्रय देणारी तण काढून नष्ट करा.",
                "कमी प्रादुर्भावासाठी सकाळी जोरदार पाण्याच्या धारेने पानांची खालील बाजू धुवा.",
                "सौम्य प्रादुर्भावासाठी शिफारस केलेली निंबोळी किंवा साबण फवारणी करा आणि लेबल पाळा.",
                "रासायनिक नियंत्रणासाठी या टप्प्यासाठी योग्य औषध कृषी अधिकाऱ्यांना विचारा, नंतर लेबलातील मात्रा पाळा.",
                "पाच ते सात दिवसांनी पुन्हा मोजा आणि आधी-नंतरचे फोटो घ्या.",
            ],
            "prevention": [
                "जास्त नायट्रोजन खत टाळा; त्यामुळे रस शोषणाऱ्या किडींना आवडणारी मऊ वाढ होते.",
                "शेताच्या बांधा व कडा तणमुक्त ठेवा.",
                "पीक फेरपालट करा आणि कॅटलॉगमध्ये असेल तर रोगप्रतिकारक वाण निवडा.",
            ],
            "watch": "नवीन फुटवे आणि लहान पानांची खालील बाजू पाहा; ॲप हे प्रमाणित कीड नोंदींवरच गणले जाईल.",
            "consult": "आठवडाभरानंतरही कीड वाढत राहिली तर फोटो आणि काही पाने घेऊन कृषी अधिकारी किंवा कृषी विज्ञान केंद्रात जा.",
        },
    },
}

NOTES = {
    "en": "Offline guide built from the curated indicator catalogue. Add a Gemini API key for advice tailored to your exact words.",
    "kn": "ಸಂಗ್ರಹಿತ ಮಾಹಿತಿಯಿಂದ ಸಿದ್ಧಪಡಿಸಿದ ಮಾರ್ಗದರ್ಶನ. ನಿಮ್ಮ ಮಾತಿಗೆ ತಕ್ಕ ಸಲಹೆಗಾಗಿ Gemini API ಕೀ ಸೇರಿಸಿ.",
    "hi": "यह मार्गदर्शन संग्रहित जानकारी से बना है। आपके शब्दों के अनुसार सलाह के लिए Gemini API कुंजी जोड़ें।",
    "mr": "हे मार्गदर्शन संग्रहित माहितीवरून तयार केले आहे. तुमच्या शब्दांनुसार सल्ल्यासाठी Gemini API की जोडा.",
}

DISCLAIMERS = {
    "en": "General farm guidance, not a prescription. Confirm any pesticide choice and dose with your agriculture officer or the product label. This does not replace the official weather forecast.",
    "kn": "ಇದು ಸಾಮಾನ್ಯ ಕೃಷಿ ಮಾರ್ಗದರ್ಶನ, ಚಿಕಿತ್ಸಾ ಚೀಟಿ ಅಲ್ಲ. ಕೀಟನಾಶಕ ಮತ್ತು ಪ್ರಮಾಣವನ್ನು ಕೃಷಿ ಅಧಿಕಾರಿ ಅಥವಾ ಲೇಬಲ್‌ನೊಂದಿಗೆ ಖಚಿತಪಡಿಸಿ. ಇದು ಅಧಿಕೃತ ಹವಾಮಾನ ಮುನ್ಸೂಚನೆಯ ಬದಲಲ್ಲ.",
    "hi": "यह सामान्य कृषि मार्गदर्शन है, कोई नुस्खा नहीं। कीटनाशक और उसकी मात्रा कृषि अधिकारी या उत्पाद लेबल से पक्की करें। यह आधिकारिक मौसम पूर्वानुमान का विकल्प नहीं है।",
    "mr": "हे सामान्य कृषी मार्गदर्शन आहे, औषधाची चिठ्ठी नाही. कीटकनाशक आणि त्याची मात्रा कृषी अधिकारी किंवा उत्पादनाच्या लेबलवरून निश्चित करा. हे अधिकृत हवामान अंदाजाचा पर्याय नाही.",
}
