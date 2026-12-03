"""Direct, budget-capped calls to the Flashpoint AI tools FlashBrief needs.

* ``demographics``  Census data for a town.
* ``tool_survey``   builds a survey from our questionnaire (a long-running agent).
* ``panel``         runs a synthetic panel through the survey, polled until done.

Every paid call goes through ``PayingAsyncClient``, so the per-call and total USD caps
in .env always apply. Results are cached on disk so a rerun does not pay twice.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from .flashpoint_ai import MCP_URL, PayingAsyncClient, SpendLedger, SpendLimitError, wallet_login

load_dotenv()
from .store import ROOT

CACHE = ROOT / ".fpai_cache"

# One process-wide ledger, so the $ cap covers every call made while the app runs.
LEDGER = SpendLedger(budget_usd=float(os.getenv("FLASHBRIEF_BUDGET_USD", "0")))
MAX_CALL_USD = float(os.getenv("FLASHBRIEF_MAX_CALL_USD", "0"))

Log = Callable[[str], None]

# Every Flashpoint AI call this process makes (or serves from cache), for the activity panel.
CALLS: list[dict[str, Any]] = []

# Prices observed from the server's x402 quotes; used only to label cached calls.
_PRICE_HINT = {"demographics": 0.05, "tool_survey": 0.50, ("panel", "create"): 0.50,
               ("panel", "run"): 0.10, ("panel", "status"): 0.0}


def _hint(name: str, args: dict[str, Any]) -> float:
    return _PRICE_HINT.get((name, args.get("action")), _PRICE_HINT.get(name, 0.0))


def _record(name: str, args: dict[str, Any], cached: bool, usd: float, seconds: float) -> None:
    what = args.get("action") or (args.get("location") or (args.get("brief", "")[:48]))
    CALLS.append({"tool": name, "detail": str(what), "cached": cached, "usd": round(usd, 2),
                  "seconds": round(seconds, 1)})


def _text(result: Any) -> str:
    return "\n".join(getattr(c, "text", "") for c in result.content).strip()


def _cache_path(name: str, args: dict[str, Any]) -> Path:
    key = hashlib.sha256(json.dumps([name, args], sort_keys=True).encode()).hexdigest()[:24]
    return CACHE / f"{name}-{key}.json"


async def call_tool(name: str, args: dict[str, Any], log: Log = print, use_cache: bool = True,
                    timeout: float = 900) -> str:
    path = _cache_path(name, args)
    t0 = time.time()
    if use_cache and path.exists():
        log(f"{name}: cached")
        cached = json.loads(path.read_text(encoding="utf-8"))
        _record(name, args, True, cached.get("usd", _hint(name, args)), 0.0)
        return cached["text"]

    key = os.environ["FLASHPOINT_WALLET_PRIVATE_KEY"]
    _, token = wallet_login(key)
    before = LEDGER.spent_usd
    try:
        async with PayingAsyncClient(key, LEDGER, MAX_CALL_USD, headers={"Authorization": f"Bearer {token}"},
                                     timeout=timeout) as http:
            async with streamable_http_client(MCP_URL, http_client=http) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(name, args)
    except BaseExceptionGroup as eg:  # surface the real cause, e.g. the spend cap
        for e in eg.exceptions:
            if isinstance(e, SpendLimitError):
                raise e from None
        raise RuntimeError("; ".join(str(e)[:200] for e in eg.exceptions)) from None
    text = _text(result)
    if result.is_error:
        raise RuntimeError(f"Flashpoint AI {name} failed: {text[:500]}")
    log(f"{name}: ok (${LEDGER.spent_usd - before:.2f}; ${LEDGER.spent_usd:.2f} of ${LEDGER.budget_usd:.2f} used)")
    spent = LEDGER.spent_usd - before
    _record(name, args, False, spent, time.time() - t0)
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"text": text, "usd": round(spent, 2)}), encoding="utf-8")
    return text


def demographics(location: str, log: Log = print) -> str:
    return asyncio.run(call_tool("demographics", {"location": location}, log))


# ----------------------------------------------------------------- the pulse pipeline

def _find(obj: Any, key: str) -> Any:
    """First value for `key` anywhere in a nested JSON structure."""
    if isinstance(obj, dict):
        if obj.get(key):
            return obj[key]
        for v in obj.values():
            r = _find(v, key)
            if r:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find(v, key)
            if r:
                return r
    return None


def _json(text: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {}


def _questionnaire_brief(q: dict[str, Any]) -> str:
    lines = [f"Title: {q['title']}", f"Intro: {q['intro']}", "Questions, in this order:"]
    for i, x in enumerate(q["questions"], 1):
        opts = f" Options: {' | '.join(x['options'])}" if x.get("options") else " (open text)"
        lines.append(f"{i}. [{x['kind']}] {x['text']}{opts}")
    return ("Build a survey with exactly these questions. Do not recruit or pay for any "
            "respondents.\n" + "\n".join(lines))


def synthetic_pulse(story: dict[str, Any], questionnaire: dict[str, Any], towns: list[str],
                    num_respondents: int = 20, log: Log = print) -> dict[str, Any]:
    """Demographics -> survey -> synthetic panel run -> results summary. Returns a dict."""
    return asyncio.run(_pulse(story, questionnaire, towns, num_respondents, log))


async def _pulse(story, questionnaire, towns, n, log) -> dict[str, Any]:
    first_call = len(CALLS)
    state_towns = [f"{t}, Massachusetts" for t in towns]
    demo_texts = {}
    for loc in state_towns:
        log(f"Census demographics for {loc}")
        demo_texts[loc] = await call_tool("demographics", {"location": loc}, log)
    context = "\n\n".join(f"{loc}: {txt[:1500]}" for loc, txt in demo_texts.items())

    log("Building the survey")
    built = _json(await call_tool("tool_survey", {"brief": _questionnaire_brief(questionnaire)}, log))
    survey_id, conv = _find(built, "survey_id"), _find(built, "conversation_id")
    if not survey_id:
        raise RuntimeError("Flashpoint did not return a survey_id.")

    log(f"Creating a synthetic panel of {n}")
    created = _json(await call_tool("panel", {
        "action": "create", "name": f"FlashBrief: {story['title']}"[:80], "num_respondents": n,
        "research_objective": story.get("summary", story["title"]).strip(),
        "context": context[:6000]}, log))
    panel_id = _find(created, "panel_id")
    if not panel_id:
        raise RuntimeError(f"Panel create returned no panel_id: {json.dumps(created)[:300]}")

    log("Running the panel through the survey")
    run_args = {"action": "run", "panel_id": panel_id, "survey_id": survey_id}
    try:
        run = _json(await call_tool("panel", run_args, log))
    except RuntimeError as e:  # survey may need publishing first
        log(f"Run refused ({str(e)[:120]}); publishing the survey and retrying")
        await call_tool("tool_survey", {"brief": "Yes, publish as-is. Do not recruit paid respondents.",
                                        "survey_id": survey_id, "conversation_id": conv}, log, use_cache=False)
        run = _json(await call_tool("panel", run_args, log, use_cache=False))
    job_id = _find(run, "job_id")
    state = run.get("status") if not job_id else None  # small runs finish inside the call itself
    if not job_id and state != "completed":
        raise RuntimeError(f"Panel run returned no job_id: {json.dumps(run)[:300]}")

    for _ in range(40 if job_id else 0):  # about 20 minutes
        status = _json(await call_tool("panel", {"action": "status", "job_id": job_id}, log, use_cache=False))
        state = _find(status, "status")
        log(f"Panel job {state}: {_find(status, 'message') or ''}")
        if state in ("completed", "failed", "interrupted"):
            break
        await asyncio.sleep(30)
    if state != "completed":
        raise RuntimeError(f"Panel run ended as {state}.")

    log("Summarizing the synthetic responses")
    summary = _json(await call_tool("tool_survey", {
        "brief": ("Summarize the results from the synthetic panel run on this survey: respondent count, "
                  "a frequency table for each choice question, the main themes in the open-ended answers "
                  "with 3 short example quotes, and any breakdown by town. Plain Markdown. Do not recruit "
                  "or pay for respondents."),
        "survey_id": survey_id, "conversation_id": conv}, log))
    # The run reports the panel and run that actually hold the responses; use those, not the
    # id returned when the panel was created (they can differ).
    return {"survey_id": survey_id, "panel_id": _find(run, "panel_id") or panel_id, "job_id": job_id,
            "run_id": _find(run, "run_id"),
            "calls": [c for c in CALLS[first_call:] if c["detail"] != "status" or not c["cached"]],
            "demographics": demo_texts, "summary": _find(summary, "final_text") or json.dumps(summary)[:4000]}


def export_synthetic_rows(survey_id: str, panel_id: str, questions: list[str],
                          log: Log = print, run_id: str | None = None) -> list[dict[str, str]]:
    """Respondent-level synthetic answers (one dict per persona), needed for calibration.

    One paid tool_survey call (about $0.50). Cached, so it is only paid once per survey and panel.
    """
    from .calibrate import parse_csv_rows
    scope = f"panel_id={panel_id}" + (f", run_id={run_id}" if run_id else "")
    brief = (f"For survey {survey_id}, return every response from the SYNTHETIC panel run ({scope}) as a single "
             "CSV inside one code block: one row per respondent, one column per question, using exactly "
             "these question texts as the header row, in this order:\n" + "\n".join(questions) +
             "\nReturn only the code block, no analysis. Do not recruit or pay for respondents.")
    text = asyncio.run(call_tool("tool_survey", {"brief": brief, "survey_id": survey_id}, log))
    try:
        text = json.loads(text)["result"]["final_text"]
    except (json.JSONDecodeError, KeyError, TypeError):
        pass
    rows = parse_csv_rows(text, questions)
    if not rows:
        raise RuntimeError("Flashpoint did not return a respondent table I could read.")
    return rows
