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

from flashbrief import FlashBriefAgent, Story
from flashbrief.config import newsroom

NEWSROOM = newsroom()
st.set_page_config(page_title=f"FlashBrief · {NEWSROOM['name']}", page_icon="📰", layout="wide")
PROTOTYPE_NOTE = (f"Hackathon prototype built for {NEWSROOM['name']}'s newsroom. "
                  f"Not affiliated with or endorsed by {NEWSROOM['name']}.")
EXAMPLE = Path(__file__).parent / "examples" / "berkshire_school_outage.yaml"


@st.cache_resource
def get_agent() -> FlashBriefAgent:
    return FlashBriefAgent()


def live(call):
    """Run an agent call, showing Flashpoint tool calls in a status box and streaming text."""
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


# =================================================================== resident form
def resident_form(story: Story) -> None:
    q = story.questionnaire()
    if not q:
        st.warning("This questionnaire isn't open yet.")
        return
    st.caption(NEWSROOM["name"].upper())
    st.title(q["title"])
    st.write(q["intro"])
    with st.form("resident"):
        answers = {}
        for question in q["questions"]:
            label = question["text"] + ("" if question["required"] else " (optional)")
            if question["kind"] == "choice" and len(question["options"]) > 6:
                answers[question["text"]] = st.selectbox(label, question["options"], index=None,
                                                         placeholder="Choose…")
            elif question["kind"] == "choice" and question["options"]:
                answers[question["text"]] = st.radio(label, question["options"], index=None)
            else:
                answers[question["text"]] = st.text_area(label, height=80)
        contact = st.text_input("Optional: name and email or phone if a reporter may contact you")
        if st.form_submit_button("Submit", type="primary"):
            missing = [k for k, qq in zip(answers, q["questions"]) if qq["required"] and not answers[k]]
            if missing:
                st.error("Please answer the required questions.")
            else:
                story.add_response({k: v for k, v in answers.items() if v}, contact=contact.strip())
                st.success("Thank you. Your response was sent to the newsroom.")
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

with st.sidebar:
    st.header("📰 Stories")
    stories = Story.all()
    choice = st.selectbox("Open story", [s.slug for s in stories], index=None,
                          placeholder="Select a story…")
    with st.expander("New story", expanded=not stories):
        draft = st.text_area("Story details (YAML)", EXAMPLE.read_text(), height=360)
        if st.button("Create story", use_container_width=True):
            try:
                created = Story.create(yaml.safe_load(draft))
                st.success(f"Created {created.slug}")
                st.rerun()
            except Exception as e:
                st.error(f"Could not create story: {e}")

st.title(f"FlashBrief for {NEWSROOM['name']}")
st.caption(f"Cyber incidents in {NEWSROOM['coverage_area']}: Flashpoint threat intelligence and "
           f"resident reporting, turned into a quick brief by Claude. {PROTOTYPE_NOTE}")

if not choice:
    st.info("Create or select a story in the sidebar. A fictional example is pre-filled.")
    st.stop()

story = Story(choice)
details = story.details()
agent = get_agent()

st.subheader(details.get("title", choice))
st.write(details.get("summary", ""))

tab_intel, tab_res, tab_brief = st.tabs(["1 · Flashpoint intel", "2 · Residents", "3 · Brief"])

with tab_intel:
    st.write("Claude searches Flashpoint for ransomware claims, illicit-community chatter, "
             "leaked credentials and threat-actor background on this incident.")
    if st.button("Run Flashpoint investigation", type="primary"):
        result = live(lambda cb: agent.investigate(details, on_event=cb))
        story.save_intel(result.text)
    if intel := story.intel():
        st.markdown(intel)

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
                opts = f" — _{' / '.join(question['options'])}_" if question["options"] else ""
                st.markdown(f"{i}. {question['text']}{opts}")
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
    if responses:
        with st.expander("Raw responses (contact details are visible only here, never sent to Claude)"):
            st.dataframe([{"#": i, **r["answers"], "contact": r.get("contact", "")}
                          for i, r in enumerate(responses, 1)], use_container_width=True)

with tab_brief:
    have = f"{'✅' if story.intel() else '⚠️ no'} Flashpoint intel · {len(story.responses())} resident responses"
    st.write(have)
    if st.button("Generate brief", type="primary"):
        result = live(lambda cb: agent.brief(details, story.intel(), story.responses_for_claude(), on_event=cb))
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
        if question := st.chat_input("e.g. Has this ransomware group leaked data from other schools?"):
            st.chat_message("user").markdown(question)
            with st.chat_message("assistant"):
                result = live(lambda cb: agent.ask(question, history, on_event=cb))
                st.markdown(result.text)
            st.session_state[key] = result.history
