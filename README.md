# 📰 FlashBrief for The Berkshire Eagle

**A research desk for The Berkshire Eagle newsroom, for covering cyberattacks in Berkshire County.**
It uses Claude to combine Flashpoint threat intelligence with what residents in the county's 32 towns
report, and turns both into a quick, publication-safe brief.

Built for the Flashpoint AI Hackathon (Dec 1–3, 2026) with the **Claude API** and the
**Flashpoint MCP server**.

> Hackathon prototype, not affiliated with or endorsed by The Berkshire Eagle. The resident form
> asks people to respond to the Eagle, so get the newsroom's permission before sharing it publicly.

## The problem

Suppose a Berkshire County school district, hospital, college or town hall "experiences a network
disruption." The Eagle has to answer readers' questions fast:
*Was it ransomware? Is my data out there? What should I do?* Reporters there usually have no
security background. They can't check a ransomware group's claim, and they have no quick way to
hear from the residents who were affected. That leaves two bad options: repeat the rumors, or
publish nothing useful.

## What FlashBrief does

1. **Flashpoint intel.** Claude queries Flashpoint through MCP for:
   - ransomware and extortion claims naming the organization
   - chatter about the organization in illicit communities
   - leaked credentials for its domains (reported as counts only)
   - the threat actor's track record
   - comparable recent incidents

   Every finding is labeled **Confirmed**, **Claimed** or **Context**, with the dataset and date it came from.
2. **Ask residents.** Claude drafts a short, neutral questionnaire. FlashBrief hosts it as a form you
   can share by link, or you can import responses from a Google Forms CSV. Contact details stay
   with the newsroom and are never sent to Claude.
3. **Quick brief.** Claude combines the intel and the resident responses into a brief a reporter can
   use right away:
   - **The story in 30 seconds:** what happened, what's confirmed, what's unknown
   - **Confirmed vs. claimed:** a table with a source for every claim
   - **What residents are telling us:** themes with counts and anonymized quotes
   - **Leads to chase:** including residents who agreed to talk
   - **Questions for officials**
   - **Reader service box:** what affected residents should do now
   - **Ethics and legal flags:** no leaked data, careful attribution, minors

The brief makes no tool calls, so it takes seconds. Regenerate it as new responses arrive. A
follow-up chat, which can query Flashpoint again, lets the reporter dig further.

## Tailored to the Eagle

All newsroom-specific settings live in [`newsroom.yaml`](newsroom.yaml), so prompts and code stay generic:

- **Coverage area:** all 32 Berkshire County municipalities. Every resident questionnaire starts
  with "Which town do you live in?", and the brief breaks responses down by town.
- **Local comparisons:** Flashpoint searches look for similar incidents in Berkshire County,
  Western Massachusetts and nearby eastern New York and southern Vermont, then the rest of
  Massachusetts and New England.
- **Massachusetts leads:** the brief points reporters to breach notices filed with the Attorney
  General and OCABR under M.G.L. c. 93H, and to public-records requests under M.G.L. c. 66, s. 10.
- **Reader service box:** points readers to Massachusetts and federal resources (the AG's
  consumer line, OCABR, IdentityTheft.gov, credit freezes).
- **House style:** AP style, town named in the first reference, local angle first.

To point FlashBrief at a different paper, edit `newsroom.yaml` or set `FLASHBRIEF_NEWSROOM`.

## Architecture

```
                         ┌───────────────────────────────┐
 Reporter ──story──────▶ │ Claude (Sonnet 5.5) + MCP       │ ◀──tools──▶ Flashpoint MCP server
                         │  1. investigate → intel.md    │             (read-only threat intel)
 Residents ──form/CSV──▶ │  2. questionnaire (JSON)      │
   (contact details      │  3. brief → brief.md          │
    stripped first)      └───────────────────────────────┘
```

FlashBrief can connect Claude to Flashpoint in two ways. Set `FLASHPOINT_MCP_MODE` to choose one:

- **`connector`** (default): uses the Claude API's
  [MCP connector](https://platform.claude.com/docs/en/agents-and-tools/mcp-connector)
  (`mcp_servers` + `mcp_toolset`). Anthropic connects to Flashpoint and runs the whole tool
  loop inside one streamed request. The MCP URL must be reachable from the internet.
- **`local`**: FlashBrief connects to the MCP server itself over streamable HTTP. It turns each
  Flashpoint tool into a Claude tool and lets the SDK's tool runner drive the loop.

Claude details:
- `claude-sonnet-5-5` with adaptive thinking and streaming. (The hackathon workspace blocks Opus; set `FLASHBRIEF_MODEL` to change the model.)
- The questionnaire comes back as structured output, validated against a Pydantic model.
- If a request is declined, server-side refusal fallback (`fallbacks: "default"`) retries it on
  another model so the run still completes. Security topics can occasionally trigger a refusal.

## Setup

```bash
git clone <this repo> && cd flashbrief
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in the values below
```

| Variable | What it is |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API key (or run `ant auth login`) |
| `FLASHPOINT_MCP_URL` | Flashpoint MCP endpoint, from the Flashpoint User Hub |
| `FLASHPOINT_API_TOKEN` | Flashpoint API token, sent as a Bearer token |
| `FLASHPOINT_MCP_MODE` | `connector` (default) or `local` |
| `NEWSROOM_PASSWORD` | Locks the newsroom view when the app is public. Set this if residents can reach it. |

## Usage

**Web app**

```bash
streamlit run app.py
```

- Newsroom view: `http://localhost:8501/`. Create a story (a fictional example is pre-filled), then
  work through the **Flashpoint intel**, **Residents** and **Brief** tabs.
- Resident form: `http://localhost:8501/?story=<slug>`. Share this link with readers.

**CLI**

```bash
python -m flashbrief.cli new examples/berkshire_school_outage.yaml
python -m flashbrief.cli investigate example-valley-regional-schools-network-outage
python -m flashbrief.cli questionnaire example-valley-regional-schools-network-outage
python -m flashbrief.cli import-responses example-valley-regional-schools-network-outage examples/sample_responses.csv
python -m flashbrief.cli brief example-valley-regional-schools-network-outage
```

To try the resident and brief steps without Flashpoint access, skip `investigate`. The brief
will note that the intel is missing.

## Privacy and newsroom ethics

- The Flashpoint MCP server is read-only.
- Claude is told never to reproduce leaked personal data or credentials, and never to link to
  leak sites. It reports scale and type only.
- Resident names, emails and phone numbers are stripped before anything reaches Claude. They
  appear only in the newsroom's raw-responses table.
- Story data lives in `stories/`, which is git-ignored.
- The brief labels resident input as a self-selected sample, not a poll.

## Project layout

```
app.py                  Streamlit newsroom view + public resident form
flashbrief/agent.py     Claude + Flashpoint MCP (connector and local modes)
flashbrief/prompts.py   Newsroom system prompt and task prompts
flashbrief/store.py     Per-story storage, CSV import, PII stripping
flashbrief/cli.py       Command-line interface
examples/               Fictional example story and resident responses
```

## What's next

- Watch mode: alert the newsroom when a Flashpoint ransomware claim names a local organization
- Multi-language questionnaires for non-English-speaking residents
- Shared story desks for regional news collaboratives
