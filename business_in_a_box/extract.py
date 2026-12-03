"""Rule-based extraction of business facts from a voice-note transcript.

Deterministic and stdlib-only. Handles English, Hinglish (Roman Hindi) and
Hindi (Devanagari), including transcripts that mix all three. An optional
LLM extractor can implement :class:`Extractor` later; v1 ships only
:class:`RuleBasedExtractor`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .phone import find_phone_candidates, normalize_phone

BUSINESS_TYPES = ("clinic", "salon", "gym", "kirana", "restaurant", "other")

TYPE_LABELS = {
    "clinic": "Clinic",
    "salon": "Salon",
    "gym": "Gym",
    "kirana": "Kirana store",
    "restaurant": "Restaurant",
    "other": "Local business",
}

# Keywords that identify a business type. Latin entries are matched
# case-insensitively on word boundaries; Devanagari entries as substrings.
TYPE_KEYWORDS = {
    "clinic": [
        "clinic", "doctor", "dental", "hospital", "physiotherapy",
        "physiotherapist", "nursing home", "pathology", "diagnostic",
        "क्लिनिक", "क्लीनिक", "डॉक्टर", "अस्पताल", "दवाखाना", "चिकित्सक",
    ],
    "salon": [
        "salon", "parlour", "parlor", "barber", "beauty parlour",
        "hair studio", "spa and salon",
        "सैलून", "नाई", "ब्यूटी पार्लर",
    ],
    "gym": [
        "gym", "fitness", "health club", "yoga studio", "yoga centre",
        "yoga center", "crossfit",
        "जिम", "योगा",
    ],
    "kirana": [
        "kirana", "grocery", "general store", "provision store",
        "ration shop", "departmental store",
        "किराना", "परचून", "राशन",
    ],
    "restaurant": [
        "restaurant", "cafe", "café", "dhaba", "eatery", "tiffin",
        "bakery", "food joint", "canteen", "bhojnalaya",
        "रेस्टोरेंट", "रेस्तरां", "ढाबा", "कैफे", "बेकरी", "भोजनालय",
    ],
}

# Canonical services per type: canonical name -> aliases found in transcripts.
SERVICE_VOCAB = {
    "clinic": {
        "General consultation": ["general consultation", "consultation", "checkup", "check-up", "opd", "परामर्श", "सामान्य परामर्श"],
        "Teeth cleaning": ["teeth cleaning", "dental cleaning", "scaling", "दांतों की सफाई", "दांत सफाई"],
        "Root canal": ["root canal", "रूट कैनाल"],
        "Braces": ["braces", "orthodontic", "ब्रेसेस"],
        "Vaccination": ["vaccination", "vaccine", "टीकाकरण"],
        "Blood tests": ["blood test", "pathology", "blood tests", "ब्लड टेस्ट", "खून की जांच"],
        "X-ray": ["x-ray", "xray", "एक्स-रे", "एक्सरे"],
        "Physiotherapy": ["physiotherapy", "physio", "फिजियोथेरेपी"],
        "Eye checkup": ["eye checkup", "eye test", "आंखों की जांच", "नेत्र जांच"],
        "Dental implants": ["implant", "dental implants", "इम्प्लांट"],
    },
    "salon": {
        "Haircut": ["haircut", "hair cut", "hair cutting", "बाल कटिंग", "हेयरकट", "हेयर कटिंग"],
        "Shaving": ["shaving", "shave", "शेविंग"],
        "Beard trim": ["beard trim", "beard", "दाढ़ी ट्रिम", "बियर्ड ट्रिम"],
        "Hair colouring": ["hair colour", "hair color", "colouring", "coloring", "mehndi colour", "हेयर कलर", "हेयर कलरिंग"],
        "Facial": ["facial", "फेशियल"],
        "Massage": ["massage", "मसाज"],
        "Manicure": ["manicure", "मैनिक्योर", "मैनीक्योर"],
        "Pedicure": ["pedicure", "पेडिक्योर", "पैडीक्योर"],
        "Bridal makeup": ["bridal", "makeup", "मेकअप", "दुल्हन मेकअप"],
        "Spa": ["spa", "स्पा"],
    },
    "gym": {
        "Weight training": ["weight training", "weights", "वेट ट्रेनिंग", "वेटट्रेनिंग", "वजन प्रशिक्षण"],
        "Cardio": ["cardio", "कार्डियो"],
        "Personal training": ["personal training", "personal trainer", "पर्सनल ट्रेनिंग", "पर्सनल ट्रेनर", "व्यक्तिगत प्रशिक्षण"],
        "Yoga": ["yoga", "योगा", "योग"],
        "Zumba": ["zumba", "ज़ुम्बा", "जुम्बा"],
        "CrossFit": ["crossfit", "क्रॉसफिट", "क्रॉसफ़िट", "क्रासफिट"],
        "Diet plans": ["diet plan", "diet plans", "nutrition", "डाइट प्लान", "डाइट"],
        "Steam and shower": ["steam", "स्टीम"],
    },
    "kirana": {
        "Groceries": ["groceries", "grocery", "किराना सामान"],
        "Dairy products": ["dairy", "milk", "doodh", "दूध", "दही"],
        "Snacks": ["snacks", "namkeen", "नाश्ता सामान"],
        "Fresh vegetables": ["vegetables", "sabzi", "सब्जी"],
        "Fruits": ["fruits", "fal", "फल"],
        "Household essentials": ["household", "household items", "household essentials"],
        "Beverages": ["beverages", "cold drink", "soft drinks"],
        "Home delivery": ["home delivery", "delivery"],
    },
    "restaurant": {
        "Dine-in": ["dine-in", "dine in", "dinein"],
        "Takeaway": ["takeaway", "take away", "take-away"],
        "Home delivery": ["home delivery", "delivery"],
        "Catering": ["catering"],
        "Tiffin service": ["tiffin"],
        "Breakfast": ["breakfast", "nashta"],
        "Lunch": ["lunch"],
        "Dinner": ["dinner"],
        "Biryani": ["biryani", "बिरयानी"],
        "Thali": ["thali", "थाली"],
    },
    "other": {},
}

DEFAULT_SERVICES = {
    "clinic": ["General consultation"],
    "salon": ["Haircut"],
    "gym": ["Weight training", "Cardio"],
    "kirana": ["Groceries"],
    "restaurant": ["Dine-in", "Takeaway"],
    "other": [],
}

# City dictionary: normalised output -> spellings (Latin + Devanagari).
CITIES = {
    "Noida": ["noida", "नोएडा"],
    "Greater Noida": ["greater noida", "ग्रेटर नोएडा"],
    "Delhi": ["delhi", "दिल्ली"],
    "New Delhi": ["new delhi", "नई दिल्ली"],
    "Ghaziabad": ["ghaziabad", "गाज़ियाबाद", "गाजियाबाद"],
    "Gurugram": ["gurugram", "gurgaon", "गुड़गांव"],
    "Mumbai": ["mumbai", "मुंबई"],
    "Pune": ["pune", "पुणे"],
    "Bengaluru": ["bengaluru", "bangalore", "बेंगलुरु"],
    "Hyderabad": ["hyderabad", "हैदराबाद"],
    "Chennai": ["chennai", "चेन्नई"],
    "Kolkata": ["kolkata", "कोलकाता"],
    "Jaipur": ["jaipur", "जयपुर"],
    "Lucknow": ["lucknow", "लखनऊ"],
    "Kanpur": ["kanpur", "कानपुर"],
    "Agra": ["agra", "आगरा"],
    "Meerut": ["meerut", "मेरठ"],
    "Indore": ["indore", "इंदौर"],
    "Ahmedabad": ["ahmedabad", "अहमदाबाद"],
    "Surat": ["surat", "सूरत"],
    "Patna": ["patna", "पटना"],
    "Varanasi": ["varanasi", "वाराणसी"],
}

_HINGLISH_MARKERS = [
    "mera", "meri", "mere", "hai", "hain", "mein", "ka naam", "ki dukaan",
    "khulta", "khulti", "baje", "bechte", "karta", "karti", "chahiye",
]

_STOP_TRAILING = re.compile(
    r"\s+(?:hai|hain|is|in|at|jo|aur|and|ye|yeh|यह|है|में)\b.*$", re.IGNORECASE
)


_SERVICE_CUES = ("सेवाएं", "सेवाएँ", "सुविधाएं", "सुविधाएँ", "services", "facilities")


def _services_cue_partial(text_low: str, found_count: int) -> bool:
    """True when a services cue lists more items than were recognised."""
    cue_idx = -1
    cue_len = 0
    for cue in _SERVICE_CUES:
        idx = text_low.find(cue)
        if idx != -1 and (cue_idx == -1 or idx < cue_idx):
            cue_idx, cue_len = idx, len(cue)
    if cue_idx == -1:
        return False
    tail = text_low[cue_idx + cue_len:]
    # Cut the tail at the end of the services sentence / next topic.
    tail = re.split(r"[।.\n]|मेरा नंबर|मेरा नम्बर|phone|call|नंबर|खुल|open", tail, maxsplit=1)[0]
    tail = re.sub(r"^\s*(?:हैं|है|are|is|:|-)+\s*", "", tail)
    if not tail.strip():
        return False
    parts = [p.strip(" -:") for p in re.split(r",|और| and | व ", tail)]
    listed = [p for p in parts if len(p) >= 2]
    if len(listed) > found_count:
        return True
    # Fallback: cue present but only 0-1 recognised and the tail clearly
    # names something (long enough to be a list).
    return found_count <= 1 and len(tail.strip()) >= 12


@dataclass
class Extraction:
    name: str = ""
    business_type: str = ""
    services: list = field(default_factory=list)
    services_defaulted: bool = False
    services_cue: bool = False
    services_partial: bool = False
    city: str = ""
    phone: str = ""            # normalised 10-digit, "" if none/invalid
    phone_raw: str = ""        # raw candidate as heard, "" if none found
    phone_invalid: bool = False
    hours: str = ""
    language: str = "en"       # "hi" or "en"

    @property
    def missing(self) -> list[str]:
        out = []
        if not self.name:
            out.append("name")
        if not self.business_type:
            out.append("type")
        if not self.phone:
            out.append("phone")
        return out


class Extractor:
    """Interface for transcript extractors (LLM-backed ones may follow)."""

    def extract(self, transcript: str) -> Extraction:  # pragma: no cover
        raise NotImplementedError


def _contains(text_low: str, keyword: str) -> bool:
    if any("ऀ" <= ch <= "ॿ" for ch in keyword):
        return keyword in text_low
    return re.search(r"(?<!\w)" + re.escape(keyword) + r"(?!\w)", text_low) is not None


def _clean_name(raw: str) -> str:
    name = raw.strip(" .,;:\"'()")
    # Cut anything from a trailing stop-phrase ("hai", "in Pune", ...)
    name = _STOP_TRAILING.sub("", name).strip(" .,;:")
    # Keep at most 6 words — longer is usually a sentence, not a name.
    words = name.split()
    if len(words) > 6:
        name = " ".join(words[:6])
    return name


def _extract_name(text: str) -> str:
    # Priority 1: explicit BUSINESS-name patterns. These must win over
    # owner-name patterns ("mera naam Ramesh hai") wherever both appear.
    business_patterns = [
        # Devanagari: <possessive> <business-word> का नाम X है
        r"का\s+नाम\s+([^।.,]+?)\s*(?:है|हैं|$)",
        # Hinglish: <possessive> <business-word> ka naam X hai
        r"ka\s+naam\s+([^.,]+?)\s*(?:hai|hain)\b",
        # English: business name is X
        r"business\s+name\s+is\s+([^.,]+?)(?:\s+in\s+[A-Z]|\s*[,.;]|$)",
        # English: my/our <business-word> is called/named X
        r"(?:my|our)\s+(?:\w+\s+){0,3}?\bis\s+(?:called|named)\s+([^.,]+?)(?:\s+in\s+[A-Z]|\s*[,.;]|$)",
        # English: is called X / is named X (generic)
        r"(?:is\s+)?(?:called|named)\s+([^.,]+?)(?:\s+in\s+[A-Z]|\s*[,.;]|$)",
    ]
    for pat in business_patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            name = _clean_name(m.group(1))
            if name and len(name) >= 2:
                return name
    # Priority 2: generic naam patterns (may be the business name when no
    # explicit business pattern was given).
    generic_patterns = [
        # Devanagari: नाम Style Hub है / नाम शर्मा सैलून है
        r"नाम\s+([^।.,]+?)\s*(?:है|हैं)",
        # Hinglish: naam Gupta General Store hai
        r"naam\s+([^.,]+?)\s*(?:hai|hain)\b",
    ]
    for pat in generic_patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            name = _clean_name(m.group(1))
            if name and len(name) >= 2:
                return name
    # Priority 3 (fallback only): owner-name patterns — "mera naam X hai",
    # "मेरा नाम X है", "my name is X". Used only when nothing above matched.
    owner_patterns = [
        r"मेरा\s+नाम\s+([^।.,]+?)\s*(?:है|हैं|$)",
        r"(?:mera|meri|my)\s+name\s+is\s+([^.,]+?)(?:\s+in\s+[A-Z]|\s*[,.;]|$)",
        r"mera\s+naam\s+([^.,]+?)\s*(?:hai|hain)\b",
    ]
    for pat in owner_patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            name = _clean_name(m.group(1))
            if name and len(name) >= 2:
                return name
    # Fallback: "CityCare Dental Clinic in Pune" / "Sharma Hair Studio is a salon"
    m = re.search(
        r"([A-Z][\w&']+(?:\s+[A-Z][\w&']+){0,3})\s+(?:is\s+a|is\s+an|in\s+[A-Z]|—|-)",
        text,
    )
    if m:
        name = _clean_name(m.group(1))
        # Reject sentence fragments that start with common non-name words.
        if name and name.split()[0].lower() not in {
            "we", "our", "the", "this", "it", "call", "open", "my",
        }:
            return name
    return ""


def _extract_type(text_low: str) -> str:
    for btype, keywords in TYPE_KEYWORDS.items():
        for kw in keywords:
            if _contains(text_low, kw):
                return btype
    return ""


def _extract_services(text_low: str, business_type: str) -> tuple[list, bool]:
    found: list[str] = []
    vocab = SERVICE_VOCAB.get(business_type, {}) if business_type else {}
    # If type unknown, scan every type's vocabulary.
    vocabs = [vocab] if vocab else list(SERVICE_VOCAB.values())
    for v in vocabs:
        for canonical, aliases in v.items():
            if canonical in found:
                continue
            if any(_contains(text_low, a) for a in aliases):
                found.append(canonical)
    if found:
        return found, False
    defaults = list(DEFAULT_SERVICES.get(business_type, []))
    # Only claim "defaulted" when a starter list was actually used;
    # unknown / "other" types have no starter list (empty, not defaulted).
    return defaults, bool(defaults)


def _extract_city(text: str, text_low: str) -> str:
    for city, spellings in CITIES.items():
        for s in spellings:
            if _contains(text_low, s):
                return city
    return ""


_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def _extract_hours(text: str) -> str:
    t = text.translate(_DEV_DIGITS)
    # English: "Monday to Saturday, 10 AM to 8 PM" / "10 AM to 8 PM"
    m = re.search(
        r"((?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*\s*(?:to|-)\s*"
        r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*,?\s*)?"
        r"(\d{1,2}(?::\d{2})?\s*[AaPp][Mm]\s*(?:to|-|–)\s*"
        r"\d{1,2}(?::\d{2})?\s*[AaPp][Mm])",
        t,
    )
    if m:
        hours = (m.group(1) or "") + m.group(2)
        return re.sub(r"\s+", " ", hours).strip(" ,")
    # Hinglish/Hindi spoken: "subah 8 baje se raat 10 baje tak",
    # "सुबह 10 बजे से रात 9 बजे तक"
    m = re.search(
        r"((?:subah|sham|shaam|raat|dopahar|सुबह|शाम|रात|दोपहर)?\s*"
        r"\d{1,2}(?::\d{2})?\s*(?:baje|बजे)\s*(?:se|से)\s*"
        r"(?:subah|sham|shaam|raat|dopahar|सुबह|शाम|रात|दोपहर)?\s*"
        r"\d{1,2}(?::\d{2})?\s*(?:baje|बजे)(?:\s*(?:tak|तक))?)",
        t,
        re.IGNORECASE,
    )
    if m:
        return re.sub(r"\s+", " ", m.group(1)).strip(" .,")
    # "roz 9 se 6" style is too ambiguous — leave hours empty.
    return ""


def _detect_language(text: str, text_low: str) -> str:
    if re.search(r"[ऀ-ॿ]", text):
        return "hi"
    if any(re.search(r"\b" + re.escape(m) + r"\b", text_low) for m in _HINGLISH_MARKERS):
        return "hi"
    return "en"


class RuleBasedExtractor(Extractor):
    def extract(self, transcript: str) -> Extraction:
        text = (transcript or "").strip()
        text_low = text.lower()
        ex = Extraction()
        ex.language = _detect_language(text, text_low)
        ex.name = _extract_name(text)
        ex.business_type = _extract_type(text_low)
        ex.services, ex.services_defaulted = _extract_services(
            text_low, ex.business_type
        )
        ex.services_cue = any(cue in text_low for cue in _SERVICE_CUES)
        if ex.services_cue and not ex.services_defaulted:
            ex.services_partial = _services_cue_partial(
                text_low, len(ex.services)
            )
        ex.city = _extract_city(text, text_low)
        ex.hours = _extract_hours(text)
        candidates = find_phone_candidates(text)
        if candidates:
            ex.phone_raw = candidates[0]
            normalised = normalize_phone(candidates[0])
            if normalised:
                ex.phone = normalised
            else:
                ex.phone_invalid = True
        if not ex.phone and not ex.phone_invalid:
            # A shorter digit run offered *as* a phone number ("my number is
            # 123456") is an invalid phone, not a missing one — flag it.
            m = re.search(
                r"(?:number|phone|mobile|call|नंबर|मोबाइल|फोन)"
                r"[^0-9०-९]{0,30}(\+?[0-9०-९][0-9०-९\s\-]{3,})",
                text,
                re.IGNORECASE,
            )
            if m and normalize_phone(m.group(1)) is None:
                digit_count = len(re.sub(r"\D", "", m.group(1)))
                if digit_count >= 4:
                    ex.phone_raw = m.group(1).strip()
                    ex.phone_invalid = True
        return ex
