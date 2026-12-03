"""Claude tasks that use structured output and no Flashpoint calls (so they are free of USDC).

* ``draft_story``   one text box -> a story (title, towns, facts, open questions)
* ``reality_check`` synthetic panel vs. real responses vs. public data, as a table
* ``translate``     the resident questionnaire into Spanish
"""

from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel

from .agent import FALLBACK_BETA, FlashBriefAgent, Questionnaire
from .config import newsroom


# ----------------------------------------------------------------- story intake

class StoryDraft(BaseModel):
    title: str
    location: str
    summary: str
    towns: list[str]
    known_facts: list[str]
    open_questions: list[str]
    organizations: list[str]


def draft_story(agent: FlashBriefAgent, text: str) -> StoryDraft:
    towns = newsroom().get("towns", [])
    prompt = (
        f"A reporter at {newsroom()['name']} pasted this (a story, notes or a one-line idea):\n\n"
        f"<input>\n{text}\n</input>\n\n"
        "Turn it into a story record for audience research.\n"
        "- `title`: short and specific.\n"
        f"- `towns`: only towns from this list that the story affects (1 to 4, most affected first): "
        f"{', '.join(towns)}.\n"
        "- `location`: one line, county and state.\n"
        "- `summary`: 2 to 4 sentences, only what the input says.\n"
        "- `known_facts`: only facts stated in the input.\n"
        "- `open_questions`: what residents could help answer (3 to 5).\n"
        "- `organizations`: organizations named in the input, or an empty list.\n"
        "Never invent facts, quotes or numbers."
    )
    r = agent.client.beta.messages.parse(
        max_tokens=8000, betas=[FALLBACK_BETA], messages=[{"role": "user", "content": prompt}],
        output_format=StoryDraft, **agent._common_params(effort="low"))
    if r.parsed_output is None:
        raise RuntimeError(f"Could not read the story (stop_reason={r.stop_reason}).")
    d = r.parsed_output
    d.towns = [t for t in d.towns if t in towns] or ["Pittsfield"]
    return d


# ----------------------------------------------------------------- reality check

class CheckRow(BaseModel):
    topic: str
    synthetic_panel: str      # what the synthetic panel showed, with numbers, or "no data"
    real_responses: str       # what real residents said, with numbers, or "no data"
    public_data: str          # what public data says, with the source, or "no data"
    verdict: Literal["agrees", "differs", "not enough data"]
    note: str                 # one short sentence a reporter can act on


class ChartData(BaseModel):
    title: str
    categories: list[str]
    synthetic_pct: list[float]   # same length as categories; percent of synthetic respondents
    real_pct: list[float]        # same length as categories; percent of real respondents


class RealityCheck(BaseModel):
    rows: list[CheckRow]
    charts: list[ChartData]   # 2 to 3 choice questions both sources answered
    takeaway: str             # 2 to 3 sentences: how far to trust the synthetic panel for this story


def reality_check(agent: FlashBriefAgent, story: dict[str, Any], synthetic: dict[str, Any],
                  real_summary: dict[str, Any], facts_text: str) -> RealityCheck:
    prompt = (
        "You are checking an AI-generated synthetic panel against real residents and public data, "
        "for a newsroom story.\n\n"
        f"<story>\n{json.dumps(story, default=str)[:3000]}\n</story>\n\n"
        f"<synthetic_panel_summary note=\"AI personas, not real people\">\n{synthetic.get('summary', '')}\n"
        "</synthetic_panel_summary>\n\n"
        f"<real_responses>\n{json.dumps(real_summary, ensure_ascii=False)}\n</real_responses>\n\n"
        f"<public_data>\n{facts_text}\n</public_data>\n\n"
        "Build a comparison table with 4 to 8 rows, one per topic that at least two of the three "
        "sources can speak to (for example how homes are heated, income, share who cut back, "
        "awareness of assistance, town mix). Rules:\n"
        "- Use only numbers that appear above; never invent or estimate. Write \"no data\" where a "
        "source is silent.\n"
        "- Real responses are a small self-selected sample (and may be marked as fictional demo data: "
        "say so in the note if so). Do not call any of it a poll.\n"
        "- verdict: agrees, differs, or not enough data. A gap of more than about 10 percentage "
        "points is a difference.\n"
        "- If the synthetic panel's town mix is heavily skewed to one town, say it is not "
        "representative of the county.\n"
        "- `charts`: 2 to 3 choice questions that BOTH the synthetic panel and the real responses "
        "answered. Percentages must be computed from the counts above (round to 1 decimal), the "
        "categories must be the exact answer options, and all three lists must have equal length.\n"
        "- `takeaway`: how much to trust the synthetic panel on this story, and what to do about it."
    )
    r = agent.client.beta.messages.parse(
        max_tokens=16000, betas=[FALLBACK_BETA], messages=[{"role": "user", "content": prompt}],
        output_format=RealityCheck, **agent._common_params(effort="medium"))
    if r.parsed_output is None:
        raise RuntimeError(f"Reality check failed (stop_reason={r.stop_reason}).")
    return r.parsed_output


# ----------------------------------------------------------------- translation

def translate(agent: FlashBriefAgent, q: dict[str, Any], language: str = "Spanish") -> Questionnaire:
    prompt = (
        f"Translate this resident questionnaire into plain, friendly {language} for readers in "
        "western Massachusetts. Keep the same number of questions, in the same order, with the same "
        "`id`, `kind` and `required`, and the same number of `options` in the same order. "
        "Do not translate town names.\n\n" + json.dumps(q, ensure_ascii=False))
    r = agent.client.beta.messages.parse(
        max_tokens=16000, betas=[FALLBACK_BETA], messages=[{"role": "user", "content": prompt}],
        output_format=Questionnaire, **agent._common_params(effort="low"))
    if r.parsed_output is None:
        raise RuntimeError(f"Translation failed (stop_reason={r.stop_reason}).")
    t = r.parsed_output
    if len(t.questions) != len(q["questions"]) or any(
            len(a.options) != len(b["options"]) for a, b in zip(t.questions, q["questions"])):
        raise RuntimeError("Translation changed the question or option count; try again.")
    return t
