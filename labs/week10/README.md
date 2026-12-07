# Week 10 — Drive n8n with an Agent

Lab: switch roles — write the rules, let pi build and test a workflow on the
course n8n server, then review it like an engineer, run it for real, and
document the result on the canvas.

**Author:** Tat Thang Huynh (TH)

## Links

- **Workflow:** https://n8n-cis091.codislabs.club/workflow/JkMj7d2wiLQ3kKuZ
- **Name:** `TH - Agent Built Joke Formatter`
- **Location:** Personal project (`Thang Huynh`)
- **Canvas assignment:** [Lab: Drive n8n with an Agent](https://collegeofthedesert.instructure.com/courses/55669/assignments/1562837)
- **Repository:** https://github.com/thuynh073/cis91-automation-workflows

## Files

| File | What it is |
|---|---|
| `agent-built-joke-formatter.json` | Workflow export (5 nodes, sticky note included). |
| `joke.json` | Two-part joke fixture served over HTTPS from this repo. |
| `build_agent_joke_formatter.py` | Rebuilds the JSON; `--push` creates it via `POST /api/v1/workflows`. |
| `tests/test_format_joke.mjs` | Runs the Code node's JavaScript the way n8n runs it (1 item, 3 items, error item). |
| `execution-proof.png` | Executions-tab screenshot: success, real joke, `joke_text`. |
| `../../AGENTS.md` | The rules the agent works under (lab Part 5, Step 1). |

## Flow

```
When clicking ‘Execute workflow’ (manual trigger)
      │
      ▼
Get Random Joke (HTTP GET https://raw.githubusercontent.com/thuynh073/cis91-automation-workflows/main/labs/week10/joke.json)
  retry 3×, 2 s apart, continue with regular output on failure
      │
      ▼
Format Joke (Code, Run Once for Each Item)
  setup + punchline/delivery → joke_text, plus joke_source
      │
      ▼
Add built_by (Edit Fields: built_by = "pi agent", keep other fields)
```

The Code node is **Run Once for Each Item** and returns one `{ json: ... }` per
input item, so three input items produce three output items. It also handles the
case where the joke API fails: `joke_text` becomes
`Joke API unavailable: no setup/punchline returned` and `joke_source` becomes
`fallback`, rather than inventing a joke.

## How the agent built it

- Driven by **pi** over the n8n public REST API (`X-N8N-API-KEY`). The
  instance-level MCP token was not configured in this environment, so the MCP
  endpoint (`/mcp-server/http`) answered 401 and the agent used the API instead.
- 17 tool calls, 9 errors recovered from: MCP 401; `POST /workflows/{id}/run`,
  `/execute`, `/test` → 405 and `/run` → 404 (the public API has no execute
  endpoint); `GET /rest/workflows` and `POST /rest/workflows/{id}/run` → 401
  (cookie-only); `GET /projects` → 403 (scope); one Cloudflare 403 on the
  create POST that succeeded when retried with curl.
- Cost: **$0.005** on the OpenRouter key for the whole session.

## What was verified (Part 6)

| Check | Result |
|---|---|
| In Personal project, name starts with `TH - ` | yes |
| Node order and connections | trigger → HTTP → Code → Edit Fields |
| Code node mode matches the code | `runOnceForEachItem`, returns `{ json }` |
| Works with 3 input items | yes — `tests/test_format_joke.mjs` |
| Works when the API fails | yes — fallback `joke_text` / `joke_source` |
| Pinned sample data | none (`pinData` is `null`) |

**Found during review:** `official-joke-api.appspot.com` returned **HTTP 503**
for every call during the session, and the course n8n server's DNS could not
resolve JokeAPI, icanhazdadjoke, or Chuck Norris (`getaddrinfo EAI_AGAIN`).
`raw.githubusercontent.com` was reachable, so the HTTP Request now reads
`labs/week10/joke.json` from this repo — a real two-part joke with `setup` and
`punchline`. The Code node accepts either `punchline` or `delivery`, and the
fallback path still covers a failed request.

## The human part

The lab reserves the real run for a person: the agent is not allowed to execute
a workflow for real. After reviewing the nodes, open the workflow in n8n and
click **Execute workflow**, then check the **Executions** tab. The submitted
execution is a real manual run showing the real HTTP request (no pinned data),
`Format Joke` output with `joke_text`, and `built_by = "pi agent"`.

## Submission

The assignment asks for the workflow URL and an execution screenshot.

- **Workflow:** https://n8n-cis091.codislabs.club/workflow/JkMj7d2wiLQ3kKuZ
- **Execution proof:** `execution-proof.png` (Executions tab, ID #4430)
