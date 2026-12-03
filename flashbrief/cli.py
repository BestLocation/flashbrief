"""Command-line interface.

    python -m flashbrief.cli new examples/berkshire_school_outage.yaml
    python -m flashbrief.cli investigate <slug>
    python -m flashbrief.cli questionnaire <slug>
    python -m flashbrief.cli import-responses <slug> responses.csv
    python -m flashbrief.cli brief <slug>
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

from .agent import FlashBriefAgent
from .store import Story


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


def _story(slug: str) -> Story:
    story = Story(slug)
    if not (story.dir / "story.yaml").exists():
        raise SystemExit(f"No story '{slug}'. Existing: {', '.join(s.slug for s in Story.all()) or 'none'}")
    return story


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="flashbrief", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-v", "--verbose", action="store_true", help="show Claude's thinking summary")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="list stories")
    p = sub.add_parser("new", help="create a story from a YAML file")
    p.add_argument("file", type=Path)
    for name, help_ in [("investigate", "query Flashpoint about the incident"),
                        ("questionnaire", "draft a resident questionnaire"),
                        ("brief", "write the reporter's brief")]:
        sub.add_parser(name, help=help_).add_argument("slug")
    p = sub.add_parser("pulse", help="Census demographics + synthetic panel via Flashpoint AI (paid, capped)")
    p.add_argument("slug")
    p.add_argument("--towns", default=None,
                   help="comma-separated towns to pull Census data for (default: the story's towns)")
    p.add_argument("--respondents", type=int, default=20)
    p = sub.add_parser("import-responses", help="import resident responses from a CSV export")
    p.add_argument("slug")
    p.add_argument("csv", type=Path)

    args = parser.parse_args(argv)
    on_event = _printer(args.verbose)

    if args.cmd == "list":
        for s in Story.all():
            print(f"{s.slug:50} {len(s.responses()):4} responses  intel={'yes' if s.intel() else 'no'}")
        return 0

    if args.cmd == "new":
        story = Story.create(yaml.safe_load(args.file.read_text()))
        print(f"Created story '{story.slug}' in {story.dir}")
        return 0

    story = _story(args.slug)

    if args.cmd == "import-responses":
        n = story.import_csv(args.csv.read_text())
        print(f"Imported {n} responses ({len(story.responses())} total).")
        return 0

    if args.cmd == "pulse":
        from . import fpai
        q = story.questionnaire()
        if not q:
            raise SystemExit("Run `questionnaire` first so there is a survey to build.")
        result = fpai.synthetic_pulse(story.details(), q, [t.strip() for t in (args.towns.split(",") if args.towns else
                                                   story.details().get("towns") or ["Pittsfield"])],
                                      args.respondents, log=lambda m: print(f"[{m}]", file=sys.stderr))
        story.save_synthetic(result)
        print(result["summary"])
        print(f"\n[synthetic panel saved; Flashpoint AI spend ${fpai.LEDGER.spent_usd:.2f}]", file=sys.stderr)
        return 0

    agent = FlashBriefAgent()
    if args.cmd == "investigate":
        result = agent.investigate(story.details(), on_event=on_event)
        story.save_intel(result.text)
        print(f"\n\n[{len(result.tool_calls)} Flashpoint tool calls · saved {story.dir / 'intel.md'}]",
              file=sys.stderr)
    elif args.cmd == "questionnaire":
        q = agent.questionnaire(story.details())
        story.save_questionnaire(q.model_dump())
        print(f"# {q.title}\n\n{q.intro}\n")
        for i, question in enumerate(q.questions, 1):
            opts = f"  [{' / '.join(question.options)}]" if question.options else ""
            print(f"{i}. {question.text}{opts}")
    elif args.cmd == "brief":
        result = agent.brief(story.details(), story.intel(), story.responses_for_claude(), on_event=on_event,
                             synthetic=story.synthetic())
        story.save_brief(result.text)
        print(f"\n\n[saved {story.dir / 'brief.md'}]", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
