<h1 align="center">Business-in-a-Box</h1>

<p align="center"><b>One WhatsApp voice note in — a ready business kit out. A small business owner describes their shop in Hindi, Hinglish or English; this pipeline turns the transcript into a website, a token-queue system, and a voice-receptionist config.</b></p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/tests-35%20passing-brightgreen" alt="35 tests passing">
  <img src="https://img.shields.io/badge/languages-Hindi%20·%20Hinglish%20·%20English-blue" alt="Hindi, Hinglish, English">
  <img src="https://img.shields.io/badge/mode-deterministic%20·%20offline-blue" alt="Deterministic and offline">
  <img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="MIT License">
</p>

<p align="center"><img src="docs/dashboard.png" alt="Business-in-a-Box dashboard" width="720"></p>

## Overview

A small business owner records a WhatsApp voice note about their business. Once that note is transcribed (speech-to-text happens elsewhere), this pipeline turns the transcript — **Hindi, Hinglish or English** — into a complete starter kit. Everything is deterministic and offline: rule-based extraction, no LLM calls, no cloud, so the same note always produces the same kit.

## What It Generates

| Output | What it is |
|---|---|
| `business.json` | Config for the [AI Voice Receptionist](https://github.com/shivbu22/ai-voice-receptionist), in its exact schema — drop it in and the receptionist answers for this business |
| `website/index.html` | A single-page website with the business's real name, services, city, phone and hours; each business type (clinic / salon / gym / kirana / restaurant / other) gets its own palette and layout accent |
| `queue.json` + `queue.html` | A ScanQ-style token queue: services become token categories (`A-001`, `B-001`, …) on a self-contained page a customer can open |
| `summary.md` | What was generated, what was extracted, and what is still missing |

## By the Numbers

| Metric | Value |
|---|---|
| Automated tests | **35 passing** |
| Input languages | 3 (Hindi, Hinglish, English) |
| Kit outputs | 4 (receptionist config, website, queue, summary) |
| LLM / cloud calls | 0 — deterministic, offline |
| Business types with tailored websites | 6 (clinic, salon, gym, kirana, restaurant, other) |

## Quickstart

```bash
python -m business_in_a_box generate \
  --transcript "Meri kirana dukaan ka naam Gupta General Store hai, ye Delhi mein hai. Hum groceries, dairy aur snacks bechte hain. Mera number +91 99999 99999 hai." \
  --out out/gupta-general-store

python -m pytest tests/ -q   # 35 tests
```

## How It Works

```
WhatsApp voice note ──► transcript ──► extract (name, services, city, phone, hours)
                                            │
              ┌─────────────────────────────┼─────────────────────────────┐
              ▼                             ▼                             ▼
       business.json                 website/index.html           queue.json + queue.html
   (receptionist config)          (per-type palette/layout)        (token categories)
                                            │
                                            ▼
                                        summary.md
```

Extraction (`business_in_a_box/extract.py`) is rule-based and language-aware across Hindi, Hinglish and English; phone numbers are normalised to Indian format (`business_in_a_box/phone.py`); generation (`generate.py`) renders the kit.

## Tech Stack

| Layer | Technology |
|---|---|
| Language | Python (deterministic, offline) |
| Extraction | Rule-based, trilingual (Hindi / Hinglish / English) |
| Outputs | JSON config, single-file HTML website + queue |
| Tests | pytest (35) |

## Project Structure

```
business_in_a_box/
  extract.py    Trilingual field extraction from transcripts
  generate.py   Kit generation (website, queue, config, summary)
  phone.py      Indian phone normalisation
  cli.py / api.py
tests/          pytest suite (35 tests)
web/            Dashboard
docs/           Dashboard screenshot
```

## Status

Working and fully offline, with 35 tests passing. It is the front door of a small-business stack: the kit it generates plugs straight into the AI Voice Receptionist and a ScanQ-style queue. See `TESTING.md` for the verification checklist.

## License

MIT — see [LICENSE](LICENSE).
