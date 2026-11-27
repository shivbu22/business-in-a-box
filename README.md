# Business-in-a-Box

One business brief in — a ready business kit out.

A small business owner records a WhatsApp voice note about their business.
Once that note is transcribed (speech-to-text happens elsewhere), this
pipeline turns the transcript — Hindi, Hinglish or English — into:

| Output | What it is |
|---|---|
| `business.json` | Config for the **AI Voice Receptionist v2**, in its exact schema — drop it in and Maya answers for this business |
| `website/index.html` | A single-page website with the business's real name, services, city, phone and hours; each business type (clinic / salon / gym / kirana / restaurant / other) gets its own palette and layout accent |
| `queue.json` + `queue.html` | A **ScanQ-style token queue**: services become token categories (`A-001`, `B-001`, …) on a self-contained page a customer can open |
| `summary.md` | What was generated, what was extracted, and what is still missing |

Everything is deterministic and offline: rule-based extraction + templates.
No LLM, no network, no API keys. The core package uses **Python stdlib only**.

## How it plugs into the stack

- **Receptionist**: `business.json` uses exactly the receptionist v2 keys
  (`name`, `tagline`, `services`, `hours`, `language`, `owner_phone`) and the
  same phone-normalisation rules (strip `+91`/`0`, must be 10 digits), so
  `BUSINESS_CONFIG=<out>/business.json` just works.
- **ScanQ**: `queue.json` mirrors ScanQ's per-business shape — one business,
  service categories, token counters — and `queue.html` is a standalone
  starter queue (tokens in the browser's localStorage). It is not wired to
  ScanQ's Supabase backend; see Limits.

## Run it

```bash
python -m business_in_a_box generate \
  --transcript "Meri kirana dukaan ka naam Gupta General Store hai, ye Delhi mein hai. Hum groceries, dairy aur snacks bechte hain. Mera number +91 99999 99999 hai." \
  --out out/gupta-general-store
```

Optional explicit fields always win over extraction:
`--name`, `--type`, `--phone`, `--city`, `--hours`, `--services "a,b,c"`.
Or read the transcript from a file with `--transcript-file`.

API:

```bash
pip install -r requirements.txt
uvicorn business_in_a_box.api:app --port 8790
# POST /api/generate {"transcript": "...", "out": "out/x"}
# GET  /api/health
```

Tests (offline): `venv/bin/python -m pytest tests/ -q` — see `TESTING.md`.

## Dashboard

The API serves a generator studio at `GET /` (`web/dashboard.html`, one
static file, no build step). Start the API and open
`http://localhost:8790/`:

```bash
uvicorn business_in_a_box.api:app --port 8790
```

Paste a voice-note transcript (a Hinglish kirana sample is pre-filled so the
first click works), optionally override name / type / city / phone, and press
**Generate kit**. The page shows the extracted facts, a summary of the
`business.json` receptionist config, the generated file paths, and any
clarification questions the brief left open — missing details are listed,
never invented.

![Business-in-a-Box dashboard after generating the sample kirana kit](docs/dashboard.png)

## Behaviour on imperfect briefs

- **Empty transcript** → structured error (`empty_transcript`; CLI exit 2, API 400).
- **Missing name / type / phone** → the kit is still generated, and the
  result + `summary.md` list plain clarification questions to ask the owner.
- **Invalid phone** → flagged as `invalid_phone` and **not** written into
  `business.json` (an empty owner number beats a wrong one).
- **No services stated** → a starter list for the business type is used and
  flagged `services_defaulted` so the owner confirms it.

## Honest limits

- Extraction is rule-based heuristics (keyword vocabularies + name/hours
  patterns in English, transliterated Hindi and Devanagari). It will miss
  unusual phrasings — those become clarification questions, not invented data.
- Nothing here invents prices, offers or reviews; website copy comes only
  from the extracted facts.
- The website is generated in English even for Hindi briefs (the
  receptionist config keeps the detected language, `hi`/`en`).
- The queue page is a starter: tokens live in one browser. A shared,
  multi-device live queue needs the real ScanQ backend.
- An `Extractor` interface is defined in `extract.py` so an LLM-backed
  extractor can be added later; only the rule-based one ships.
