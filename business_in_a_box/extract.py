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
        "General consultation": ["general consultation", "consultation", "checkup", "check-up", "opd"],
        "Teeth cleaning": ["teeth cleaning", "dental cleaning", "scaling"],
        "Root canal": ["root canal"],
        "Braces": ["braces", "orthodontic"],
        "Vaccination": ["vaccination", "vaccine", "टीकाकरण"],
        "Blood tests": ["blood test", "pathology", "blood tests"],
        "X-ray": ["x-ray", "xray"],
        "Physiotherapy": ["physiotherapy", "physio"],
        "Eye checkup": ["eye checkup", "eye test"],
        "Dental implants": ["implant", "dental implants"],
    },
    "salon": {
        "Haircut": ["haircut", "hair cut", "hair cutting", "बाल कटिंग", "हेयरकट"],
        "Shaving": ["shaving", "shave", "शेविंग"],
        "Beard trim": ["beard trim", "beard"],
        "Hair colouring": ["hair colour", "hair color", "colouring", "coloring", "mehndi colour"],
        "Facial": ["facial", "फेशियल"],
        "Massage": ["massage", "मसाज"],
        "Manicure": ["manicure"],
        "Pedicure": ["pedicure"],
        "Bridal makeup": ["bridal", "makeup"],
        "Spa": ["spa"],
    },
    "gym": {
        "Weight training": ["weight training", "weights"],
        "Cardio": ["cardio"],
        "Personal training": ["personal training", "personal trainer"],
        "Yoga": ["yoga", "योगा", "योग"],
        "Zumba": ["zumba"],
        "CrossFit": ["crossfit"],
        "Diet plans": ["diet plan", "diet plans", "nutrition"],
        "Steam and shower": ["steam"],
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


@dataclass
class Extraction:
    name: str = ""
    business_type: str = ""
    services: list = field(default_factory=list)
    services_defaulted: bool = False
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
    patterns = [
        # Devanagari: नाम Style Hub है / नाम शर्मा सैलून है
        r"नाम\s+([^।.,]+?)\s*(?:है|हैं)",
        # Hinglish: naam Gupta General Store hai / ka naam X hai
        r"naam\s+([^.,]+?)\s*(?:hai|hain)\b",
        # English: is called X / is named X
        r"(?:is\s+)?(?:called|named)\s+([^.,]+?)(?:\s+in\s+[A-Z]|\s*[,.;]|$)",
        # English: my name is X (owner naming the business) — only with a type word nearby is risky; keep as last resort below.
    ]
    for pat in patterns:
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
    return list(DEFAULT_SERVICES.get(business_type, [])), True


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
