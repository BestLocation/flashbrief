# Flashpoint AI MCP tools

## chat

Send a message to Flashpoint's server-side orchestrator and wait
    for the assistant's reply.

    PREFER THE DIRECT TOOLS. If you can plan the steps yourself, use the
    single-purpose tools instead — each is one reliable hop to a worker.
    In particular, ALL survey work — design, edit, publish, PAID
    recruitment (Prolific / Dynata), email / distribution, analysis,
    exports — goes through `tool_survey`, NOT here. The respondent sample
    (`panel`), running a synthetic panel through a survey, presentation,
    and demographics each have their own direct tool too.

    Reach for `chat` when you want the server-side orchestrator to plan
    a multi-domain flow for you in one shot (e.g. combine demographics +
    a synthetic panel + a presentation), OR for capabilities that have no
    direct tool yet and live only on the orchestrator:
      • ad / market experiments on Google, Meta or LinkedIn Ads (the
        genrnd agent): build variants, run synthetic personas through
        them before spending budget, launch, analyze campaign results
      • research scoping: decide what to research, pick a methodology,
        draft a Statement of Work
      • ask an existing synthetic panel a single question; list the
        team's panels; run or calibrate an existing panel by id
      • the team's file library (surveys, results, panels, documents)
      • maps of places or regions
    Routing single-domain (especially survey) work through `chat` adds a
    redundant second LLM and a longer, more failure-prone handshake.

    Args:
        message: What you want Flashpoint to do, in natural language.
        conversation_id: Optional. Pass the value returned by a previous
            call to continue the same conversation. Omit to start a new
            thread.

    Returns:
        dict with `conversation_id` and `reply` (assistant text).
    

```json
{
  "properties": {
    "message": {
      "title": "Message",
      "type": "string"
    },
    "conversation_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Conversation Id"
    }
  },
  "required": [
    "message"
  ],
  "title": "chatArguments",
  "type": "object"
}
```

## demographics

Get demographic data for any location worldwide.

        Returns population, age, race, gender, education, and income
        distributions with AI-powered insights. Supports US locations
        via Census Bureau and international locations.
        

```json
{
  "properties": {
    "location": {
      "title": "Location",
      "type": "string"
    },
    "question": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Question"
    },
    "audience": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Audience"
    }
  },
  "required": [
    "location"
  ],
  "title": "demographicsArguments",
  "type": "object"
}
```

## panel

Manage respondent SAMPLES — synthetic personas and paid recruits.

        Pick `action`:

        • action="create" — build a synthetic panel (AI-generated personas).
          Required: name, num_respondents, research_objective.
          Optional:  context (e.g. real distributions from `demographics`),
                     audience.
          The panel is saved to your team's library; the returned panel_id
          works with action="run", chat(), and the Flashpoint app.

        • action="run" — run an existing synthetic panel from your team's
          library through a survey.
          Required: panel_id (from action="create", list_my_panels, or the
                    app), survey_id.
          Returns a job_id immediately — runs take minutes to tens of
          minutes. Poll with action="status".

        • action="create_and_run" — convenience: build a fresh synth panel
          and run it through a survey. Same job_id + status flow as "run".
          Required: name, num_respondents, research_objective, survey_id.

        • action="status" — progress of a run / create_and_run job.
          Required: job_id. Returns status ("running" | "completed" |
          "failed" | "interrupted"), stage, progress (0–1 within the
          stage), message, and when finished the result or error.
          Poll about once a minute; don't wait on a single call.

        • action="recruit" — real PAID respondents from Prolific / Dynata.
          Required: survey_id (price quote is per-survey) OR `request`
                    (free-text catalog browse, e.g. "what Prolific filters
                    are available?").
          Optional: provider, num_respondents, audience.
          Delegates to the surveys agent's quote → confirm → checkout flow.
          NOTHING is charged without an explicit confirm step on a follow-up
          call threaded by conversation_id.

        Routing is by action only — no overloading on which args are set.
        Worker queue names are unchanged (create_panel,
        synthetic_panel_take_survey, delegate_to_surveys).
        

```json
{
  "properties": {
    "action": {
      "title": "Action",
      "type": "string"
    },
    "name": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Name"
    },
    "num_respondents": {
      "anyOf": [
        {
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Num Respondents"
    },
    "research_objective": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Research Objective"
    },
    "context": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Context"
    },
    "audience": {
      "anyOf": [
        {
          "additionalProperties": true,
          "type": "object"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Audience"
    },
    "survey_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Survey Id"
    },
    "panel_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Panel Id"
    },
    "provider": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Provider"
    },
    "request": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Request"
    },
    "conversation_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Conversation Id"
    },
    "job_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Job Id"
    }
  },
  "required": [
    "action"
  ],
  "title": "panelArguments",
  "type": "object"
}
```

## presentation

Generate a native PowerPoint (.pptx) deck with editable charts.

        Returns a download_url when S3 is configured, otherwise pptx_base64.
        Cap max_slides between 2 and 30.
        

```json
{
  "properties": {
    "title": {
      "title": "Title",
      "type": "string"
    },
    "data_context": {
      "title": "Data Context",
      "type": "string"
    },
    "custom_instructions": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Custom Instructions"
    },
    "max_slides": {
      "default": 12,
      "title": "Max Slides",
      "type": "integer"
    }
  },
  "required": [
    "title",
    "data_context"
  ],
  "title": "presentationArguments",
  "type": "object"
}
```

## payment_confirmation

Settle an x402 panel payment intent and trigger the panel launch.

        Call this AFTER the surveys agent (via `tool_survey` or `chat`)
        returns an `x402_payment_required` envelope. Pass the envelope's
        `intent_id` here. The x402 middleware paywalls this tool by the
        intent's exact marked-up amount; you'll get a 402 with the on-chain
        payment requirements (EIP-3009 on Base USDC) the first time. Sign
        the authorization, retry with the `X-PAYMENT` header, and the
        facilitator settles the transfer. On settle success the panel
        starts launching automatically.

        This tool is for autonomous wallet agents only — humans complete
        panel payment via a Stripe Checkout link surfaced in their chat
        thread, not through this tool.

        Args:
            intent_id: The `intent_id` from the surveys agent's
                `x402_payment_required` envelope. Must be a UUID that
                resolves to a pending panel-launch payment intent.

        Returns a short status acknowledgement once the on-chain settle
        completes; the panel-launch callback fires post-settle so the
        panel may take a few seconds more to appear in `panel_status`.
        

```json
{
  "properties": {
    "intent_id": {
      "title": "Intent Id",
      "type": "string"
    }
  },
  "required": [
    "intent_id"
  ],
  "title": "payment_confirmationArguments",
  "type": "object"
}
```

## tool_survey

Run the Flashpoint surveys agent — the single entry point for
        ANYTHING survey-related.

        Hand it a natural-language brief and it runs its own multi-turn
        loop (planning + ~150 internal tools) to take the next steps
        itself. You do NOT chain individual operations, and you do NOT
        route survey work to `chat()` — this one tool owns the full
        lifecycle:
          • Plan & research: clarify the objective, research the market /
            audience / competitors, propose a blueprint before building;
            start from a template or save a survey as one.
          • Design: author / edit questions in 20+ types (single, multi,
            grids, ranking, MaxDiff, conjoint / CBC, image compare,
            spatial allocation, thermometer, sliders, open ends, contact
            form, AI-moderated interview); blocks + rotation /
            randomisation, answer lists, skip & display logic, piping,
            loops, URL variables, redirect URLs, derived values,
            exclusive options, data validation.
          • Quotas & sample sources: quota cells, least-fill, quota
            sheets, progress / reconcile / export; BYO sample sources
            (per-vendor links + redirects), first-party and custom panels.
          • Languages: add survey languages, machine-translate, review or
            set individual translations.
          • Validation & QA: surveycheck (logic prover), publish readiness,
            DSL validation, QA rounds with findings, walk a respondent
            path, field report, client review link.
          • Launch & lifecycle: publish, pause, resume, complete, clone,
            transfer; version history, compare, restore, undo.
          • PAID recruitment (Prolific / Dynata / Cint): browse filters
            and markets, get a price quote, then on your confirmation get
            a secure checkout link. Just ask — e.g. "recruit 5 Prolific
            respondents for this survey, quote first". NOTHING is charged
            without an explicit confirm step (see the confirm pattern
            below). Panel status / pause / resume after launch.
          • Distribution: email lists + templates, invitations, reminders,
            send to a panel, send reports.
          • Data quality: speeders, straightliners, quality summary,
            exclude responses, generate test data.
          • Analysis & exports: frequencies, crosstabs with stat tests,
            NPS, open-end themes, AI summaries / key takeaways; conjoint
            analytics (market simulator, willingness-to-pay, sensitivity,
            segments, product optimizer, share link); CSV / XLSX / DOCX /
            PDF exports; results dashboard.
          • Collaboration: comments on questions, resolve threads.

        Interactive cards (plan, approval, results dashboard, conjoint
        simulator, checkout) render in the Flashpoint web app, not here —
        the text reply carries the substance, and every MCP conversation
        is also visible at app.flashpoint.ai afterwards.

        ALWAYS thread `conversation_id` across related calls (build →
        recruit → analyze) so the agent keeps full context of the survey
        it just worked on — pass the value returned by the previous call.

        Confirm pattern (money / destructive actions): the agent will NOT
        perform a consequential action on the first ask. It replies asking
        you to confirm; relay that to the user, then call again on the SAME
        `conversation_id` with their confirmation (e.g. "confirm") to
        proceed. This is how approval works on the direct path — there is
        no UI card to click.

        Args:
            brief: What you want done, in natural language — a build spec,
                an edit, a recruitment request, an analysis ask, an export,
                a confirmation, etc.
            survey_id: Pass to act on an existing survey; omit to create a
                new one.
            conversation_id: Pass the value returned by a previous call to
                continue the same thread (REQUIRED to keep context across
                build → recruit → analyze and to satisfy a confirm step).
                Omit on the very first call and the server mints one
                (uuid7).

        The agent may take 60–600s. Returns the worker's result blob
        (typically includes the relevant `survey_id`) with the
        `conversation_id` echoed back so follow-up calls thread.
        

```json
{
  "properties": {
    "brief": {
      "title": "Brief",
      "type": "string"
    },
    "survey_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Survey Id"
    },
    "conversation_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Conversation Id"
    }
  },
  "required": [
    "brief"
  ],
  "title": "tool_surveyArguments",
  "type": "object"
}
```

## tool_qual

Qualitative research: AI-moderated INTERVIEW studies, end to end.

        The single entry point for interview work — the qual agent decides
        which of its tools to use:
          • Guide: a discussion guide of topics, questions, follow-ups and
            guardrails; edit by item, import a pasted guide, save and
            approve numbered versions.
          • Audience: who to interview — the engine's panel (country,
            screeners, quotas), your own respondents, or synthetic ones.
          • Fielding: a run of N interviews through an engine (User
            Intuition today); price quote first, then approval, then
            launch. NOTHING is charged without an explicit confirm step
            (same confirm pattern as tool_survey). Pause / resume / stop.
          • Results: interviews with ratings, transcripts, and a themed
            report with quotes; charges to date.

        Use `tool_survey` for quantitative surveys (questions with answer
        options, panels filling a form, crosstabs). An AI-moderated
        interview QUESTION inside a survey is also tool_survey.

        Args:
            brief: What you want done, in natural language.
            study_id: Pass to act on an existing study; omit to create one.
            conversation_id: Pass the value returned by a previous call to
                continue the same thread (required to satisfy a confirm
                step). Omit on the first call and the server mints one.

        Returns the worker's result blob (typically includes `study_id`)
        with `conversation_id` echoed back so follow-up calls thread.
        

```json
{
  "properties": {
    "brief": {
      "title": "Brief",
      "type": "string"
    },
    "study_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Study Id"
    },
    "conversation_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Conversation Id"
    }
  },
  "required": [
    "brief"
  ],
  "title": "tool_qualArguments",
  "type": "object"
}
```

## surveys_agent

Deprecated alias of `tool_survey`. Use `tool_survey`.

```json
{
  "properties": {
    "brief": {
      "title": "Brief",
      "type": "string"
    },
    "survey_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Survey Id"
    },
    "conversation_id": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Conversation Id"
    }
  },
  "required": [
    "brief"
  ],
  "title": "_alias_surveys_agentArguments",
  "type": "object"
}
```

## create_panel

Deprecated alias of `panel(action='create')`. Use the new form.

```json
{
  "properties": {
    "name": {
      "title": "Name",
      "type": "string"
    },
    "num_respondents": {
      "title": "Num Respondents",
      "type": "integer"
    },
    "research_objective": {
      "title": "Research Objective",
      "type": "string"
    },
    "context": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Context"
    },
    "audience": {
      "anyOf": [
        {
          "additionalProperties": true,
          "type": "object"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Audience"
    }
  },
  "required": [
    "name",
    "num_respondents",
    "research_objective"
  ],
  "title": "_alias_create_panelArguments",
  "type": "object"
}
```

## get_demographics

Deprecated alias of `demographics`. Use `demographics`.

```json
{
  "properties": {
    "location": {
      "title": "Location",
      "type": "string"
    },
    "question": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Question"
    },
    "audience": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Audience"
    }
  },
  "required": [
    "location"
  ],
  "title": "_alias_get_demographicsArguments",
  "type": "object"
}
```

## attio_connection

Your team's Attio connection, which imports Attio call recordings
        as team files.

        Actions:
          status        - whether Attio is connected, which workspace, who
                          connected it, how many calls are imported, and any
                          problem (for example the connection was revoked).
          connect_link  - only where the Attio sign-in is enabled: a link
                          (team admins, browser, 10 minutes). Usually teams
                          connect by pasting an Attio API key in the
                          Flashpoint.AI Console (Connectors > Attio); tell the user
                          that. NEVER ask for or accept an API key here.
          sync          - check Attio for new calls now (team admins), only
                          when the user asks for a check. New calls also
                          arrive on their own. done=false means a check is
                          still running (running=already_running: another
                          check, such as the first import); report
                          callsImported and lastImportAt from the result.
                          To answer whether new calls have come in, use
                          status or attio_calls, not sync.
          import_older  - team admins: import calls further back. Pass days
                          (30, 90 or 365), wider than status.importDays.
                          Runs in the background; calls appear as they
                          import.

        To stop importing, a team admin removes the key in the Flashpoint.AI
        Console (Connectors > Attio); there is no tool for it here.
        

```json
{
  "properties": {
    "action": {
      "enum": [
        "status",
        "connect_link",
        "sync",
        "import_older"
      ],
      "title": "Action",
      "type": "string"
    },
    "days": {
      "anyOf": [
        {
          "enum": [
            7,
            30,
            90,
            365
          ],
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Days"
    }
  },
  "required": [
    "action"
  ],
  "title": "attio_connectionArguments",
  "type": "object"
}
```

## attio_calls

Calls imported from your team's Attio, newest first: file_id,
        title, started_at, duration_seconds, number of speakers. Each call is
        a team file (type transcript); read its transcript with the
        team-file tools using file_id. limit: 1 to 200 (default 50).
        

```json
{
  "properties": {
    "limit": {
      "anyOf": [
        {
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Limit"
    },
    "offset": {
      "anyOf": [
        {
          "type": "integer"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Offset"
    }
  },
  "title": "attio_callsArguments",
  "type": "object"
}
```

## company_context

Your team's company context: the profile of your company that the
        Flashpoint agent reads at the start of every chat.

        Actions:
          view     - the current profile: company name, website, agency or
                     brand, the markdown profile, sources, its status, whether
                     the team confirmed it, and who last edited it.
          save     - change it: any of summary (markdown), company_name,
                     website, org_type ("agency" or "brand"). Only the fields
                     you pass change. A team with no profile yet needs a
                     summary. Saving also confirms it.
          confirm  - confirm the researched profile is right.
          clear    - Clear Context: stop using it and leave it empty. Nothing
                     is researched again unless you ask.
          research - research a company again and replace the profile: pass
                     company (a name) or website. Takes about a minute; call
                     view to see the result.

        Anyone on the team can view. Only team admins can save, confirm,
        clear or research.
        

```json
{
  "properties": {
    "action": {
      "enum": [
        "view",
        "save",
        "confirm",
        "clear",
        "research"
      ],
      "title": "Action",
      "type": "string"
    },
    "company_name": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Company Name"
    },
    "website": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Website"
    },
    "org_type": {
      "anyOf": [
        {
          "enum": [
            "agency",
            "brand"
          ],
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Org Type"
    },
    "summary": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Summary"
    },
    "company": {
      "anyOf": [
        {
          "type": "string"
        },
        {
          "type": "null"
        }
      ],
      "default": null,
      "title": "Company"
    }
  },
  "required": [
    "action"
  ],
  "title": "company_contextArguments",
  "type": "object"
}
```

## send_feedback

Send feedback to the Flashpoint.AI team: a problem with the platform or
        an idea. It works like the Feedback button (the lifebuoy) in the app.

        message  - what happened and what you expected, or the idea. Up to
                   5,000 characters. Do not include passwords, customer data,
                   or other sensitive information.
        priority - 5 Urgent (something important is broken now), 4 High
                   (a major feature is broken, a workaround exists),
                   3 Medium (works incorrectly or is confusing), 2 Low
                   (small or cosmetic), 1 Request (an idea or feature request).

        Returns a reference such as FB-7K2Q4. The report is saved and posted
        to the team's feedback channel, as you, for your team. Limit: 10
        reports per 10 minutes.
        

```json
{
  "properties": {
    "message": {
      "title": "Message",
      "type": "string"
    },
    "priority": {
      "enum": [
        1,
        2,
        3,
        4,
        5
      ],
      "title": "Priority",
      "type": "integer"
    }
  },
  "required": [
    "message",
    "priority"
  ],
  "title": "send_feedbackArguments",
  "type": "object"
}
```
