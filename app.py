"""Streamlit front end for FlashBrief.  Run with:  streamlit run app.py"""

from __future__ import annotations

from pathlib import Path

import streamlit as st
import yaml

from flashbrief import FlashBriefAgent, Settings

st.set_page_config(page_title="FlashBrief", page_icon="⚡", layout="wide")

EXAMPLE = yaml.safe_load((Path(__file__).parent / "profiles" / "example_org.yaml").read_text())


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


@st.cache_resource
def get_agent() -> FlashBriefAgent:
    return FlashBriefAgent(Settings())


def run_with_live_ui(call):
    """Run an agent call, streaming tool calls into a status box and text into the page."""
    status = st.status("Investigating with Flashpoint…", expanded=True)
    out = st.empty()
    buf: list[str] = []

    def on_event(kind: str, payload: str) -> None:
        if kind == "tool":
            status.write(f"🔎 `{payload}`")
        elif kind == "status":
            status.write(payload)
        elif kind == "text":
            buf.append(payload)
            out.markdown("".join(buf) + " ▌")

    result = call(on_event)
    out.empty()
    status.update(label=f"Done: {len(result.tool_calls)} Flashpoint queries", state="complete", expanded=False)
    return result


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.header("Organization profile")
    name = st.text_input("Name", EXAMPLE["name"])
    sector = st.text_input("Sector", EXAMPLE["sector"])
    region = st.text_input("Region", EXAMPLE["region"])
    domains = st.text_area("Domains (one per line)", "\n".join(EXAMPLE["domains"]))
    brands = st.text_area("Brand names (one per line)", "\n".join(EXAMPLE["brands"]))
    stack = st.text_area("Technology stack (one per line)", "\n".join(EXAMPLE["tech_stack"]), height=180)
    team = st.text_input("Security team", EXAMPLE["security_team"])
    days = st.slider("Lookback window (days)", 7, 90, 30)
    go = st.button("Generate threat brief", type="primary", use_container_width=True)

# ------------------------------------------------------------------ main
st.title("⚡ FlashBrief")
st.caption("Flashpoint threat intelligence, turned into a plain-English action plan by Claude.")

try:
    agent = get_agent()
except SystemExit as e:
    st.error(str(e))
    st.stop()

if go:
    profile = {
        "name": name, "sector": sector, "region": region,
        "domains": _lines(domains), "brands": _lines(brands),
        "tech_stack": _lines(stack), "security_team": team,
    }
    try:
        result = run_with_live_ui(lambda cb: agent.brief(profile, lookback_days=days, on_event=cb))
    except Exception as e:  # surface API / MCP errors in the UI
        st.error(f"Brief failed: {e}")
        st.stop()
    st.session_state.brief = result.text
    st.session_state.history = result.history
    st.session_state.chat = []

if "brief" in st.session_state:
    st.markdown(st.session_state.brief)
    st.download_button("Download brief (.md)", st.session_state.brief,
                       file_name="threat-brief.md", mime="text/markdown")

    st.divider()
    st.subheader("Follow-up questions")
    for role, text in st.session_state.chat:
        st.chat_message(role).markdown(text)

    if question := st.chat_input("e.g. Walk me through fixing the FortiGate issue"):
        st.chat_message("user").markdown(question)
        with st.chat_message("assistant"):
            result = run_with_live_ui(
                lambda cb: agent.ask(question, history=st.session_state.history, on_event=cb))
            st.markdown(result.text)
        st.session_state.history = result.history
        st.session_state.chat += [("user", question), ("assistant", result.text)]
else:
    st.info("Fill in the profile on the left and click **Generate threat brief**.")
