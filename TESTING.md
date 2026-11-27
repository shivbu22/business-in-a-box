# Testing — error cases and test cases

Run: `venv/bin/python -m pytest tests/ -q` (all offline, no network, no LLM).

## Automated (pytest, `tests/test_business_in_a_box.py`)

### Extraction
- [x] Hindi (Devanagari) sample: name, type=salon, city, phone, hours, services extracted
- [x] Hinglish sample: name, type=kirana, city, +91 spaced phone normalised, spoken hours extracted
- [x] English sample: name, type=clinic, 0-prefixed phone normalised, AM/PM hours extracted
- [x] Gym sample and restaurant sample extraction (type + name)
- [x] Language detection: Devanagari → `hi`, Hinglish → `hi`, English → `en`
- [x] Phone rules mirror the receptionist: `+91` spaced, trunk `0`, plain 10-digit all normalise; 9-digit/short runs invalid
- [x] Devanagari-digit phone normalises

### Generation
- [x] Every business type (clinic, salon, gym, kirana, restaurant, other) generates all outputs: `business.json`, `website/index.html`, `queue.json`, `queue.html`, `summary.md`
- [x] `business.json` has exactly the receptionist v2 schema keys: name, tagline, services, hours, language, owner_phone
- [x] Website and queue pages contain the business's real name and services; no lorem ipsum anywhere
- [x] Each type's website uses a different accent colour (distinct look per type)
- [x] queue.json categories match the services, with token prefixes
- [x] HTML in a business name is escaped in generated pages

### Error / missing-field behaviour
- [x] Empty transcript → `ValueError("empty_transcript")` from core
- [x] Empty transcript via CLI → exit code 2 + structured JSON error on stderr
- [x] Empty transcript via API → HTTP 400 structured error
- [x] Missing name/type/phone → generation still runs; `missing` + `clarifications` list the questions; summary.md lists them
- [x] Invalid phone → flagged (`invalid_phone`), `owner_phone` is `""` in business.json (not silently saved), clarification question present
- [x] No services stated → per-type starter services used + `services_defaulted` flag
- [x] Explicit overrides win over extraction (name, phone, city)

### End-to-end
- [x] CLI run (`python -m business_in_a_box generate ...`) on the English sample produces all files on disk and prints the result JSON
- [x] API `GET /api/health` and `POST /api/generate` happy path

## Not automated (and why)
- **Real WhatsApp voice-note audio → transcript**: speech-to-text is out of scope by design; input here is transcript text. The receptionist's Whisper stack covers audio.
- **Browser rendering of queue.html token clicks**: the page logic is ~20 lines of vanilla JS kept in localStorage; verified by reading + the HTML is asserted to contain the token script, but no browser harness is included to keep the suite stdlib/offline. Manual check: open `queue.html`, click a service, a token like `A-001` appears; reload and click again → `A-002`.
- **Extraction quality on arbitrary real-world transcripts**: rule-based extraction is heuristic. The suite pins the documented sample shapes; wild transcripts may miss names/hours — by design those become clarification questions instead of wrong data.
