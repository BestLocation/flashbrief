# Build: "Common Ground" — local news that tells you what you can do about it, with Flashpoint threat intelligence keeping neighbors safe

You're helping me build a hackathon project for the **Flashpoint AI Hackathon**. **Hard deadline: submissions due Thursday Dec 3, 4:00 pm ET. It's Wednesday ~9:30 pm now.** Optimize for a demo that works reliably and looks polished, not for feature count. Ask me before adding anything not in this spec.

**Requirement: the project must use the Flashpoint MCP Server** (Flashpoint threat intelligence, exposed as MCP tools). It has to be a core part of the product and visible in the demo, not bolted on.

## The idea
A local news companion that turns stories into action, and uses Flashpoint threat intelligence to protect the community while it does.

1. **News → action:** paste in a local news article → the app extracts the concrete needs and offers the story implies → matches them against neighbors' posted needs/offers → shows a "How you can help / Get help" panel with a one-line reason for each match.
2. **Flashpoint: intelligence behind the story.** When an article involves a cyber incident (a school district, hospital, town government or local business hit by ransomware, a data breach, a scam wave), the app queries Flashpoint to explain what actually happened, in plain language: who's behind it, what's known, what residents should watch for. It then turns that into action items: "seniors need help spotting phishing that impersonates the hospital", "IT-savvy neighbors offer help freezing credit".
3. **Flashpoint: a trust layer for the neighbor network.** Every resident post containing a link, email domain, IP or similar is checked against Flashpoint technical indicators before it's matched to anyone. Known-malicious ones are flagged and held back. Community marketplaces (Craigslist, Nextdoor, Facebook groups) are full of scams; this addresses that directly.

Pitch line: *Flashpoint protects enterprises with intelligence. We bring that intelligence down to the neighborhood level.*

## Judging criteria (build toward these)
- **Creative**: news → action, and enterprise threat intel applied to a local community. Make both obvious on screen.
- **Impactful**: clear users: a resident who wants to help or needs help, and a local organizer; residents protected from scams after a local breach.
- **Technical**: a visible pipeline: extraction → Flashpoint enrichment and screening via MCP → matching → explanation. Show which Flashpoint tools were called.
- **Polished**: the demo works live, the UI is clean, the flow is obvious in seconds.
- **Scalable**: an embeddable widget for any local paper; more categories; Flashpoint coverage scales to any town.

## Stack
- Next.js (App Router) + TypeScript + Tailwind. Single repo, runs with `npm run dev`.
- Anthropic API via `@anthropic-ai/sdk`. Model from env `ANTHROPIC_MODEL` (default `claude-sonnet-5-5`), key from `ANTHROPIC_API_KEY`.
- **Flashpoint MCP** via the official MCP TypeScript SDK (`@modelcontextprotocol/sdk`) as a client, from server-side code only. Env: `FLASHPOINT_MCP_URL`, `FLASHPOINT_API_TOKEN` (I'll get these from the Flashpoint User Hub / hackathon organizers). If the Anthropic Messages API's built-in MCP connector works more simply with this server's auth, you may use that instead. Check the current docs, tell me which you chose and why.
- Put all env vars in `.env.example`. Never send the Flashpoint token to the browser.
- No database: seed data in `data/*.json`; new posts appended to `data/posts.json`.
- No auth, no messaging, no notifications.

## Milestone 0 — Flashpoint connectivity (do this FIRST; it's the biggest risk)
1. Connect to the Flashpoint MCP server and **list its tools**. Print every tool name, description and input schema to `docs/flashpoint-tools.md`. **Do not assume tool names.** Build against what the server actually exposes.
2. Per Flashpoint's announcement, the server is read-only and covers roughly: Communities Intelligence, Finished Intelligence Reports, News, Technical Indicators, Vulnerability Intelligence, Ransomware Activity, Compromised Credentials, Infected Hosts, Strategic Entity Data. Our access depends on our entitlements, so test which tools actually return data for us.
3. Make 3 test calls and show me the raw results: (a) a ransomware/news search for a recent US school district, hospital or municipality incident, (b) a technical-indicator lookup for a domain, (c) one more that looks useful.
4. Write `lib/flashpoint.ts`: a small typed wrapper (connect once, reuse the client, timeouts, one retry, cache results to `data/cache/flashpoint/` by query hash).
5. **Stop and check in with me** before building anything else. If connection or auth fails, tell me exactly what's missing.

## Data schemas

```ts
type ArticleAnalysis = {
  headline: string;
  summary: string;              // 1–2 sentences
  location: string | null;
  isCyberRelated: boolean;      // breach, ransomware, scam, outage from attack, etc.
  cyberEntities: string[];      // orgs, threat groups, malware, domains named in the article
  items: ActionItem[];
};

type ActionItem = {
  id: string;
  kind: "need" | "offer";
  category: Category;
  title: string;
  details: string;
  who: string;
  when: string | null;
  evidence: string;             // short phrase from the article OR from a Flashpoint result
  source: "article" | "flashpoint";
};

type Category =
  | "volunteering" | "food" | "transportation" | "housing"
  | "jobs" | "childcare" | "elder_care" | "skills_tutoring"
  | "goods_donations" | "small_business" | "cyber_safety" | "other";

type FlashpointBrief = {
  whatHappened: string;         // plain language, 2–3 sentences
  whoIsBehind: string | null;   // threat group if known
  whatToWatchFor: string[];     // concrete resident-facing warnings
  confidence: "high" | "medium" | "low";
  toolCalls: { tool: string; query: string }[];   // shown in the UI as "Flashpoint sources"
};

type ResidentPost = {
  id: string;
  name: string;                 // first name + last initial
  neighborhood: string;
  kind: "need" | "offer";
  category: Category;
  text: string;
  availability: string | null;
  createdAt: string;
  safety?: SafetyCheck;
};

type SafetyCheck = {
  status: "clear" | "flagged" | "unchecked";
  indicators: { value: string; type: string; verdict: string }[];
  reason: string | null;        // e.g. "Domain matches a known phishing indicator in Flashpoint"
};

type Match = {
  itemId: string;
  postId: string;
  score: number;                // 0–100
  reason: string;
};
```

## Pipeline
1. **Extract** (`POST /api/analyze`): article text → `ArticleAnalysis` with Claude, using strict structured output. Only concrete, actionable items supported by the text; every item has `evidence`; an empty `items` array if nothing is actionable.
2. **Flashpoint enrichment** (`POST /api/enrich`, only when `isCyberRelated`): run a Claude tool-use loop with the Flashpoint MCP tools available. Goal: produce a `FlashpointBrief` about the incident and add extra `ActionItem`s with `source: "flashpoint"` (e.g. cyber_safety needs). Cap it at ~6 tool calls. Record every call in `toolCalls`.
3. **Safety screening** (runs on every resident post, seeded and new): extract URLs, domains, emails and IPs from the text (regex is fine), look each up via Flashpoint technical indicators, and set `safety`. Flagged posts are **never matched**. They appear in a separate "Held for review" list with the reason.
4. **Match** (`POST /api/match`): pre-filter (article needs ↔ resident offers, article offers ↔ resident needs, related categories, safety ≠ flagged), then one Claude call to score and explain. Max ~3 matches per item, drop anything under 50.
5. **Post** (`POST /api/posts`): a new resident need/offer → auto-classify category → run the safety screen → re-run matches for the current article. **This is a key demo moment:** a judge posts an offer and it appears as a match; or a post with a known-bad link gets caught live.

## UI (one page)
- **Article input:** paste text, or choose from saved sample articles. An optional URL field that fails gracefully ("paste the text instead").
- **Article view:** headline, summary, extracted items highlighted where their evidence appears.
- **"Flashpoint Intelligence" card** (for cyber-related articles): whatHappened, whoIsBehind, whatToWatchFor, confidence, plus a collapsible "Flashpoint sources" list showing the tool calls made. Label it clearly as powered by Flashpoint.
- **Match panel:** "How you can help" and "Get help". Each card shows the item, a source badge (Article / Flashpoint), matched neighbors, a score bar and the reason. Neighbors who passed the safety check get a small "✓ Safety-checked" badge.
- **"Held for review" section:** flagged posts with the Flashpoint reason. Show links as plain text, never clickable.
- **"Post what you need or offer" box.**
- Loading states for each step ("Reading the article…", "Checking Flashpoint intelligence…", "Finding neighbors…"). Clear errors, never a blank screen.
- Clean newspaper-ish design: serif headlines, whitespace, one accent color. It must look good on a projector at 1080p.

## Seed data (you write it)
- `data/posts.json`: **50 realistic resident posts** in Amherst, Northampton, Hadley and nearby. A mix of needs/offers across all categories, varied voices. Include several cyber_safety offers ("I work in IT, happy to help seniors set up 2FA") and needs ("my mom got a weird text claiming to be from the hospital").
- **Scam posts for the screening demo:** use the Flashpoint technical-indicator tools to find 2–3 real, currently known-malicious domains or URLs (phishing preferred), and write 2–3 scam-style posts containing them ("Free laptops for students, sign up at …"). Write them **defanged in the UI** (`example[.]com`), never clickable. Show me which indicators you picked before writing the posts.
- `data/sample_articles.json`, 5 articles:
  1. **A cyber incident article based on a real recent incident you find via Flashpoint** (a ransomware attack on a US school district, hospital or town). Show me the incident before writing it, and label the article "Rewritten summary for demo, based on public reporting".
  2. A local food bank shortage (fictional, labeled as such).
  3. Winter storm aftermath (fictional, labeled).
  4. A library looking for tutors (fictional, labeled).
  5. One with no actionable items, to test the empty state.

## Privacy and responsible use (non-negotiable; judges will ask)
- **Never display compromised credentials, infected-host details or any personal data from Flashpoint.** If those tools are used at all, only show aggregate statements ("Flashpoint shows credential exposure linked to this incident"), never usernames, emails, passwords or IPs of victims.
- Don't make claims beyond what Flashpoint returns. If results are thin, say so and set confidence to low.
- Only check indicators found in a post's own text. No profiling of residents.
- Don't collect or display personal data beyond what's in the post itself. No tracking.

## Reliability for the live demo
- Cache Claude and Flashpoint results by input hash; re-running a sample is instant.
- A `DEMO_MODE=true` env flag serves cached results if any API (Claude or Flashpoint) fails or is slow.
- Timeouts plus one retry on every external call.

## Build order (check in with me after each milestone)
0. Flashpoint connectivity + tool discovery (see above). **Stop and check in.**
1. Scaffold, schemas, seed data (after I approve the scam indicators and the cyber incident), `.env.example`.
2. `/api/analyze` on all 5 samples; print the JSON.
3. `/api/enrich` on the cyber article; show me the FlashpointBrief and tool calls.
4. Safety screening on all seed posts; show me which got flagged.
5. `/api/match`; show matches for the cyber article and the food bank article.
6. UI: article view, Flashpoint card, match panel, held-for-review.
7. "Post what you need/offer" + live screening + live re-match.
8. Caching, demo mode, error states, visual polish.
9. `README.md` (setup, Mermaid architecture diagram showing where Flashpoint MCP sits, how matching and screening work) and `DEMO.md`.

## DEMO.md (write at the end)
A 3–4 minute pitch script, timed:
1. Problem (20s): local news tells us what happened, rarely what we can *do*; community help networks are full of scams, especially right after a local breach.
2. Live demo (~2 min): paste the cyber incident article → Flashpoint intelligence card → action items → neighbor matches → a judge posts an offer and it matches → a scam post with a known-bad link gets held by Flashpoint. Briefly show a non-cyber article to prove it generalizes.
3. How it works (30s): the pipeline slide with Flashpoint MCP highlighted.
4. Why now + scale (30s): LLMs read unstructured stories; MCP makes enterprise intel callable by agents; any local paper can embed this; Flashpoint coverage scales to any town.
Also include: a backup-demo-video checklist, and answers to 6 likely judge questions: privacy, how Flashpoint data is used responsibly, cold start, how this differs from Nextdoor/Craigslist, editorial independence, business model.

## Constraints
- Keep it simple. No extra frameworks, no auth, no vector DB.
- Put all prompts in `lib/prompts.ts` so I can tweak them quickly.
- Commit after each milestone with a clear message.
