"""Offline pytest suite for Business-in-a-Box. Stdlib core + FastAPI TestClient."""
import json
import os
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from business_in_a_box import RuleBasedExtractor, generate_kit, normalize_phone
from business_in_a_box.generate import THEMES

HINDI = (
    "मेरा सैलून का नाम Style Hub है। यह नोएडा में है। "
    "यहाँ haircut, shaving और facial होते हैं। "
    "मेरा नंबर 9999999999 है। सुबह 10 बजे से रात 9 बजे तक खुला रहता है।"
)
HINGLISH = (
    "Meri kirana dukaan ka naam Gupta General Store hai, ye Delhi mein hai. "
    "Hum groceries, dairy aur snacks bechte hain. "
    "Mera number +91 99999 99999 hai. "
    "Subah 8 baje se raat 10 baje tak khuli rehti hai."
)
ENGLISH = (
    "My clinic is called CityCare Dental Clinic in Pune. "
    "We offer root canal, braces and teeth cleaning. "
    "Call us on 09999999999. Open Monday to Saturday, 10 AM to 8 PM."
)
GYM = (
    "My gym is called PowerHouse Fitness in Lucknow. We have cardio, "
    "weight training and personal training. Phone 9999999999. "
    "Open 6 AM to 10 PM."
)
RESTAURANT = (
    "Our restaurant is called Spice Route in Jaipur. We offer dine-in, "
    "takeaway and home delivery. Call 9999999999. Open 11 AM to 11 PM."
)
SAMPLES = {
    "salon": HINDI,
    "kirana": HINGLISH,
    "clinic": ENGLISH,
    "gym": GYM,
    "restaurant": RESTAURANT,
}


# ---------------------------------------------------------------- extraction
def test_hindi_extraction():
    ex = RuleBasedExtractor().extract(HINDI)
    assert ex.name == "Style Hub"
    assert ex.business_type == "salon"
    assert ex.city == "Noida"
    assert ex.phone == "9999999999"
    assert ex.language == "hi"
    assert "Haircut" in ex.services and "Facial" in ex.services
    assert "10" in ex.hours and "9" in ex.hours


def test_hinglish_extraction():
    ex = RuleBasedExtractor().extract(HINGLISH)
    assert ex.name == "Gupta General Store"
    assert ex.business_type == "kirana"
    assert ex.city == "Delhi"
    assert ex.phone == "9999999999"  # +91 and spaces stripped
    assert ex.language == "hi"
    assert "Groceries" in ex.services and "Snacks" in ex.services
    assert "8" in ex.hours and "10" in ex.hours


def test_english_extraction():
    ex = RuleBasedExtractor().extract(ENGLISH)
    assert ex.name == "CityCare Dental Clinic"
    assert ex.business_type == "clinic"
    assert ex.city == "Pune"
    assert ex.phone == "9999999999"  # trunk 0 stripped
    assert ex.language == "en"
    assert "Root canal" in ex.services and "Braces" in ex.services
    assert "10 AM" in ex.hours and "8 PM" in ex.hours


@pytest.mark.parametrize("raw,expected", [
    ("9999999999", "9999999999"),
    ("+91 99999 99999", "9999999999"),
    ("919999999999", "9999999999"),
    ("09999999999", "9999999999"),
    ("+91-99999-99999", "9999999999"),
    ("९९९९९९९९९९", "9999999999"),
    ("12345", None),
    ("999999999", None),
    ("99999999999", None),
    ("", None),
    (None, None),
])
def test_normalize_phone(raw, expected):
    assert normalize_phone(raw) == expected


HINGLISH_OWNER_FIRST = (
    "mera naam Ramesh hai, meri dukaan ka naam Sharma Hair Studio hai"
)
DEVANAGARI_GYM = (
    "मेरा नाम राहुल वर्मा है। मेरी जिम का नाम पावरहाउस फिटनेस है। "
    "हमारी सेवाएं हैं - योगा, वेट ट्रेनिंग, कार्डियो और पर्सनल ट्रेनिंग।"
)


def test_business_name_wins_over_owner_hinglish():
    ex = RuleBasedExtractor().extract(HINGLISH_OWNER_FIRST)
    assert ex.name == "Sharma Hair Studio"


def test_business_name_wins_over_owner_devanagari():
    ex = RuleBasedExtractor().extract(DEVANAGARI_GYM)
    assert ex.name == "पावरहाउस फिटनेस"
    assert ex.business_type == "gym"


def test_devanagari_gym_services():
    ex = RuleBasedExtractor().extract(DEVANAGARI_GYM)
    assert ex.name == "पावरहाउस फिटनेस"
    assert "Yoga" in ex.services
    assert "Weight training" in ex.services
    assert "Cardio" in ex.services
    assert "Personal training" in ex.services
    # All listed services recognised — no partial-services clarification.
    assert ex.services_partial is False


def test_services_cue_partial_clarification(tmp_path):
    # Cue present, but aerobics/swimming are not in the vocabulary:
    # only Yoga can be confirmed, so a clarification must name it
    # instead of silently claiming completeness.
    brief = (
        "मेरा नाम राहुल वर्मा है। मेरी जिम का नाम पावरहाउस फिटनेस है। "
        "हमारी सेवाएं हैं - योगा, एरोबिक्स और स्विमिंग। "
        "मेरा नंबर 9999999999 है।"
    )
    ex = RuleBasedExtractor().extract(brief)
    assert ex.services_partial is True
    out = tmp_path / "partial"
    result = generate_kit(brief, str(out))
    assert "services_partial" in result["flags"]
    assert any(
        "could only confirm" in q and "Yoga" in q
        for q in result["clarifications"]
    )


# ---------------------------------------------------------------- generation
@pytest.mark.parametrize("btype,sample", list(SAMPLES.items()))
def test_each_type_generates_all_outputs(tmp_path, btype, sample):
    out = tmp_path / btype
    result = generate_kit(sample, str(out))
    assert result["ok"] is True
    assert result["business"]["business_type"] == btype
    for key in ("business_json", "website", "queue_json", "queue_html", "summary"):
        assert os.path.isfile(result["files"][key]), key
    cfg = json.loads((out / "business.json").read_text())
    assert set(cfg.keys()) == {
        "name", "tagline", "services", "hours", "language", "owner_phone",
    }
    assert cfg["owner_phone"] == "9999999999"
    name = result["business"]["name"]
    assert name
    website = (out / "website" / "index.html").read_text()
    assert name in website
    assert "lorem" not in website.lower()
    queue = json.loads((out / "queue.json").read_text())
    assert queue["business_name"] == name
    assert queue["categories"], "queue needs token categories"
    assert {c["name"] for c in queue["categories"]} <= set(cfg["services"]) | {"General"}
    assert name in (out / "queue.html").read_text()
    assert name in (out / "summary.md").read_text()


def test_other_type_via_override(tmp_path):
    out = tmp_path / "other"
    result = generate_kit(
        "I run a small business, call me on 9999999999.",
        str(out),
        overrides={"name": "Misc Works", "business_type": "other"},
    )
    assert result["business"]["business_type"] == "other"
    assert os.path.isfile(result["files"]["website"])


def test_distinct_theme_per_type():
    accents = {t: THEMES[t]["accent"] for t in
               ("clinic", "salon", "gym", "kirana", "restaurant", "other")}
    assert len(set(accents.values())) == len(accents)


def test_website_uses_theme_and_real_facts(tmp_path):
    out = tmp_path / "kit"
    generate_kit(ENGLISH, str(out))
    website = (out / "website" / "index.html").read_text()
    assert THEMES["clinic"]["accent"] in website
    assert "Pune" in website and "Root canal" in website
    assert "tel:+919999999999" in website


def test_html_escaping(tmp_path):
    out = tmp_path / "esc"
    generate_kit(
        "Call 9999999999.", str(out),
        overrides={"name": "A <script>alert(1)</script> Shop",
                   "business_type": "salon"},
    )
    website = (out / "website" / "index.html").read_text()
    assert "<script>alert(1)</script> Shop" not in website
    assert "&lt;script&gt;" in website


# ------------------------------------------------------- errors and missing
def test_empty_transcript_raises(tmp_path):
    with pytest.raises(ValueError, match="empty_transcript"):
        generate_kit("   ", str(tmp_path / "x"))
    with pytest.raises(ValueError, match="empty_transcript"):
        generate_kit("", str(tmp_path / "x"))


def test_missing_fields_produce_clarifications(tmp_path):
    out = tmp_path / "sparse"
    result = generate_kit("I have a small shop somewhere.", str(out))
    assert result["ok"] is True  # generation still runs
    assert "name" in result["missing"]
    assert "phone" in result["missing"]
    assert any("name" in q.lower() for q in result["clarifications"])
    assert any("phone" in q.lower() for q in result["clarifications"])
    summary = (out / "summary.md").read_text()
    assert "Clarifications needed" in summary
    cfg = json.loads((out / "business.json").read_text())
    assert cfg["owner_phone"] == ""


def test_invalid_phone_flagged_not_saved(tmp_path):
    out = tmp_path / "badphone"
    result = generate_kit(
        "My salon is called Trim House in Agra. My number is 123456.",
        str(out),
    )
    assert "invalid_phone" in result["flags"]
    cfg = json.loads((out / "business.json").read_text())
    assert cfg["owner_phone"] == ""  # not silently saved
    assert any("phone" in q.lower() for q in result["clarifications"])
    assert "invalid_phone" in (out / "summary.md").read_text()


def test_services_defaulted_flag(tmp_path):
    out = tmp_path / "nosvc"
    result = generate_kit(
        "My gym is called Iron Paradise in Surat. Call 9999999999.",
        str(out),
    )
    assert "services_defaulted" in result["flags"]
    assert result["business"]["services"]  # starter list present


def test_overrides_win(tmp_path):
    out = tmp_path / "ovr"
    result = generate_kit(
        ENGLISH, str(out),
        overrides={"name": "Override Dental", "city": "Mumbai",
                   "phone": "8888888888"},
    )
    assert result["business"]["name"] == "Override Dental"
    assert result["business"]["city"] == "Mumbai"
    assert result["business"]["phone"] == "8888888888"


# ------------------------------------------------------------------ CLI/API
def _run_cli(args, cwd):
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.join(os.path.dirname(__file__), "..")
    return subprocess.run(
        [sys.executable, "-m", "business_in_a_box"] + args,
        capture_output=True, text=True, cwd=cwd, env=env,
    )


def test_cli_end_to_end(tmp_path):
    out = tmp_path / "cli-out"
    proc = _run_cli(
        ["generate", "--transcript", ENGLISH, "--out", str(out)], cwd=tmp_path
    )
    assert proc.returncode == 0, proc.stderr
    result = json.loads(proc.stdout)
    assert result["business"]["name"] == "CityCare Dental Clinic"
    for rel in ("business.json", "website/index.html", "queue.json",
                "queue.html", "summary.md"):
        assert (out / rel).is_file(), rel


def test_cli_empty_transcript(tmp_path):
    proc = _run_cli(
        ["generate", "--transcript", "  ", "--out", str(tmp_path / "x")],
        cwd=tmp_path,
    )
    assert proc.returncode == 2
    err = json.loads(proc.stderr)
    assert err["error"] == "empty_transcript"


def test_api(tmp_path):
    from fastapi.testclient import TestClient

    from business_in_a_box.api import app

    client = TestClient(app)
    health = client.get("/api/health")
    assert health.status_code == 200 and health.json()["ok"] is True

    resp = client.post("/api/generate", json={
        "transcript": HINGLISH, "out": str(tmp_path / "api-out"),
    })
    assert resp.status_code == 200
    body = resp.json()
    assert body["business"]["name"] == "Gupta General Store"
    assert os.path.isfile(body["files"]["business_json"])

    bad = client.post("/api/generate", json={"transcript": " "})
    assert bad.status_code == 400
    assert bad.json()["error"] == "empty_transcript"
    # Stable contract: detail carries the same code the dashboard maps.
    assert bad.json()["detail"] == "empty_transcript"

    missing = client.post("/api/generate", json={
        "transcript": "I have a shop.", "out": str(tmp_path / "api-sparse"),
    })
    assert missing.status_code == 200
    assert missing.json()["clarifications"]
