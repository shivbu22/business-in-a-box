"""Kit generation: turn extracted business facts into the 4 outputs.

Outputs (per business, into the output directory):
  business.json       — AI Voice Receptionist v2 config (exact schema)
  website/index.html  — single-page site, distinct look per business type
  queue.json          — ScanQ-style token-queue config
  queue.html          — self-contained token-queue page
  summary.md          — what was generated + what is missing

Stdlib only. Every interpolated fact is HTML-escaped.
"""
from __future__ import annotations

import html
import json
import os
import re

from .extract import DEFAULT_SERVICES, TYPE_LABELS, Extraction, RuleBasedExtractor
from .phone import normalize_phone

# Distinct look per business type: solid palette + layout accent.
# (No gradients, no generic template chrome.)
THEMES = {
    "clinic": {
        "bg": "#f4f8f7", "ink": "#123332", "accent": "#0f766e",
        "accent_ink": "#ffffff", "card": "#ffffff", "muted": "#5b7370",
        "font": "Georgia, 'Times New Roman', serif", "layout": "split",
        "hero_align": "left",
    },
    "salon": {
        "bg": "#171017", "ink": "#f5ecef", "accent": "#c2567c",
        "accent_ink": "#ffffff", "card": "#241722", "muted": "#b9a3ad",
        "font": "'Playfair Display', Georgia, serif", "layout": "centred",
        "hero_align": "center",
    },
    "gym": {
        "bg": "#101210", "ink": "#f2f4ec", "accent": "#a3c614",
        "accent_ink": "#101210", "card": "#1b1e1a", "muted": "#9aa38f",
        "font": "'Arial Black', Arial, sans-serif", "layout": "banner",
        "hero_align": "left",
    },
    "kirana": {
        "bg": "#fdf8ec", "ink": "#2c2a1c", "accent": "#2e7d32",
        "accent_ink": "#ffffff", "card": "#ffffff", "muted": "#75705a",
        "font": "Verdana, Geneva, sans-serif", "layout": "list",
        "hero_align": "left",
    },
    "restaurant": {
        "bg": "#fffaf2", "ink": "#3d2314", "accent": "#9a3b1e",
        "accent_ink": "#ffffff", "card": "#ffffff", "muted": "#8a6d58",
        "font": "Georgia, 'Times New Roman', serif", "layout": "centred",
        "hero_align": "center",
    },
    "other": {
        "bg": "#f6f7f9", "ink": "#1d2733", "accent": "#33566e",
        "accent_ink": "#ffffff", "card": "#ffffff", "muted": "#66727e",
        "font": "Arial, Helvetica, sans-serif", "layout": "split",
        "hero_align": "left",
    },
}


def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug or "business"


def _esc(text) -> str:
    return html.escape(str(text or ""), quote=True)


def clarification_questions(ex: Extraction) -> list[str]:
    qs = []
    if not ex.name:
        qs.append("What is the business's name?")
    if not ex.business_type:
        qs.append(
            "What type of business is it (clinic, salon, gym, kirana store, "
            "restaurant, or something else)?"
        )
    if ex.phone_invalid:
        qs.append(
            "The phone number in the brief could not be read as a valid "
            "10-digit Indian mobile number — what is the correct number "
            "customers should call?"
        )
    elif not ex.phone:
        qs.append("What phone number should customers call?")
    if not ex.city:
        qs.append("Which city is the business in?")
    if not ex.hours:
        qs.append("What are the opening hours?")
    if ex.services_defaulted and ex.business_type:
        qs.append(
            "Which services should be listed? (A starter list was used — "
            "please confirm it.)"
        )
    elif not ex.services:
        qs.append("Which services should be listed?")
    elif getattr(ex, "services_partial", False) and ex.services:
        qs.append(
            "I could only confirm these services: "
            + ", ".join(ex.services)
            + " — tell me the rest (did I miss any services you offer?)"
        )
    return qs


def _tagline(ex: Extraction) -> str:
    label = TYPE_LABELS.get(ex.business_type, "Local business")
    if ex.city:
        return f"{label} in {ex.city}"
    return label


def build_business_config(ex: Extraction) -> dict:
    """The receptionist v2 config — exactly its 6 schema keys."""
    return {
        "name": ex.name,
        "tagline": _tagline(ex),
        "services": list(ex.services),
        "hours": ex.hours,
        "language": ex.language,
        # An invalid phone is flagged, never silently saved.
        "owner_phone": ex.phone if not ex.phone_invalid else "",
    }


def build_website_html(ex: Extraction) -> str:
    theme = THEMES.get(ex.business_type or "other", THEMES["other"])
    name = _esc(ex.name or "Your business")
    label = TYPE_LABELS.get(ex.business_type, "Local business")
    services = ex.services or []
    services_line = ", ".join(services)
    intro_bits = []
    if services_line:
        intro_bits.append(f"{services_line} — right here")
    if ex.city:
        intro_bits.append(f"in {ex.city}")
    intro = " ".join(intro_bits).strip()
    if intro:
        intro = intro[0].upper() + intro[1:] + "."
    else:
        intro = f"{label} — walk in or call to book."
    service_items = "\n".join(
        f'      <li><span>{_esc(s)}</span><a href="../queue.html">Take a token</a></li>'
        for s in services
    ) or '      <li><span>Walk-ins welcome</span></li>'
    hours_block = (
        f'<p class="hours">Open: {_esc(ex.hours)}</p>' if ex.hours else ""
    )
    call_block = (
        f'<a class="call" href="tel:+91{_esc(ex.phone)}">Call {_esc(ex.phone)}</a>'
        if ex.phone
        else '<span class="call call-off">Call us — number coming soon</span>'
    )
    city_block = f'<p class="city">{_esc(ex.city)}</p>' if ex.city else ""
    uppercase = "text-transform:uppercase;letter-spacing:.04em;" if theme["layout"] == "banner" else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name} — {_esc(label)}</title>
<style>
  body {{ margin:0; background:{theme['bg']}; color:{theme['ink']};
         font-family:{theme['font']}; }}
  .wrap {{ max-width:860px; margin:0 auto; padding:32px 20px 56px; }}
  header {{ text-align:{theme['hero_align']}; border-bottom:3px solid {theme['accent']};
            padding-bottom:20px; }}
  h1 {{ margin:0 0 6px; font-size:2.4rem; {uppercase} }}
  .tag {{ color:{theme['accent']}; font-weight:bold; margin:0; }}
  .city, .hours {{ color:{theme['muted']}; margin:6px 0 0; }}
  .intro {{ font-size:1.15rem; line-height:1.55; }}
  .call {{ display:inline-block; background:{theme['accent']}; color:{theme['accent_ink']};
           padding:12px 22px; border-radius:6px; text-decoration:none; font-weight:bold; }}
  .call-off {{ background:{theme['card']}; color:{theme['muted']}; border:1px solid {theme['muted']}; }}
  h2 {{ margin-top:36px; }}
  ul.services {{ list-style:none; padding:0; }}
  ul.services li {{ background:{theme['card']}; border-left:4px solid {theme['accent']};
                    padding:12px 16px; margin:0 0 10px; display:flex;
                    justify-content:space-between; gap:12px; }}
  ul.services a {{ color:{theme['accent']}; }}
  footer {{ margin-top:44px; color:{theme['muted']}; font-size:.9rem; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>{name}</h1>
    <p class="tag">{_esc(label)}</p>
    {city_block}
  </header>
  <p class="intro">{_esc(intro)}</p>
  {call_block}
  {hours_block}
  <h2>Services</h2>
  <ul class="services">
{service_items}
  </ul>
  <h2>Skip the wait</h2>
  <p>Take a token online and walk in when your turn is close:
     <a href="../queue.html">open the token queue</a>.</p>
  <footer>{name} — generated with Business-in-a-Box.</footer>
</div>
</body>
</html>
"""


def build_queue_config(ex: Extraction) -> dict:
    categories = []
    for i, service in enumerate(ex.services):
        prefix = chr(ord("A") + i) if i < 26 else f"S{i + 1}"
        categories.append(
            {"id": _slug(service), "name": service, "prefix": prefix}
        )
    if not categories:
        categories = [{"id": "general", "name": "General", "prefix": "A"}]
    return {
        "business_name": ex.name,
        "business_type": ex.business_type or "other",
        "city": ex.city,
        "phone": ex.phone,
        "categories": categories,
        "now_serving": {},
        "next_token": {c["id"]: 1 for c in categories},
    }


def build_queue_html(ex: Extraction) -> str:
    theme = THEMES.get(ex.business_type or "other", THEMES["other"])
    name = _esc(ex.name or "Your business")
    config_json = json.dumps(build_queue_config(ex))
    buttons = "\n".join(
        f'    <button data-cat="{_esc(c["id"])}" data-prefix="{_esc(c["prefix"])}">'
        f'{_esc(c["name"])}</button>'
        for c in build_queue_config(ex)["categories"]
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{name} — Token Queue</title>
<style>
  body {{ margin:0; background:{theme['bg']}; color:{theme['ink']};
         font-family:{theme['font']}; }}
  .wrap {{ max-width:640px; margin:0 auto; padding:32px 20px 56px; }}
  h1 {{ margin-bottom:4px; }}
  .sub {{ color:{theme['muted']}; }}
  button {{ display:block; width:100%; margin:10px 0; padding:14px;
            background:{theme['accent']}; color:{theme['accent_ink']};
            border:0; border-radius:6px; font-size:1rem; cursor:pointer; }}
  #mine {{ background:{theme['card']}; border-left:4px solid {theme['accent']};
           padding:16px; margin-top:24px; font-size:1.1rem; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>{name}</h1>
  <p class="sub">Pick a service to take your token.</p>
{buttons}
  <div id="mine">Your token will appear here.</div>
</div>
<script>
  const CONFIG = {config_json};
  const KEY = "bib-queue-" + (CONFIG.business_name || "business");
  function load() {{ try {{ return JSON.parse(localStorage.getItem(KEY)) || {{}}; }} catch (e) {{ return {{}}; }} }}
  function save(s) {{ localStorage.setItem(KEY, JSON.stringify(s)); }}
  document.querySelectorAll("button[data-cat]").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const state = load();
      const cat = btn.getAttribute("data-cat");
      const prefix = btn.getAttribute("data-prefix");
      const next = (state[cat] || 0) + 1;
      state[cat] = next;
      save(state);
      const token = prefix + "-" + String(next).padStart(3, "0");
      document.getElementById("mine").textContent =
        "Your token: " + token + " — please wait for it to be called.";
    }});
  }});
</script>
</body>
</html>
"""


def build_summary_md(ex: Extraction, files: dict, questions: list[str]) -> str:
    label = TYPE_LABELS.get(ex.business_type, "—") if ex.business_type else "—"
    lines = [
        f"# {ex.name or 'Business kit'} — generation summary",
        "",
        "## Extracted facts",
        f"- Name: {ex.name or '(missing)'}",
        f"- Type: {label}",
        f"- City: {ex.city or '(missing)'}",
        f"- Phone: {ex.phone or '(missing)'}",
        f"- Hours: {ex.hours or '(missing)'}",
        f"- Language of brief: {ex.language}",
        f"- Services: {', '.join(ex.services) if ex.services else '(none)'}",
    ]
    if ex.services_defaulted and ex.services:
        lines.append(
            "  (starter list for this business type — not stated in the brief)"
        )
    if getattr(ex, "services_partial", False) and ex.services:
        lines.append(
            "  (services list may be incomplete — only the services above "
            "could be confirmed from the brief)"
        )
    if ex.phone_invalid:
        lines += [
            "",
            "## Flags",
            f"- invalid_phone: '{ex.phone_raw}' is not a valid 10-digit "
            "Indian mobile number. It was NOT written into business.json.",
        ]
    lines += ["", "## Generated files"]
    for key, path in files.items():
        lines.append(f"- {key}: {path}")
    if questions:
        lines += ["", "## Clarifications needed"]
        lines += [f"{i + 1}. {q}" for i, q in enumerate(questions)]
    else:
        lines += ["", "## Clarifications needed", "None — the brief was complete."]
    return "\n".join(lines) + "\n"


def apply_overrides(ex: Extraction, overrides: dict | None) -> Extraction:
    """Explicit fields always win over extraction."""
    if not overrides:
        return ex
    if overrides.get("name"):
        ex.name = str(overrides["name"]).strip()
    if overrides.get("business_type"):
        new_type = str(overrides["business_type"]).strip().lower()
        if new_type != ex.business_type:
            ex.business_type = new_type
            # If no real services were extracted (the list is a starter
            # list for the old type, or empty), re-derive the starter
            # list for the overridden type. An explicit services
            # override in the same call is applied below and wins.
            if (ex.services_defaulted or not ex.services) and not overrides.get("services"):
                defaults = list(DEFAULT_SERVICES.get(new_type, []))
                ex.services = defaults
                ex.services_defaulted = bool(defaults)
                ex.services_partial = False
    if overrides.get("city"):
        ex.city = str(overrides["city"]).strip()
    if overrides.get("hours"):
        ex.hours = str(overrides["hours"]).strip()
    if overrides.get("language"):
        ex.language = str(overrides["language"]).strip().lower()
    if overrides.get("services"):
        services = overrides["services"]
        if isinstance(services, str):
            services = [s.strip() for s in services.split(",") if s.strip()]
        ex.services = [str(s) for s in services]
        ex.services_defaulted = False
    if overrides.get("phone"):
        ex.phone_raw = str(overrides["phone"])
        normalised = normalize_phone(overrides["phone"])
        if normalised:
            ex.phone = normalised
            ex.phone_invalid = False
        else:
            ex.phone = ""
            ex.phone_invalid = True
    return ex


def generate_kit(transcript: str, out_dir: str, overrides: dict | None = None,
                 extractor=None) -> dict:
    """Generate the full kit. Returns a result dict (see PLAN.md contract).

    Raises ValueError('empty_transcript') for an empty/whitespace transcript.
    """
    if not transcript or not transcript.strip():
        raise ValueError("empty_transcript")
    ex = (extractor or RuleBasedExtractor()).extract(transcript)
    ex = apply_overrides(ex, overrides)
    questions = clarification_questions(ex)

    os.makedirs(os.path.join(out_dir, "website"), exist_ok=True)
    files = {
        "business_json": os.path.join(out_dir, "business.json"),
        "website": os.path.join(out_dir, "website", "index.html"),
        "queue_json": os.path.join(out_dir, "queue.json"),
        "queue_html": os.path.join(out_dir, "queue.html"),
        "summary": os.path.join(out_dir, "summary.md"),
    }
    with open(files["business_json"], "w") as f:
        json.dump(build_business_config(ex), f, indent=2, ensure_ascii=False)
    with open(files["website"], "w") as f:
        f.write(build_website_html(ex))
    with open(files["queue_json"], "w") as f:
        json.dump(build_queue_config(ex), f, indent=2, ensure_ascii=False)
    with open(files["queue_html"], "w") as f:
        f.write(build_queue_html(ex))
    with open(files["summary"], "w") as f:
        f.write(build_summary_md(ex, files, questions))

    return {
        "ok": True,
        "business": {
            "name": ex.name,
            "business_type": ex.business_type,
            "services": list(ex.services),
            "city": ex.city,
            "phone": ex.phone,
            "hours": ex.hours,
            "language": ex.language,
        },
        "files": files,
        "missing": ex.missing,
        "flags": (["invalid_phone"] if ex.phone_invalid else [])
        + (["services_defaulted"] if ex.services_defaulted else [])
        + (["services_partial"] if getattr(ex, "services_partial", False) else []),
        "clarifications": questions,
    }
