# FlashBrief: 3.5-minute demo script

**One line:** FlashBrief gives a small newsroom the audience research only big outlets can afford, and it
checks its own AI against real residents and public data before a reporter relies on it.

## Before you present (10 minutes)
- [ ] `streamlit run app.py`, open the winter-heating story, click through all four tabs once.
- [ ] Confirm the **Early read** tab shows "7 MCP tool calls" and the **Reality check** tab shows the charts.
- [ ] Keep the wallet caps at $0 for the demo. Everything shown is cached, so nothing needs to be paid live.
- [ ] Have the browser at full width (charts get cramped in a narrow window).
- [ ] Record a backup video of this exact run. If the venue Wi-Fi fails, play it.

## Script

**1. Problem (25s).** "Local papers like The Berkshire Eagle cover stories like heating costs without
knowing what residents actually think. Big outlets buy polls; small ones guess. And AI tools that
*simulate* residents are tempting, but nobody knows when to trust them."

**2. One box, to a story (20s).** Sidebar → *New story* → paste one sentence about heating costs →
*Create story from this*. "Claude works out the towns, the open questions, and the setup. No forms."
(For safety, you can open the pre-built story instead and mention this step.)

**3. Early read through Flashpoint (50s).** Tab 1. Point at the yellow banner: *synthetic, not real
residents*. Open the **Flashpoint AI activity** panel. "Claude drives Flashpoint's MCP server:
Census demographics for three towns, builds the survey, creates and runs a synthetic panel of 20
residents modeled on that data. Seven tool calls, about $1.75, paid in USDC from a wallet with a hard
per-call and per-session cap. The server only gets paid after each tool succeeds."

**4. Real residents (25s).** Tab 2. "The same questions go out as a shareable form, English and
Spanish. Names and contact details are stripped before anything reaches the AI." (Optional: switch the
form to Español.) Note the blue banner: the 16 responses here are **fictional demo data**.

**5. The reality check, the moment that matters (60s).** Tab 3. "Here is what makes this different.
We line the synthetic panel up against real responses and public Census data." Point at the charts:
"The panel gets *cutbacks* right, 55% vs 56%, but badly understates how many people say costs went up a
lot, 15% against 50%, and it's three-quarters Pittsfield, so it doesn't represent the county." Read
the takeaway: *use with caution, don't cite its numbers.* "A tool that tells you where not to trust it is
a tool a newsroom can actually use."

**6. The brief (30s).** Tab 4. "Claude turns it all into a reporter's brief: the story in 30 seconds,
claims marked confirmed or contradicted against cited public data, themes with counts by town, the
synthetic section clearly labeled, leads to chase, questions for officials, a reader service box."

**7. Why it scales (15s).** "The coverage area is one config file. Any local paper can adopt it."

## Likely judge questions
- **Is the synthetic panel just made-up data?** Yes, by design: it's labeled everywhere and kept out of
  resident counts. Its job is to test the questions early, and the reality check measures how far to trust it.
- **How do you protect residents?** Names, emails and phone numbers are stripped before Claude sees
  anything. They exist only in the newsroom's raw table.
- **What stops runaway spending?** A per-call cap and a per-session cap in code; a call that would exceed
  either is refused before it can pay. Results are cached, so reruns are free.
- **Why not just use ChatGPT?** It can't reach Census-backed, calibrated panels or run an actual survey,
  and it won't tell you how far to trust itself against real data.
- **Business model?** Newsroom subscription, or per-story pricing; the cost to run one story is under $2.
- **Weakness you'd fix next?** More real responses (Flashpoint can recruit paid panels), calibrating the
  synthetic panel to real data, and a Census key to add heating-fuel shares by town.

## Be upfront about
- The demo's real responses are fictional demonstration data, labeled as such in the app.
- Hackathon prototype, not affiliated with or endorsed by The Berkshire Eagle.
