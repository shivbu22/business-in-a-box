"""CLI: python -m business_in_a_box generate --transcript "..." --out out/"""
from __future__ import annotations

import argparse
import json
import sys

from .generate import generate_kit


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="business_in_a_box")
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate", help="Generate a business kit from a transcript")
    gen.add_argument("--transcript", default="", help="Transcript text of the voice note")
    gen.add_argument("--transcript-file", default="",
                     help="Read the transcript from this file instead")
    gen.add_argument("--out", required=True, help="Output directory for the kit")
    gen.add_argument("--name", default="")
    gen.add_argument("--type", dest="business_type", default="")
    gen.add_argument("--phone", default="")
    gen.add_argument("--city", default="")
    gen.add_argument("--hours", default="")
    gen.add_argument("--services", default="", help="Comma-separated services")
    args = parser.parse_args(argv)

    transcript = args.transcript
    if args.transcript_file:
        with open(args.transcript_file) as f:
            transcript = f.read()

    overrides = {
        k: v for k, v in {
            "name": args.name,
            "business_type": args.business_type,
            "phone": args.phone,
            "city": args.city,
            "hours": args.hours,
            "services": args.services,
        }.items() if v
    }
    try:
        result = generate_kit(transcript, args.out, overrides=overrides or None)
    except ValueError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
