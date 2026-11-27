# Business-in-a-Box — Plan

## What this is
Turn ONE business brief — the text transcript of a WhatsApp voice note, in
Hindi, Hinglish or English — into a ready business kit: a receptionist config,
a website, and a token-queue page. Deterministic and offline: rule-based
extraction + templates, no live LLM, no network, no API keys.

## Examination — what it must plug into (checked 2026-11-28)

### AI Voice Receptionist v2 — `~/workspace/pixalified-voice-agent/`
- Config file `business.json`, loaded by `load_business_config()` in
  `server.py`, merged over defaults. **Exact schema (6 keys, no more, no less):**
  `name` (str), `tagline` (str), `services` (list[str]), `hours` (str),
  `language` (str, e.g. `"en"`/`"hi"`), `owner_phone` (str, `""` if unknown).
- `build_system_prompt()` reads exactly those keys — an output `business.json`
  with these keys drops straight in as `$BUSINESS_CONFIG`.
- Phone rule in `normalize_phone()` (server.py): strip all non-digits;
  12 digits starting `91` → drop `91`; 11 digits starting `0` → drop `0`;
  valid only if exactly 10 digits remain. **This project reuses those exact
  rules** (`business_in_a_box/phone.py` mirrors them).

### ScanQ — per-business queue apps
- ScanQ runs one app per business: a customer page where the customer picks a
  service/category and takes a token, and an owner view of the queue.
- This project does not depend on ScanQ's Supabase backend; it emits the same
  *shape* of thing, standalone: `queue.json` (business + service categories as
  token categories) and `queue.html` (a self-contained token page a customer
  can use, tokens kept in the browser). It is a starter queue, honestly
  labelled as such — not a ScanQ deployment.

## Gaps in the naive approach (why this needs care)
1. Transcripts are messy: mixed scripts (Devanagari + Latin in one sentence),
   spoken phone numbers with spaces (`+91 99999 99999`), hours spoken three
   different ways (English AM/PM, Hinglish "subah 8 baje se", Hindi "सुबह 10 बजे").
2. Critical fields are often missing. Crashing helps nobody — generation must
   still run and return **clarification questions** for what is missing.
3. An invalid phone must be **flagged**, never silently written into
   `business.json` (a wrong owner number in a live receptionist is worse than
   an empty one).
4. Generated websites must not look like one template with the name swapped:
   each business type gets its own palette and layout accent, and all copy
   comes from the extracted facts — no lorem ipsum, no invented prices/offers.

## Scope (v1, this build)
**In:** extraction (name, type, services, city, phone, hours) from
Hindi/Hinglish/English text; explicit-field overrides; 4 outputs
(`business.json`, `website/index.html`, `queue.json` + `queue.html`,
`summary.md`); clarification-question behaviour; Python package + CLI
(`python -m business_in_a_box generate ...`); FastAPI app
(`POST /api/generate`, `GET /api/health`); offline pytest suite.
**Out:** speech-to-text itself (input is a transcript), live LLM extraction
(an `Extractor` interface is defined; only the rule-based one ships),
real ScanQ/Supabase wiring, hosting/deployment, payments, Hindi website copy
(the site is generated in English from the extracted facts; the receptionist
config keeps the detected language).

## Design
- `phone.py` — stdlib only, mirrors the receptionist's `normalize_phone`.
- `extract.py` — stdlib only. Keyword vocabularies per business type
  (clinic/salon/gym/kirana/restaurant/other) in English, transliterated Hindi
  and Devanagari; name patterns for "called X", "naam X hai", "नाम X है";
  city dictionary (EN + Devanagari); three hour formats; service vocabulary
  per type with per-type defaults when none are stated (flagged in summary).
- `generate.py` — stdlib only. Builds the 4 outputs; per-type themes
  (palette + layout accent); HTML-escapes every interpolated fact.
- `cli.py` / `__main__.py` — argparse CLI, structured JSON result on stdout,
  structured error + exit code 2 for an empty transcript.
- `api.py` — thin FastAPI wrapper over the same core; 400 on empty transcript.
- Core (`phone`, `extract`, `generate`) imports **stdlib only**; FastAPI is
  only needed for `api.py`.

## Behaviour contract
| Case | Behaviour |
|---|---|
| Empty/whitespace transcript | Structured error (`empty_transcript`), CLI exit 2, API 400 |
| Missing name / type / phone | Generation still runs; result + `summary.md` list clarification questions |
| Invalid phone | `owner_phone` left `""` in business.json, `invalid_phone` flag + clarification question |
| No services stated | Per-type default services used, flagged in summary as "confirm these" |
| Explicit field given | Always wins over extraction |
