# 📰 FlashBrief for The Berkshire Eagle

**A research desk that turns "what do residents think?" into a publishable brief in minutes.**
A reporter enters a local story, such as winter heating costs, a school budget vote or a hospital
closure. FlashBrief uses Claude to drive the **Flashpoint AI MCP server** for Census demographics
and a synthetic resident panel, then combines that with real resident responses into a reporter's brief.

Built for the Flashpoint AI Hackathon (Dec 1–3, 2026) with the **Claude API** and **Flashpoint AI**.

> Hackathon prototype, not affiliated with or endorsed by The Berkshire Eagle. Get the newsroom's
> permission before sharing the resident form publicly.

## How it works

0. **One-box intake.** Paste a story, notes or a one-line idea; Claude sets up the story (title, towns,
   known facts, open questions). No YAML needed.
1. **Early read (Flashpoint AI).** For the towns a story affects, FlashBrief pulls Census demographics
   (`demographics`), builds the questionnaire as a survey (`tool_survey`), creates a synthetic panel
   modeled on those demographics and runs it through the survey (`panel`), then summarizes the results.
   Synthetic answers are **always labeled** and kept separate from real people. They test the questions
   and give an early read; they are never quoted as residents.
2. **Ask real residents.** Claude drafts a neutral questionnaire (the first question is always the
   resident's town). Share it as a hosted form link, or import a Google Forms CSV. Names and contact
   details are stripped before anything reaches Claude.
3. **Reality check.** Claude lines the synthetic panel up against real responses and public Census data,
   row by row (agrees / differs / not enough data), using only numbers in those sources, and says how far
   to trust the panel for this story. Add a free `CENSUS_API_KEY` to include home-heating-fuel shares by town.
   **Calibration:** re-weights the synthetic respondents (raking) so their town mix matches a target
   (the real responses, an equal split, or custom shares), then scores whether the panel moved closer to the
   real answers. It reports towns the panel has no one in, caps weights at 4x, and shows the effective sample
   size, so it never overstates precision. Needs the panel's individual answers (one cached call, about $0.50).
4. **Quick brief.** Claude writes: the story in 30 seconds, confirmed vs. claimed, what residents say
   (with counts by town), the labeled synthetic early read, leads to chase, questions for officials,
   a reader service box, and ethics flags. Claims are marked Confirmed or Contradicted against public data
   with a cited source. Regenerate as responses arrive.

The resident form has an English/Spanish switch (Claude translates the questionnaire; answers are
stored in English so counts tally). Fictional demo responses are tagged and every output says so.

Every Flashpoint AI call is paid in USDC on Base from a wallet via the x402 protocol, with a hard cap
per call and per session (`FLASHBRIEF_MAX_CALL_USD`, `FLASHBRIEF_BUDGET_USD`). Results are cached in
`stories/.fpai_cache/`, so rerunning a story does not pay twice. A typical run costs about $1.70:
demographics ~$0.05 per town, survey build $0.50, panel create $0.50 + run $0.10, results summary $0.50.

## Setup

```bash
python -m venv .venv && .venv/Scripts/activate     # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # then fill in the values
```

| Variable | What it is |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API key |
| `FLASHPOINT_MCP_URL` | `https://api.flashpoint.ai/mcp` |
| `FLASHPOINT_WALLET_ADDRESS` / `FLASHPOINT_WALLET_PRIVATE_KEY` | Wallet used to sign in and pay (USDC on Base) |
| `FLASHBRIEF_BUDGET_USD`, `FLASHBRIEF_MAX_CALL_USD` | Spending caps; calls that would exceed them are refused |
| `CENSUS_API_KEY` | Optional, free from census.gov: adds heating-fuel shares by town to the reality check |
| `FLASHBRIEF_STORIES` | Optional folder for story data (use a short path on Windows) |
| `NEWSROOM_PASSWORD` | Locks the newsroom view when the app is public |

Never commit `.env`. Use a wallet with only a small balance.

## Usage

**Web app:** `streamlit run app.py`. Newsroom view at `/`; resident form at `/?story=<slug>`.
Work through **Early read**, **Residents** and **Brief**. An example story (winter heating costs) is pre-filled.

**CLI**

```bash
python -m flashbrief.cli new examples/winter_heating_costs.yaml
python -m flashbrief.cli questionnaire winter-heating-costs-in-berkshire-county
python -m flashbrief.cli pulse winter-heating-costs-in-berkshire-county      # paid, capped
python -m flashbrief.cli brief winter-heating-costs-in-berkshire-county
python -m pytest tests                                                       # calibration math tests
python -m flashbrief.fpai_tools                                              # list Flashpoint AI tools (free)
```

## Privacy and newsroom ethics

- Resident names, emails and phone numbers are stripped before anything reaches Claude.
- Synthetic respondents are labeled and never presented as real people.
- The brief labels resident input as a self-selected sample, not a poll.
- Story data lives in `stories/`, which is git-ignored.

## Layout

```
app.py                    Streamlit newsroom view + public resident form
flashbrief/fpai.py        Capped calls to Flashpoint AI: demographics, survey, synthetic panel
flashbrief/flashpoint_ai.py  Wallet sign-in and x402 payments with spend ledger
flashbrief/calibrate.py   Raking-based calibration of the synthetic panel (pure Python, tested)
flashbrief/fpai_tools.py  Lists the server's tools (docs/flashpoint-ai-tools.md)
flashbrief/agent.py       Claude: questionnaire and brief
flashbrief/prompts.py     Prompts (newsroom settings come from newsroom.yaml)
flashbrief/store.py       Per-story storage, CSV import, PII stripping
```

The coverage area lives in `newsroom.yaml`, so another local paper can adopt FlashBrief by editing one file.
(The earlier cyber-incident threat-intel path, `investigate`, is still in the code but unused.)
