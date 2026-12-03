"""On-disk storage for stories: one folder per story under ./stories/<slug>/.

    story.yaml           the incident the reporter is covering
    intel.md             Flashpoint findings gathered by Claude
    questionnaire.json   resident questionnaire drafted by Claude
    responses.jsonl      resident responses (one JSON object per line)
    brief.md             latest reporter's brief
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(os.getenv("FLASHBRIEF_STORIES") or Path(__file__).resolve().parent.parent / "stories")

# Columns or fields that may identify a resident. They are stored for the reporter
# to follow up, but never sent to Claude.
_PII_WORDS = re.compile(r"\b(name|e-?mail|phone|contact|address|cell)\b", re.I)


class _PIIKey:
    """Matches short field labels like "Email (optional)", not questions like
    "Have you received suspicious emails?"."""

    @staticmethod
    def search(key: str) -> bool:
        return len(key) <= 40 and bool(_PII_WORDS.search(key))


_PII_KEY = _PIIKey()


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "story"


@dataclass
class Story:
    slug: str

    @property
    def dir(self) -> Path:
        return ROOT / self.slug

    # ------------------------------------------------------------ create / list
    @classmethod
    def create(cls, details: dict[str, Any]) -> "Story":
        story = cls(slugify(details["title"]))
        story.dir.mkdir(parents=True, exist_ok=True)
        story.save_details(details)
        return story

    @staticmethod
    def all() -> list["Story"]:
        if not ROOT.exists():
            return []
        return sorted((Story(p.name) for p in ROOT.iterdir() if (p / "story.yaml").exists()),
                      key=lambda s: s.slug)

    # ------------------------------------------------------------ details
    def details(self) -> dict[str, Any]:
        return yaml.safe_load((self.dir / "story.yaml").read_text(encoding="utf-8"))

    def save_details(self, details: dict[str, Any]) -> None:
        (self.dir / "story.yaml").write_text(yaml.safe_dump(details, sort_keys=False, allow_unicode=True), encoding="utf-8")

    # ------------------------------------------------------------ text artifacts
    def _read(self, name: str) -> str | None:
        p = self.dir / name
        return p.read_text(encoding="utf-8") if p.exists() else None

    def intel(self) -> str | None:
        return self._read("intel.md")

    def save_intel(self, text: str) -> None:
        (self.dir / "intel.md").write_text(text + "\n", encoding="utf-8")

    def brief(self) -> str | None:
        return self._read("brief.md")

    def save_brief(self, text: str) -> None:
        (self.dir / "brief.md").write_text(text + "\n", encoding="utf-8")

    def synthetic(self) -> dict[str, Any] | None:
        """Flashpoint AI demographics + synthetic panel results. Never real residents."""
        raw = self._read("synthetic.json")
        return json.loads(raw) if raw else None

    def save_synthetic(self, data: dict[str, Any]) -> None:
        (self.dir / "synthetic.json").write_text(json.dumps(data, indent=2), encoding="utf-8")

    def calibration(self) -> dict[str, Any] | None:
        raw = self._read("calibration.json")
        return json.loads(raw) if raw else None

    def save_calibration(self, data: dict[str, Any]) -> None:
        (self.dir / "calibration.json").write_text(json.dumps(data, indent=2), encoding="utf-8")

    def synthetic_rows(self) -> list[dict[str, str]] | None:
        raw = self._read("synthetic_rows.json")
        return json.loads(raw) if raw else None

    def save_synthetic_rows(self, rows: list[dict[str, str]]) -> None:
        (self.dir / "synthetic_rows.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False),
                                                      encoding="utf-8")

    def questionnaire(self, lang: str = "en") -> dict[str, Any] | None:
        raw = self._read("questionnaire.json" if lang == "en" else f"questionnaire_{lang}.json")
        return json.loads(raw) if raw else None

    def save_questionnaire_lang(self, q: dict[str, Any], lang: str) -> None:
        (self.dir / f"questionnaire_{lang}.json").write_text(json.dumps(q, indent=2, ensure_ascii=False),
                                                             encoding="utf-8")

    def reality(self) -> dict[str, Any] | None:
        raw = self._read("reality.json")
        return json.loads(raw) if raw else None

    def save_reality(self, data: dict[str, Any]) -> None:
        (self.dir / "reality.json").write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def save_questionnaire(self, q: dict[str, Any]) -> None:
        (self.dir / "questionnaire.json").write_text(json.dumps(q, indent=2), encoding="utf-8")

    # ------------------------------------------------------------ responses
    def responses(self) -> list[dict[str, Any]]:
        raw = self._read("responses.jsonl") or ""
        return [json.loads(line) for line in raw.splitlines() if line.strip()]

    def add_response(self, answers: dict[str, Any], contact: str = "", source: str = "form",
                     submitted_at: str | None = None) -> None:
        record = {
            "submitted_at": submitted_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source": source,
            "answers": answers,
            "contact": contact,  # kept for the reporter only; stripped before Claude sees it
        }
        with open(self.dir / "responses.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def import_csv(self, data: str) -> int:
        """Import responses from a CSV export (e.g. Google Forms). Returns rows imported."""
        rows = list(csv.DictReader(io.StringIO(data)))
        for row in rows:
            contact = "; ".join(v for k, v in row.items() if k and _PII_KEY.search(k) and v)
            answers = {k: v for k, v in row.items()
                       if k and not _PII_KEY.search(k) and k.lower() != "timestamp" and v}
            stamp = next((v for k, v in row.items() if k and k.strip().lower() == "timestamp" and v), None)
            self.add_response(answers, contact=contact, source="csv", submitted_at=stamp)
        return len(rows)

    def add_demo_responses(self, csv_text: str) -> int:
        """Load FICTIONAL demonstration responses, tagged so every output can say so."""
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        for row in rows:
            self.add_response({k: v for k, v in row.items() if k and v}, source="demo")
        return len(rows)

    def real_summary(self) -> dict[str, Any]:
        """Tallies of choice answers plus open-text answers, with contact details removed."""
        from collections import Counter
        rs = self.responses()
        q = self.questionnaire() or {"questions": []}
        out: dict[str, Any] = {"n": len(rs), "fictional_demo_data": bool(rs) and all(r.get("source") == "demo" for r in rs),
                               "choice_questions": {}, "open_answers": {}}
        for qu in q["questions"]:
            vals = [r["answers"].get(qu["text"]) for r in rs if r["answers"].get(qu["text"])]
            if qu["kind"] == "choice":
                out["choice_questions"][qu["text"]] = dict(Counter(vals))
            else:
                out["open_answers"][qu["text"]] = vals[:25]
        return out

    def responses_for_claude(self) -> list[dict[str, Any]]:
        """Responses with contact details removed, numbered so the reporter can trace them."""
        out = []
        for i, r in enumerate(self.responses(), start=1):
            out.append({
                "response_id": i,
                "submitted_at": r["submitted_at"],
                "willing_to_talk": bool(r.get("contact")),
                "fictional_demo_data": r.get("source") == "demo",
                "answers": {k: v for k, v in r["answers"].items() if not _PII_KEY.search(k)},
            })
        return out
