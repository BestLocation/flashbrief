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
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent / "stories"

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
        return yaml.safe_load((self.dir / "story.yaml").read_text())

    def save_details(self, details: dict[str, Any]) -> None:
        (self.dir / "story.yaml").write_text(yaml.safe_dump(details, sort_keys=False, allow_unicode=True))

    # ------------------------------------------------------------ text artifacts
    def _read(self, name: str) -> str | None:
        p = self.dir / name
        return p.read_text() if p.exists() else None

    def intel(self) -> str | None:
        return self._read("intel.md")

    def save_intel(self, text: str) -> None:
        (self.dir / "intel.md").write_text(text + "\n")

    def brief(self) -> str | None:
        return self._read("brief.md")

    def save_brief(self, text: str) -> None:
        (self.dir / "brief.md").write_text(text + "\n")

    def synthetic(self) -> dict[str, Any] | None:
        """Flashpoint AI demographics + synthetic panel results. Never real residents."""
        raw = self._read("synthetic.json")
        return json.loads(raw) if raw else None

    def save_synthetic(self, data: dict[str, Any]) -> None:
        (self.dir / "synthetic.json").write_text(json.dumps(data, indent=2), encoding="utf-8")

    def questionnaire(self) -> dict[str, Any] | None:
        raw = self._read("questionnaire.json")
        return json.loads(raw) if raw else None

    def save_questionnaire(self, q: dict[str, Any]) -> None:
        (self.dir / "questionnaire.json").write_text(json.dumps(q, indent=2))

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
        with open(self.dir / "responses.jsonl", "a") as f:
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

    def responses_for_claude(self) -> list[dict[str, Any]]:
        """Responses with contact details removed, numbered so the reporter can trace them."""
        out = []
        for i, r in enumerate(self.responses(), start=1):
            out.append({
                "response_id": i,
                "submitted_at": r["submitted_at"],
                "willing_to_talk": bool(r.get("contact")),
                "answers": {k: v for k, v in r["answers"].items() if not _PII_KEY.search(k)},
            })
        return out
