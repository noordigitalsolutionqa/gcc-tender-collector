import re
import unicodedata

CATEGORIES = {
    "HVAC and MEP": ("hvac", "chiller", "chillers", "ahu", "electrical", "تكييف", "تبريد", "كهرباء"),
    "Cleaning and facilities": ("cleaning", "janitorial", "pest control", "تنظيف", "النظافة", "الحشرات"),
    "Healthcare": ("medical", "hospital beds", "pharmaceutical", "طبية", "مستلزمات طبية"),
    "IT and software": ("erp", "software", "network equipment", "برمجيات", "تقنية المعلومات"),
    "Construction": ("construction", "civil works", "renovation", "الإنشاءات", "مقاولات", "ترميم"),
    "Oil and gas": ("oilfield", "drilling", "petroleum", "نفط", "الحفر"),
    "Logistics": ("freight", "transport", "warehousing", "شحن", "نقل", "تخزين"),
    "Security": ("guarding", "cctv", "حراسة", "كاميرات مراقبة"),
    "Food and catering": ("catering", "food supply", "تموين", "أغذية"),
    "Professional services": ("consultancy", "audit", "training", "استشارات", "تدقيق", "تدريب"),
    "Industrial supplies": ("valves", "pumps", "spare parts", "صمامات", "مضخات", "قطع غيار"),
}


def classify(title, description):
    def normalize(value):
        return "".join(
            char for char in unicodedata.normalize("NFKC", value.casefold())
            if unicodedata.category(char) != "Mn" and char != "ـ"
        )

    title = normalize(title)
    description = normalize(description)
    scores = {}
    for category, terms in CATEGORIES.items():
        for term in terms:
            pattern = rf"(?<!\w){re.escape(normalize(term))}(?!\w)"
            score = 3 * bool(re.search(pattern, title)) + bool(re.search(pattern, description))
            if score:
                scores[category] = scores.get(category, 0) + score
    ranked = sorted(scores, key=lambda category: (-scores[category], category))
    return (ranked[0], ranked[1:]) if ranked else ("Unclassified", [])
