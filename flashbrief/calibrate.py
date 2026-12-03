"""Calibrate the synthetic panel: re-weight its respondents so their mix matches a target.

The synthetic panel is often skewed (for example 75% of respondents in one town). Raking
(iterative proportional fitting) gives each synthetic respondent a weight so that the weighted
town mix matches a target, then recomputes every answer's distribution. We then measure whether
that moved the panel closer to the real responses.

Pure Python, no money and no network. Honest by construction:

* towns with no synthetic respondents cannot be fixed; they are reported and excluded,
* weights are capped, and the effective sample size (Kish) is reported, so a result that rests on
  one or two respondents is flagged instead of presented as precise.
"""

from __future__ import annotations

import csv
import io
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any

TOWN_QUESTION = "Which town do you live in?"
WEIGHT_CAP = 4.0          # no respondent counts for more than 4x an average respondent


@dataclass
class Calibration:
    n: int
    target_shares: dict[str, float]            # shares actually used (renormalized), 0-1
    uncovered_towns: list[str]                 # target towns with no synthetic respondents
    weights: list[float]                       # one per synthetic respondent, mean 1
    effective_n: float                         # Kish effective sample size
    town_before: dict[str, float]              # percent
    town_after: dict[str, float]               # percent
    questions: list[dict[str, Any]] = field(default_factory=list)
    mae_before: float | None = None            # mean abs gap to real responses, percentage points
    mae_after: float | None = None
    warnings: list[str] = field(default_factory=list)


def _dist(rows: list[dict[str, str]], weights: list[float], question: str) -> dict[str, float]:
    """Weighted percent distribution of one question's answers."""
    tot: dict[str, float] = defaultdict(float)
    denom = 0.0
    for r, w in zip(rows, weights):
        a = r.get(question)
        if a:
            tot[a] += w
            denom += w
    return {k: 100 * v / denom for k, v in tot.items()} if denom else {}


def rake_town(rows: list[dict[str, str]], target: dict[str, float], cap: float = WEIGHT_CAP,
              iters: int = 50) -> tuple[list[float], dict[str, float], list[str]]:
    """Weights (mean 1) making the weighted town mix match ``target`` for covered towns.

    With one margin, raking converges in one pass: w = target_share / observed_share. The cap is then
    applied and the weights renormalized, so a heavily under-represented town is only partly corrected.
    Returns (weights, used_target_shares, uncovered_towns).
    """
    present = Counter(r.get(TOWN_QUESTION) for r in rows if r.get(TOWN_QUESTION))
    uncovered = [t for t, s in target.items() if s > 0 and present[t] == 0]
    used = {t: s for t, s in target.items() if present[t] > 0}
    total = sum(used.values())
    if not used or not total:
        return [1.0] * len(rows), {}, uncovered
    used = {t: s / total for t, s in used.items()}
    n = len(rows)
    base = [(used.get(r.get(TOWN_QUESTION), 0.0) / (present[r.get(TOWN_QUESTION)] / n))
            if present[r.get(TOWN_QUESTION)] else 0.0 for r in rows]
    w = base
    for _ in range(iters):                      # cap, renormalize; repeat until stable
        mean = sum(w) / n
        w = [min(x / mean, cap) if x else 0.0 for x in w]
        if abs(sum(w) / n - 1) < 1e-9 and max(w) <= cap + 1e-9:
            break
    mean = sum(w) / n
    return [x / mean for x in w], used, uncovered


def effective_n(weights: list[float]) -> float:
    s, s2 = sum(weights), sum(w * w for w in weights)
    return (s * s / s2) if s2 else 0.0


def calibrate(rows: list[dict[str, str]], target: dict[str, float],
              real_dists: dict[str, dict[str, float]] | None = None,
              choice_questions: list[str] | None = None) -> Calibration:
    """Rake ``rows`` (one dict per synthetic respondent, keyed by question text) to ``target`` towns.

    ``real_dists`` maps question -> {answer: percent} from the real responses, used to score the result.
    """
    n = len(rows)
    w, used, uncovered = rake_town(rows, target)
    uniform = [1.0] * n
    cal = Calibration(n=n, target_shares=used, uncovered_towns=uncovered, weights=w,
                      effective_n=effective_n(w),
                      town_before=_dist(rows, uniform, TOWN_QUESTION),
                      town_after=_dist(rows, w, TOWN_QUESTION))
    if uncovered:
        cal.warnings.append("No synthetic respondents live in: " + ", ".join(uncovered)
                            + ". Calibration cannot add them; their share was dropped from the target.")
    if cal.effective_n < 0.6 * n:
        cal.warnings.append(f"Heavy weighting: {n} respondents act like only {cal.effective_n:.1f}. "
                            "Treat the calibrated numbers as rough.")
    if max(w, default=0) >= WEIGHT_CAP - 1e-6:
        cal.warnings.append(f"Some respondents hit the {WEIGHT_CAP:.0f}x weight cap, so the town mix "
                            "is only partly corrected.")

    qs = choice_questions or [q for q in (rows[0] if rows else {}) if q != TOWN_QUESTION]
    gaps_b, gaps_a = [], []
    for q in qs:
        before, after = _dist(rows, uniform, q), _dist(rows, w, q)
        if not before:
            continue
        real = (real_dists or {}).get(q)
        row: dict[str, Any] = {"question": q, "before": before, "after": after, "real": real}
        if real:
            cats = set(before) | set(real)
            row["gap_before"] = sum(abs(before.get(c, 0) - real.get(c, 0)) for c in cats) / len(cats)
            row["gap_after"] = sum(abs(after.get(c, 0) - real.get(c, 0)) for c in cats) / len(cats)
            gaps_b.append(row["gap_before"])
            gaps_a.append(row["gap_after"])
        cal.questions.append(row)
    if gaps_b:
        cal.mae_before, cal.mae_after = sum(gaps_b) / len(gaps_b), sum(gaps_a) / len(gaps_a)
    return cal


# ----------------------------------------------------------------- inputs

def real_dists_from_summary(real_summary: dict[str, Any]) -> dict[str, dict[str, float]]:
    """Percent distributions of the real responses' choice questions."""
    out = {}
    for q, counts in real_summary.get("choice_questions", {}).items():
        total = sum(counts.values())
        if total:
            out[q] = {a: 100 * c / total for a, c in counts.items()}
    return out


def target_from_counts(counts: dict[str, float]) -> dict[str, float]:
    total = sum(counts.values())
    return {k: v / total for k, v in counts.items()} if total else {}


def parse_csv_rows(text: str, questions: list[str]) -> list[dict[str, str]]:
    """Pull the respondent table out of a reply (a CSV, possibly in a code fence), keeping only
    columns that match our question text (case- and punctuation-insensitive)."""
    block = re.search(r"```(?:csv)?\n(.*?)```", text, re.S)
    body = block.group(1) if block else text
    reader = csv.DictReader(io.StringIO(body.strip()))
    norm = lambda s: re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()
    lookup = {norm(q): q for q in questions}
    rows = []
    for rec in reader:
        row = {lookup[norm(k)]: (v or "").strip() for k, v in rec.items() if norm(k) in lookup}
        if row:
            rows.append(row)
    return rows
