"""Streamlit front end for FlashBrief.  Run with:  streamlit run app.py

Newsroom view:  http://localhost:8501/
Resident form:  http://localhost:8501/?story=<slug>   (share this link with readers)
"""

from __future__ import annotations

import hmac
import os
from pathlib import Path

import streamlit as st
import yaml

from flashbrief import FlashBriefAgent, Story, analysis, facts
from flashbrief.config import newsroom

NEWSROOM = newsroom()
st.set_page_config(page_title=f"FlashBrief · {NEWSROOM['name']}", page_icon="📰", layout="wide")
PROTOTYPE_NOTE = (f"Hackathon prototype built for {NEWSROOM['name']}'s newsroom. "
                  f"Not affiliated with or endorsed by {NEWSROOM['name']}.")
EXAMPLES = Path(__file__).parent / "examples"
EXAMPLE = EXAMPLES / "winter_heating_costs.yaml"
DEMO_CSV = EXAMPLES / "heating_demo_responses_FICTIONAL.csv"
ACCENT = "#9b1c1c"

st.markdown(f"""
<style>
h1, h2, h3 {{ font-family: Georgia, 'Times New Roman', serif !important; letter-spacing: -0.01em; }}
h1 {{ border-bottom: 3px solid {ACCENT}; padding-bottom: .3rem; }}
.stTabs [data-baseweb="tab"] {{ font-size: 1.05rem; padding: .6rem 1.1rem; }}
.stTabs [aria-selected="true"] {{ color: {ACCENT} !important; }}
div[data-testid="stMetric"] {{ background: #f7f4ef; border-radius: 8px; padding: .6rem .9rem; }}
.fb-synthetic {{ border-left: 5px solid #b7791f; background: #fff8e6; padding: .6rem 1rem;
  border-radius: 4px; margin: .5rem 0 1rem; }}
.fb-demo {{ border-left: 5px solid #2b6cb0; background: #ebf4ff; padding: .6rem 1rem;
  border-radius: 4px; margin: .5rem 0 1rem; }}
</style>
""", unsafe_allow_html=True)


@st.cache_resource
def get_agent() -> FlashBriefAgent:
    return FlashBriefAgent()


def live(call):
    """Run an agent call, showing progress in a status box and streaming text."""
    status = st.status("Working…", expanded=True)
    out = st.empty()
    buf: list[str] = []

    def on_event(kind: str, payload: str) -> None:
        if kind == "tool":
            status.write(f"🔎 Flashpoint: `{payload}`")
        elif kind == "status":
            status.write(payload)
        elif kind == "text":
            buf.append(payload)
            out.markdown("".join(buf) + " ▌")

    try:
        result = call(on_event)
    except SystemExit as e:  # missing configuration
        status.update(label="Not configured", state="error")
        st.error(str(e))
        st.stop()
    except Exception as e:
        status.update(label="Failed", state="error")
        st.error(f"{type(e).__name__}: {e}")
        st.stop()
    out.empty()
    label = f"Done: {len(result.tool_calls)} Flashpoint queries" if result.tool_calls else "Done"
    status.update(label=label, state="complete", expanded=False)
    return result


def banner(kind: str, text: str) -> None:
    st.markdown(f'<div class="fb-{kind}">{text}</div>', unsafe_allow_html=True)


# =================================================================== resident form
STR = {
    "en": {"optional": " (optional)", "choose": "Choose…", "contact": "Optional: name and email or phone if a reporter may contact you",
           "submit": "Submit", "missing": "Please answer the required questions.",
           "thanks": "Thank you. Your response was sent to the newsroom.", "closed": "This questionnaire isn't open yet."},
    "es": {"optional": " (opcional)", "choose": "Elija…", "contact": "Opcional: nombre y correo o teléfono si un reportero puede contactarle",
           "submit": "Enviar", "missing": "Por favor responda las preguntas obligatorias.",
           "thanks": "Gracias. Su respuesta fue enviada a la redacción.", "closed": "Este cuestionario aún no está abierto."},
}


def resident_form(story: Story) -> None:
    q_en = story.questionnaire()
    if not q_en:
        st.warning(STR["en"]["closed"])
        return
    q_es = story.questionnaire("es")
    lang = "en"
    if q_es:
        lang = "es" if st.radio("Language / Idioma", ["English", "Español"], horizontal=True) == "Español" else "en"
    q = q_es if lang == "es" else q_en
    t = STR[lang]

    st.caption(NEWSROOM["name"].upper())
    st.title(q["title"])
    st.write(q["intro"])
    with st.form("resident"):
        answers: dict[str, str] = {}
        for shown, original in zip(q["questions"], q_en["questions"]):
            label = shown["text"] + ("" if shown["required"] else t["optional"])
            if shown["kind"] == "choice" and len(shown["options"]) > 6:
                value = st.selectbox(label, shown["options"], index=None, placeholder=t["choose"])
            elif shown["kind"] == "choice" and shown["options"]:
                value = st.radio(label, shown["options"], index=None)
            else:
                value = st.text_area(label, height=80)
            # Always store the English question and option, so answers tally across languages.
            if value and shown["kind"] == "choice" and shown["options"]:
                value = original["options"][shown["options"].index(value)]
            answers[original["text"]] = value
        contact = st.text_input(t["contact"])
        if st.form_submit_button(t["submit"], type="primary"):
            missing = [k for k, qq in zip(answers, q_en["questions"]) if qq["required"] and not answers[k]]
            if missing:
                st.error(t["missing"])
            else:
                story.add_response({k: v for k, v in answers.items() if v}, contact=contact.strip())
                st.success(t["thanks"])
    st.caption(PROTOTYPE_NOTE)


story_param = st.query_params.get("story")
if story_param:
    resident_form(Story(story_param))
    st.stop()


# =================================================================== newsroom view
# If the app is deployed publicly (so residents can reach the form), lock the newsroom
# view: it shows resident contact details.
_password = os.getenv("NEWSROOM_PASSWORD")
if _password and not st.session_state.get("authed"):
    entered = st.text_input("Newsroom password", type="password")
    if entered and hmac.compare_digest(entered, _password):
        st.session_state.authed = True
        st.rerun()
    st.stop()

agent = get_agent()

with st.sidebar:
    st.header("📰 Stories")
    stories = Story.all()
    choice = st.selectbox("Open story", [s.slug for s in stories], index=None,
                          placeholder="Select a story…")
    with st.expander("➕ New story", expanded=not stories):
        idea = st.text_area("Paste a story, notes, or a one-line idea", height=160,
                            placeholder="e.g. Heating oil prices are up and fuel assistance applications "
                                        "doubled in Pittsfield and North Adams…")
        if st.button("Create story from this", type="primary", use_container_width=True, disabled=not idea.strip()):
            try:
                with st.spinner("Reading your notes…"):
                    d = analysis.draft_story(agent, idea)
                created = Story.create({**d.model_dump(), "reported_on": str(__import__("datetime").date.today())})
                st.session_state["open_slug"] = created.slug
                st.rerun()
            except Exception as e:
                st.error(f"Could not create the story: {e}")
        with st.expander("Advanced: paste YAML"):
            draft = st.text_area("Story details (YAML)", EXAMPLE.read_text(encoding="utf-8"), height=260)
            if st.button("Create from YAML", use_container_width=True):
                try:
                    created = Story.create(yaml.safe_load(draft))
                    st.session_state["open_slug"] = created.slug
                    st.rerun()
                except Exception as e:
                    st.error(f"Could not create story: {e}")
    cap_total = float(os.getenv("FLASHBRIEF_BUDGET_USD", "0"))
    st.caption(f"Flashpoint AI spend cap: ${cap_total:.2f} per session "
               f"(${float(os.getenv('FLASHBRIEF_MAX_CALL_USD', '0')):.2f} per call).")

choice = choice or st.session_state.get("open_slug")

st.title(f"FlashBrief for {NEWSROOM['name']}")
st.caption(f"Audience research for local stories in {NEWSROOM['coverage_area']}: Census data, a synthetic "
           f"panel and real resident responses (Flashpoint AI), turned into a quick brief by Claude. "
           f"{PROTOTYPE_NOTE}")

if not choice:
    st.info("Open a story in the sidebar, or paste a story idea under **New story** and FlashBrief "
            "will set it up for you.")
    st.stop()

story = Story(choice)
details = story.details()
story_towns = details.get("towns") or ["Pittsfield", "North Adams", "Great Barrington"]

st.subheader(details.get("title", choice))
st.write(details.get("summary", ""))
st.caption("Towns: " + ", ".join(story_towns))

tab_early, tab_res, tab_check, tab_brief = st.tabs(
    ["1 · Early read", "2 · Residents", "3 · Reality check", "4 · Brief"])

# ------------------------------------------------------------------ 1. early read
with tab_early:
    banner("synthetic", "<b>Synthetic panel.</b> AI-generated personas modeled on Census data. "
                        "An early read to test the questions — <b>not real residents</b>.")
    q0 = story.questionnaire()
    towns_text = st.text_input("Towns for Census data", ", ".join(story_towns))
    n_resp = st.slider("Synthetic respondents", 10, 50, 20, step=5)
    st.caption("Each paid Flashpoint AI call is billed in USDC from a capped wallet. Results are cached, "
               "so rerunning the same story is free. Needs a questionnaire (tab 2).")
    if st.button("Run Census + synthetic panel", type="primary", disabled=not q0):
        from flashbrief import fpai
        try:
            with st.status("Running on Flashpoint AI…", expanded=True) as status:
                data = fpai.synthetic_pulse(details, q0, [t.strip() for t in towns_text.split(",") if t.strip()],
                                            n_resp, log=lambda m: st.write(m))
                story.save_synthetic(data)
                status.update(label=f"Done. Spent ${fpai.LEDGER.spent_usd:.2f} this session.", state="complete")
        except Exception as e:
            st.error(f"The Flashpoint AI run did not complete: {e}")
            if story.synthetic():
                st.info("Showing the last saved early read below.")
    if synth := story.synthetic():
        calls = synth.get("calls") or []
        if calls:
            total = sum(c["usd"] for c in calls)
            with st.expander(f"🔎 Flashpoint AI activity: {len(calls)} MCP tool calls, ≈${total:.2f} paid "
                             "(wallet-capped)", expanded=True):
                st.dataframe([{"Tool": c["tool"], "What": c["detail"],
                               "Cost (USDC)": f"${c['usd']:.2f}" + (" (cached)" if c["cached"] else ""),
                               "Seconds": c["seconds"]} for c in calls],
                             use_container_width=True, hide_index=True)
                st.caption("Each call is paid on-chain via x402 only after the tool succeeds, and is refused if "
                           "it would pass the per-call or session cap. Cached calls are free to rerun.")
        st.markdown(synth["summary"])
        with st.expander("Census demographics"):
            for loc, txt in synth.get("demographics", {}).items():
                st.markdown(f"**{loc}**")
                st.code(txt[:3000])

# ------------------------------------------------------------------ 2. residents
with tab_res:
    q = story.questionnaire()
    left, right = st.columns([3, 2])
    with left:
        if st.button("Draft questionnaire with Claude" if not q else "Redraft questionnaire"):
            with st.spinner("Drafting…"):
                story.save_questionnaire(agent.questionnaire(details).model_dump())
            st.rerun()
        if q:
            st.markdown(f"**{q['title']}**\n\n{q['intro']}")
            for i, question in enumerate(q["questions"], 1):
                opts = f" — _{' / '.join(question['options'][:6])}{'…' if len(question['options']) > 6 else ''}_" \
                    if question["options"] else ""
                st.markdown(f"{i}. {question['text']}{opts}")
            es = story.questionnaire("es")
            if st.button("Add Spanish version" if not es else "Redo Spanish version"):
                with st.spinner("Traduciendo…"):
                    story.save_questionnaire_lang(analysis.translate(agent, q).model_dump(), "es")
                st.rerun()
            if es:
                st.success("Spanish version ready. Residents get a language switch on the form.")
            st.info(f"Share this link with readers: `?story={story.slug}` (append to this app's URL)")
    with right:
        responses = story.responses()
        st.metric("Resident responses", len(responses))
        st.metric("Willing to talk to a reporter", sum(1 for r in responses if r.get("contact")))
        upload = st.file_uploader("Import responses (CSV, e.g. Google Forms export)", type="csv")
        if upload and st.button("Import CSV"):
            n = story.import_csv(upload.getvalue().decode("utf-8-sig"))
            st.success(f"Imported {n} responses")
            st.rerun()
        if q and DEMO_CSV.exists() and not responses and story.slug.startswith("winter-heating"):
            if st.button("Load 16 FICTIONAL demo responses"):
                story.add_demo_responses(DEMO_CSV.read_text(encoding="utf-8"))
                st.rerun()
    if responses:
        if all(r.get("source") == "demo" for r in responses):
            banner("demo", "<b>These responses are fictional demo data</b>, loaded to show the workflow.")
        with st.expander("Raw responses (contact details are visible only here, never sent to Claude)"):
            st.dataframe([{"#": i, **r["answers"], "contact": r.get("contact", "")}
                          for i, r in enumerate(responses, 1)], use_container_width=True)

# ------------------------------------------------------------------ 3. reality check
with tab_check:
    st.write("How far can the synthetic panel be trusted for this story? Claude lines it up against "
             "real resident responses and public Census data, using only numbers in those sources.")
    pack = facts.fact_pack(story_towns, story.synthetic())
    src = "; ".join(pack["sources"]) or "none yet"
    st.caption(f"Public data available: {src}." + ("" if facts.census_key() else
               " Add a free `CENSUS_API_KEY` to .env to include home-heating-fuel shares by town."))
    synth = story.synthetic()
    n_real = len(story.responses())
    ready = bool(synth) and n_real > 0
    if not ready:
        st.info("Run the early read (tab 1) and add resident responses (tab 2) first.")
    if st.button("Run reality check", type="primary", disabled=not ready):
        with st.spinner("Comparing sources…"):
            try:
                rc = analysis.reality_check(agent, details, synth, story.real_summary(), facts.fact_text(pack))
                story.save_reality(rc.model_dump())
            except Exception as e:
                st.error(f"Reality check failed: {e}")
    if rc := story.reality():
        if story.real_summary()["fictional_demo_data"]:
            banner("demo", "The “real responses” column is <b>fictional demo data</b>.")
        charts = [c for c in rc.get("charts", [])
                  if len(c["categories"]) == len(c["synthetic_pct"]) == len(c["real_pct"])]
        if charts:
            import pandas as pd
            cols = st.columns(len(charts))
            for col, c in zip(cols, charts):
                with col:
                    st.markdown(f"**{c['title']}**")
                    df = pd.DataFrame({"Synthetic panel": c["synthetic_pct"], "Real responses": c["real_pct"]},
                                      index=c["categories"])
                    st.bar_chart(df, stack=False, horizontal=True, color=["#b7791f", "#9b1c1c"], height=260)
            st.caption("Percent of respondents. Synthetic = AI personas; real = the resident responses in tab 2.")
        icon = {"agrees": "✅ agrees", "differs": "⚠️ differs", "not enough data": "➖ not enough data"}
        st.dataframe([{"Topic": r["topic"], "Synthetic panel": r["synthetic_panel"], "Real responses": r["real_responses"],
                       "Public data": r["public_data"], "Verdict": icon[r["verdict"]], "Note": r["note"]}
                      for r in rc["rows"]], use_container_width=True, hide_index=True)
        st.markdown(f"**Takeaway.** {rc['takeaway']}")

    # ---- calibration
    st.divider()
    st.subheader("Calibrate the synthetic panel")
    st.write("Re-weight the synthetic respondents so their town mix matches a target, then see whether "
             "that moves the panel closer to the real responses. Free to run; it needs the panel's "
             "individual answers (one cached Flashpoint call).")
    rows_syn = story.synthetic_rows()
    if not rows_syn:
        can_fetch = bool(synth) and bool(story.questionnaire())
        st.caption("Fetching the panel's individual answers is one paid Flashpoint AI call (about $0.50 USDC, "
                   f"cached afterwards). Spend cap now: ${os.getenv('FLASHBRIEF_BUDGET_USD', '0')} per session, "
                   f"${os.getenv('FLASHBRIEF_MAX_CALL_USD', '0')} per call.")
        if st.button("Fetch individual synthetic answers (paid, ≈$0.50)", disabled=not can_fetch):
            from flashbrief import fpai
            try:
                with st.spinner("Asking Flashpoint AI for the panel's responses…"):
                    got = fpai.export_synthetic_rows(synth["survey_id"], synth["panel_id"],
                                                     [x["text"] for x in story.questionnaire()["questions"]],
                                                     run_id=synth.get("run_id"))
                    story.save_synthetic_rows(got)
                st.rerun()
            except Exception as e:
                st.error(f"Could not fetch the panel's answers: {e}")
    else:
        from flashbrief import calibrate as cal_mod
        real_sum = story.real_summary()
        real_towns = real_sum["choice_questions"].get(cal_mod.TOWN_QUESTION, {})
        mode = st.radio("Target town mix", ["Match the real responses", "Equal across the story's towns",
                                            "Custom percentages"], horizontal=True)
        all_towns = sorted({r.get(cal_mod.TOWN_QUESTION) for r in rows_syn if r.get(cal_mod.TOWN_QUESTION)}
                           | set(real_towns) | set(story_towns))
        if mode == "Match the real responses":
            target = cal_mod.target_from_counts(real_towns)
        elif mode == "Equal across the story's towns":
            target = cal_mod.target_from_counts({t: 1 for t in story_towns})
        else:
            cols = st.columns(min(4, len(story_towns)))
            custom = {t: cols[i % len(cols)].number_input(f"{t} %", 0.0, 100.0, round(100 / len(story_towns), 1),
                                                          key=f"tgt-{t}") for i, t in enumerate(story_towns)}
            target = cal_mod.target_from_counts(custom)
        if not target:
            st.info("No target town mix yet; add real responses or pick another option.")
        else:
            res = cal_mod.calibrate(rows_syn, target, cal_mod.real_dists_from_summary(real_sum),
                                    [x["text"] for x in story.questionnaire()["questions"]
                                     if x["kind"] == "choice" and x["text"] != cal_mod.TOWN_QUESTION])
            story.save_calibration({"target_mode": mode, "n": res.n, "effective_n": round(res.effective_n, 1),
                                    "uncovered_towns": res.uncovered_towns, "warnings": res.warnings,
                                    "gap_to_real_before_pp": res.mae_before, "gap_to_real_after_pp": res.mae_after,
                                    "real_data_is_fictional_demo": real_sum["fictional_demo_data"]})
            m1, m2, m3 = st.columns(3)
            m1.metric("Synthetic respondents", res.n, f"acts like {res.effective_n:.1f} after weighting",
                      delta_color="off")
            if res.mae_before is not None:
                m2.metric("Average gap to real answers", f"{res.mae_after:.1f} pts",
                          f"{res.mae_after - res.mae_before:+.1f} pts vs uncalibrated", delta_color="inverse")
                m3.metric("Before calibration", f"{res.mae_before:.1f} pts")
            for w in res.warnings:
                st.warning(w)
            import pandas as pd
            tw = sorted(set(res.town_before) | set(res.target_shares))
            st.markdown("**Town mix (percent of respondents)**")
            st.bar_chart(pd.DataFrame({"Synthetic, uncalibrated": [res.town_before.get(t, 0) for t in tw],
                                       "Synthetic, calibrated": [res.town_after.get(t, 0) for t in tw],
                                       "Target": [100 * res.target_shares.get(t, 0) for t in tw]}, index=tw),
                         stack=False, color=["#b7791f", "#2b6cb0", "#718096"], height=280)
            st.dataframe([{"Question": q["question"],
                           "Gap to real before (pts)": round(q["gap_before"], 1) if "gap_before" in q else None,
                           "Gap to real after (pts)": round(q["gap_after"], 1) if "gap_after" in q else None,
                           "Calibrated panel": ", ".join(f"{k} {v:.0f}%" for k, v in
                                                          sorted(q["after"].items(), key=lambda kv: -kv[1]))}
                          for q in res.questions], use_container_width=True, hide_index=True)
            if res.mae_before is not None:
                verdict = ("Calibration moved the panel closer to the real responses."
                           if res.mae_after < res.mae_before - 0.5 else
                           "Calibration did not meaningfully help: the panel's gaps are not mainly about town mix."
                           if abs(res.mae_after - res.mae_before) <= 0.5 else
                           "Calibration made the panel less like the real responses.")
                st.markdown(f"**Result.** {verdict}")
            st.caption("Weights are capped at 4x. Towns with no synthetic respondents cannot be fixed. "
                       "Real responses are a small self-selected sample, so this is a sanity check, not proof.")

# ------------------------------------------------------------------ 4. brief
with tab_brief:
    st.write(f"{'✅' if story.synthetic() else '⚠️ no'} early read · {len(story.responses())} resident responses · "
             f"{'✅' if story.reality() else '⚠️ no'} reality check")
    if st.button("Generate brief", type="primary"):
        pack = facts.fact_pack(story_towns, story.synthetic())
        result = live(lambda cb: agent.brief(details, story.intel(), story.responses_for_claude(),
                                             on_event=cb, synthetic=story.synthetic(),
                                             facts=facts.fact_text(pack),
                                             reality={**(story.reality() or {}), "calibration": story.calibration()}
                                             if story.reality() else None))
        story.save_brief(result.text)
        st.session_state[f"history:{story.slug}"] = result.history
    if brief := story.brief():
        st.markdown(brief)
        st.download_button("Download brief (.md)", brief, file_name=f"{story.slug}-brief.md")

        st.divider()
        st.subheader("Ask a follow-up")
        key = f"history:{story.slug}"
        history = st.session_state.get(key) or [
            {"role": "user", "content": "Here is the current brief for this story:\n\n" + brief},
            {"role": "assistant", "content": "Understood. What would you like to dig into?"},
        ]
        if question := st.chat_input("e.g. Which towns should we send a reporter to first?"):
            st.chat_message("user").markdown(question)
            with st.chat_message("assistant"):
                result = live(lambda cb: agent.ask(question, history, on_event=cb, synthetic=story.synthetic()))
                st.markdown(result.text)
            st.session_state[key] = result.history
