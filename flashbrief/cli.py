"""Command-line interface.

    python -m flashbrief.cli brief profiles/example_org.yaml -o brief.md
    python -m flashbrief.cli ask "Which ransomware groups hit US colleges this month?"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

from .agent import FlashBriefAgent


def _printer(verbose: bool):
    def on_event(kind: str, payload: str) -> None:
        if kind == "text":
            sys.stdout.write(payload)
            sys.stdout.flush()
        elif kind == "tool":
            print(f"\n  → Flashpoint: {payload}", file=sys.stderr)
        elif kind == "status":
            print(f"[{payload}]", file=sys.stderr)
        elif kind == "thinking" and verbose:
            sys.stderr.write(payload)
    return on_event


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="flashbrief", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-v", "--verbose", action="store_true", help="show Claude's thinking summary")
    sub = parser.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("brief", help="generate a threat brief from an org profile (YAML)")
    b.add_argument("profile", type=Path)
    b.add_argument("--days", type=int, default=30, help="lookback window for activity (default 30)")
    b.add_argument("-o", "--output", type=Path, help="write the Markdown brief to this file")

    a = sub.add_parser("ask", help="ask a free-form threat-intel question")
    a.add_argument("question")

    args = parser.parse_args(argv)
    agent = FlashBriefAgent()
    on_event = _printer(args.verbose)

    if args.cmd == "brief":
        profile = yaml.safe_load(args.profile.read_text())
        result = agent.brief(profile, lookback_days=args.days, on_event=on_event)
        if args.output:
            args.output.write_text(result.text + "\n")
            print(f"\n\nSaved brief to {args.output}", file=sys.stderr)
    else:
        result = agent.ask(args.question, on_event=on_event)

    print(f"\n\n[{len(result.tool_calls)} Flashpoint tool calls · model {result.model} · "
          f"stop: {result.stop_reason}]", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
