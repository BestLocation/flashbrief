# ⚡ FlashBrief

**Flashpoint threat intelligence, turned into a plain-English action plan by Claude.**

Built for the Flashpoint AI Hackathon (Dec 1–3, 2026).

## The problem

Schools, nonprofits, clinics and small businesses get hit by ransomware and credential theft
just like large enterprises do, but they rarely have a security analyst. Their IT generalists
don't have time to search threat-intel feeds, work out which findings apply to them, and turn
those into a to-do list.

## What FlashBrief does

You describe your organization: its domains, sector, region and technology stack. FlashBrief then
uses Claude as an analyst. Claude queries Flashpoint's intelligence through the **Flashpoint MCP
server** and writes a prioritized brief covering:

- **Bottom line:** how worried to be, and the single most important action
- **Findings table:** severity, evidence from Flashpoint, and why each finding matters
- **Action plan:** steps for today, this week and this month, each with an owner and a way to verify it
- **Watch list:** CVEs, indicators and threat actors worth monitoring
- **Coverage notes:** which datasets were queried and where the gaps are

After the brief, you can ask follow-up questions such as "walk me through rotating the leaked
accounts" or "is this CVE actually being exploited?" Claude keeps the full investigation context.

Claude checks these Flashpoint datasets:

| Question | Flashpoint data |
|---|---|
| Are our accounts already stolen? | Compromised credentials, infected hosts |
| Is our software being attacked? | Vulnerability intelligence, technical indicators |
| Is our sector being targeted? | Ransomware activity, finished intelligence, news |
| Is anyone talking about us? | Illicit community intelligence |

## Architecture

```
┌──────────────┐   profile    ┌─────────────────────┐   MCP tools   ┌──────────────────────┐
│ Streamlit UI │ ───────────▶ │  Claude (Opus 5.5)  │ ────────────▶ │ Flashpoint MCP server│
│   or CLI     │ ◀─────────── │  via Claude API     │ ◀──────────── │ (read-only intel)    │
└──────────────┘  brief (md)  └─────────────────────┘    results    └──────────────────────┘
```

FlashBrief can connect Claude to Flashpoint in two ways. Set `FLASHPOINT_MCP_MODE` to choose one:

- **`connector`** (default): uses the Claude API's
  [MCP connector](https://platform.claude.com/docs/en/agents-and-tools/mcp-connector)
  (`mcp_servers` + `mcp_toolset`). Anthropic's servers connect to Flashpoint and run the whole
  tool loop inside one streamed request. The MCP URL must be reachable from the internet.
- **`local`**: FlashBrief connects to the MCP server itself over streamable HTTP. It turns each
  Flashpoint tool into a Claude tool and lets the Anthropic SDK's tool runner drive the loop.
  Use this mode when the MCP endpoint is only reachable from your network.

Claude details: `claude-opus-5-5` with adaptive thinking, `effort: high` and streaming.
If Claude declines a request, server-side refusal fallback (`fallbacks: "default"`) retries it
on another model, so the brief still completes.

## Setup

```bash
git clone <this repo> && cd flashbrief
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in the values below
```

| Variable | What it is |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API key from [platform.claude.com](https://platform.claude.com) (or run `ant auth login`) |
| `FLASHPOINT_MCP_URL` | Flashpoint MCP endpoint from the Flashpoint User Hub |
| `FLASHPOINT_API_TOKEN` | Flashpoint API token, sent as a Bearer token |
| `FLASHPOINT_MCP_MODE` | `connector` (default) or `local` |

## Usage

**Web app**

```bash
streamlit run app.py
```

**CLI**

```bash
# Full brief for an organization profile
python -m flashbrief.cli brief profiles/example_org.yaml --days 30 -o brief.md

# Ad-hoc question
python -m flashbrief.cli ask "Which ransomware groups targeted US colleges in the last 30 days?"
```

To profile your own organization, copy `profiles/example_org.yaml` and edit it.

## Project layout

```
app.py                  Streamlit UI (live tool-call feed, brief, follow-up chat)
flashbrief/agent.py     Claude + Flashpoint MCP agent (connector and local modes)
flashbrief/prompts.py   Analyst system prompt and brief template
flashbrief/cli.py       Command-line interface
flashbrief/config.py    Environment-based settings
profiles/               Example organization profiles
```

## Safety

- The Flashpoint MCP server is read-only, so FlashBrief cannot change anything in Flashpoint.
- Claude is told to mask any passwords or secrets that appear in the results.
- Every finding has to cite the Flashpoint data behind it. When a dataset returns nothing, Claude
  says so instead of guessing.

## What's next

- Scheduled weekly briefs that highlight what changed since the last one
- Delivery by email or Slack, with ticket creation for action items
- Multi-tenant mode, so an MSP can brief all of its small clients at once
