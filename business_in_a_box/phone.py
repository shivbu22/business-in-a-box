"""Indian phone-number normalisation.

Mirrors ``normalize_phone`` in the AI Voice Receptionist v2
(``~/workspace/pixalified-voice-agent/server.py``) exactly, so a number that
is valid here is valid there:

- strip all non-digits (spaces, ``+``, dashes are ignored),
- 12 digits starting with ``91`` -> drop the ``91`` country code,
- 11 digits starting with ``0`` -> drop the trunk ``0``,
- valid only if exactly 10 digits remain.
"""
from __future__ import annotations

import re

# Devanagari digits, as they appear in Hindi transcripts (०१२३४५६७८९).
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def normalize_phone(raw) -> str | None:
    """Normalise an Indian mobile number to 10 digits, or None if invalid."""
    if raw is None:
        return None
    text = str(raw).translate(_DEVANAGARI_DIGITS)
    digits = re.sub(r"\D", "", text)
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10:
        return digits
    return None


def find_phone_candidates(text: str) -> list[str]:
    """Return raw digit-run candidates from a transcript, longest first.

    A candidate is a run of digits (Latin or Devanagari), spaces, ``+`` and
    dashes that contains at least 7 digits — short runs (prices, times,
    counts) are ignored here and rejected by :func:`normalize_phone` anyway.
    """
    if not text:
        return []
    candidates = []
    for match in re.finditer(r"\+?[\d०-९][\d०-९\s\-]{5,}\d", text):
        raw = match.group(0).strip()
        digit_count = len(re.sub(r"\D", "", raw.translate(_DEVANAGARI_DIGITS)))
        if digit_count >= 7:
            candidates.append(raw)
    candidates.sort(key=lambda c: len(re.sub(r"\D", "", c)), reverse=True)
    return candidates
