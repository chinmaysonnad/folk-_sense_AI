"""Traditional Indian farm practices the chatbot draws on.

These are practices farmers in India have long used (many are also promoted
in natural-farming programmes). `evidence` is deliberately cautious:
  - "studied": some field or lab studies support the effect
  - "traditional": long folk use, little formal testing
The chatbot must say which one applies and never promise a cure.
"""

from __future__ import annotations

FOLK_PRACTICES: list[dict] = [
    {
        "name": "Neem leaf / neem seed kernel extract spray",
        "local": "Neemastra, बेवु (kn), नीम का घोल (hi)",
        "for": "sucking pests (aphids, jassids, whitefly), caterpillars, leaf-eating pests",
        "how": "Soak crushed neem leaves or seed kernels overnight, filter, spray in the evening.",
        "evidence": "studied",
    },
    {
        "name": "Agniastra (neem, chilli, garlic, tobacco boiled in cow urine)",
        "local": "अग्निअस्त्र",
        "for": "stem borers, pod borers, fruit borers, bigger caterpillars",
        "how": "Traditional boiled brew filtered and diluted before spraying.",
        "evidence": "traditional",
    },
    {
        "name": "Brahmastra (leaves of neem, custard apple, karanj, papaya in cow urine)",
        "local": "ब्रह्मास्त्र",
        "for": "pod borers, fruit borers, sucking pests on many crops",
        "how": "Leaves boiled in cow urine, cooled, filtered and diluted before spraying.",
        "evidence": "traditional",
    },
    {
        "name": "Sour buttermilk spray",
        "local": "हुळि मज्जिगे (kn), खट्टी छाछ (hi), ताक (mr)",
        "for": "fungal leaf spots, powdery mildew, blights, leaf curl",
        "how": "Buttermilk kept a few days until sour, diluted with water and sprayed on leaves.",
        "evidence": "studied",
    },
    {
        "name": "Wood ash dusting",
        "local": "बूदि (kn), राख (hi)",
        "for": "aphids, leaf-eating beetles, fungal spots, stored-grain pests",
        "how": "Fine sieved ash dusted on wet leaves in early morning; mixed into stored grain.",
        "evidence": "traditional",
    },
    {
        "name": "Cow-urine (gomutra) spray",
        "local": "गोमूत्र",
        "for": "fungal and bacterial leaf disease, sucking pests, as a growth tonic",
        "how": "Old cow urine heavily diluted with water and sprayed.",
        "evidence": "traditional",
    },
    {
        "name": "Jeevamrut / Panchagavya soil tonic",
        "local": "जीवामृत, पंचगव्य",
        "for": "weak plants, poor soil, yellowing from poor nutrition, after flood or drought stress",
        "how": "Fermented cow dung, urine, jaggery and pulse flour mixed into irrigation water.",
        "evidence": "studied",
    },
    {
        "name": "Marigold border or trap crop",
        "local": "चेंडू फूल (hi), चेंडू (mr), ಚೆಂಡು ಹೂ (kn)",
        "for": "root-knot nematodes, tomato fruit borer, whitefly",
        "how": "Rows of marigold along borders and between beds pull pests away from the crop.",
        "evidence": "studied",
    },
    {
        "name": "Bird perches (T-shaped sticks) in the field",
        "local": "पक्षी थांबे",
        "for": "pod borers, caterpillars, armyworm in pulses and cereals",
        "how": "Place wooden T-sticks so birds can sit and eat caterpillars.",
        "evidence": "studied",
    },
    {
        "name": "Bonfire / light trap at night",
        "local": "दिवा सापळा (mr), दीपक जाल (hi)",
        "for": "moths of borers and hairy caterpillars, white grub beetles",
        "how": "A lamp over a pan of water or a small fire at field edge after dusk attracts moths.",
        "evidence": "studied",
    },
    {
        "name": "Mixed and border cropping (intercrop)",
        "local": "मिश्र खेती, अक्कडि साळु (kn)",
        "for": "pest spread, crop failure risk, soil fertility",
        "how": "Rows of pulses, sorghum, maize or mustard between the main crop.",
        "evidence": "studied",
    },
    {
        "name": "Summer deep ploughing",
        "local": "उन्हाळी नांगरट (mr), गर्मी की जुताई (hi)",
        "for": "soil-borne pests (white grub, pupae of borers), weeds, wilt",
        "how": "Plough deep in hot summer so sun and birds kill pests in the soil.",
        "evidence": "studied",
    },
    {
        "name": "Seed treatment with cow dung and urine (beejamrut)",
        "local": "बीजामृत",
        "for": "seed and seedling rot, damping off, wilt",
        "how": "Coat seed in the traditional mix and dry in shade before sowing.",
        "evidence": "traditional",
    },
    {
        "name": "Mulching with dry leaves or straw",
        "local": "आच्छादन",
        "for": "drought, soil drying, heat stress, weeds, soil splash that spreads leaf disease",
        "how": "Cover soil around plants with crop waste.",
        "evidence": "studied",
    },
    {
        "name": "Turmeric and lime / ash on wounds and stored seed",
        "local": "हळद-चुना",
        "for": "stem rot, cut wounds on trees, stored seed pests",
        "how": "Paste applied on cut ends; powder mixed with stored seed.",
        "evidence": "traditional",
    },
    {
        "name": "Ginger-garlic-chilli spray",
        "local": "अदरक-लहसुन-मिर्च घोल",
        "for": "sucking pests, thrips, mites, small caterpillars",
        "how": "Ground, soaked, filtered and diluted with water before spraying.",
        "evidence": "traditional",
    },
    {
        "name": "Raised beds and field drains before monsoon",
        "local": "सरी-वरंबा (mr), मेड़ (hi)",
        "for": "waterlogging, root rot, wilt, collar rot",
        "how": "Make ridges and open channels so rain water leaves the field quickly.",
        "evidence": "studied",
    },
    {
        "name": "Smoke and neem-leaf fumigation for livestock sheds",
        "local": "धुनी",
        "for": "flies, mosquitoes, ticks around cattle",
        "how": "Burn dry neem leaves at dusk near (not inside) the shed.",
        "evidence": "traditional",
    },
]


def folk_practices_text() -> str:
    return "\n".join(
        f"- {p['name']} [{p['local']}] — for: {p['for']}. How: {p['how']} Evidence: {p['evidence']}."
        for p in FOLK_PRACTICES
    )
