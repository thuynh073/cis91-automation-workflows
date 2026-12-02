# Week 09 — Automated Content Pipeline (Human-in-the-Loop)

Lab: AI drafts a blog post from a content brief, a human approves or rejects it
through a signed resume link, and both outcomes are logged to n8n Data Tables.
This is the Level 4 autonomy **Approver** pattern: the machine does the work, the
human keeps the decision.

**Author:** Tat Thang Huynh (TH)

## Links

- **n8n workflow:** https://n8n-cis091.codislabs.club/workflow/2t75hpv0dc4NhDpC
- **Production webhook:** `POST https://n8n-cis091.codislabs.club/webhook/th-content-brief`
- **Repository:** https://github.com/thuynh073/cis91-automation-workflows

## Files

| File | What it is |
|---|---|
| `content-pipeline.json` | The workflow, exported from n8n (12 nodes, connections, settings). |
| `tests/test1-*.json` | Approved flow: brief + approval decision. |
| `tests/test2-*.json` | Rejected flow: brief + rejection decision. |
| `tests/test3-brief-mixed.json` | Third, deliberately different brief (energetic/playful). |
| `tests/test4-brief-waiting.json` | Fourth brief, left unanswered so a run stays **Waiting**. |
| `../../build_content_pipeline.py` | Regenerates the workflow JSON (prints to stdout). |

## Workflow

```
Content Brief (Webhook, POST /th-content-brief, respond with Respond node)
      │
      ▼
Generate Draft (Basic LLM Chain) ── OpenRouter Chat Model
      │                            (deepseek/deepseek-v4.1-flash-1017, temp 0.4)
      ▼
Validate Draft (Code, Run Once for Each Item)   ← strips ``` fences, checks 4 rules
      ▼
Review Package (Set: review_id, headline, full_draft, quality_passed,
      │              quality_issues, topic, target_audience, resume_url)
      ▼
Acknowledge Brief (Respond to Webhook, JSON)    → returns resume_url to caller
      ▼
Await Review (Wait — Resume: On Webhook Call, POST)     ← execution sits in Waiting
      ▼
Check Decision (If: {{ $json.body.decision }} equals "approve")
   true ├──────────────► Approved (Set)  ──► Log Published  ──► TH Published
        └── false ─────► Rejected (Set)  ──► Log Rejected   ──► TH Rejected
```

| Node | Type | Config |
|---|---|---|
| Content Brief | Webhook | `POST /th-content-brief`, Respond: Using 'Respond to Webhook' Node |
| Generate Draft | Basic LLM Chain | System prompt from the lab, brief pulled from `$json.body.*` |
| OpenRouter Chat Model | Chat Model | `deepseek/deepseek-v4.1-flash-1017`, temperature `0.4`, credential `TH OpenRouter` |
| Validate Draft | Code | **Run Once for Each Item**; lab code verbatim — strips Markdown fences, checks headline length / ≥2 key points / intro / conclusion |
| Review Package | Set | 8 fields; `resume_url` = `{{ $execution.resumeUrl }}`; *Include Other Input Fields* **off** |
| Acknowledge Brief | Respond to Webhook | JSON body with `review_id`, `headline`, `quality_issues`, `resume_url`, `message` |
| Await Review | Wait | Resume: **On Webhook Call**, HTTP Method `POST` |
| Check Decision | If | `{{ $json.body.decision }}` equals `approve` — output 0 true, output 1 false |
| Approved / Rejected | Set | `status` = `published` / `rejected`, timestamp from `$now.toISO()`, reviewer + feedback from `$json.body`; *Include Other Input Fields* **off** |
| Log Published / Log Rejected | Data Table | Insert row, Map Automatically |

The decision branch reads the draft back through
`$('Review Package').item.json.*` — that is why the handler lives in the same
workflow instead of a second one. A separate handler would have to look up the
paused run's data again.

## Data Tables

| Table | ID | Columns |
|---|---|---|
| `TH Published` | `frhFHUYqTgPGNKYo` | `review_id`, `headline`, `status`, `published_at` (date), `approved_by`, `feedback` |
| `TH Rejected` | `IRf11TIzHr74oQ9p` | `review_id`, `headline`, `status`, `rejected_at` (date), `rejected_by`, `feedback` |

Column names match the Set node output character-for-character so *Map
Automatically* works. *Include Other Input Fields* is off on both Set nodes —
an extra field such as `body` has no column and would fail the insert.

## Test runs

All four runs hit the **Production** URL of the published workflow.

| # | Brief (topic / tone / audience / words) | Review ID | Quality check | Decision | Execution |
|---|---|---|---|---|---|
| 1 | How n8n saves small businesses time / friendly and practical / non-technical owners / 250 | `REV-20261201-195017` | passed, no issues | **approve** → `TH Published` | 4060 |
| 2 | n8n queue mode architecture / formal and highly technical / enterprise DevOps / 300 | `REV-20261201-195133` | passed, no issues | **reject** → `TH Rejected` | 4063 |
| 3 | Five spreadsheets to automate this week / energetic, a little playful / freelance designers / 200 | `REV-20261201-195150` | passed, no issues | **approve** → `TH Published` | 4064 |
| 4 | Why your invoice follow-up emails write themselves / confident and reassuring / independent consultants / 220 | `REV-20261201-195156` | passed, no issues | *(none — left* **Waiting** *)* | 4065 |

### Test 1 — full approved flow

```bash
curl -X POST https://n8n-cis091.codislabs.club/webhook/th-content-brief \
  -H 'Content-Type: application/json' \
  -d @tests/test1-brief-approved.json
```

```json
{
  "review_id": "REV-20261201-195017",
  "headline": "How n8n Saves Small Businesses Time (Without Needing a Tech Team)",
  "quality_issues": "None",
  "resume_url": "https://n8n-cis091.codislabs.club/webhook-waiting/4060?signature=...",
  "message": "Content generated and queued for review."
}
```

The run then sat in **Waiting** (visible in Executions) until the approval was
POSTed to its own `resume_url`:

```bash
curl -X POST "$resume_url" -H 'Content-Type: application/json' \
  -d @tests/test1-decision-approve.json
```

Execution 4060 → **Succeeded**, and `TH Published` gained a row:
`REV-20261201-195017`, `status=published`, `approved_by=Tat Thang Huynh`.

### Test 2 — full rejected flow

A new brief produced a new `review_id` and its own `resume_url`
(`.../webhook-waiting/4063?signature=...`). Posting
`{"decision":"reject", ...}` instead of an approval took the **false** branch:
the execution succeeded and `TH Rejected` gained
`REV-20261201-195133` (`status=rejected`, feedback *"Tone is too formal for our
audience, needs revision"*), while `TH Published` stayed untouched.

### Test 3 — different brief, different output

The playful brief produced a visibly different voice — five concrete spreadsheet
ideas written for designers ("*…stop chasing clients like a polite debt
collector*") versus the patient, practical tone of Test 1 and the dense
architecture prose of Test 2. Approved by the same human reviewer.

### Quality check in action

Every run passed with `issues: []`. The Code node is the gate that would have
caught a malformed draft: if the model returns prose instead of JSON, the
`JSON.parse` throws, the draft falls back to `headline: 'Parse Error'` with no
key points, and the reviewer sees the failure reason in `quality_issues` before
deciding.

## Execution history on the server

| Execution | Status | What it was |
|---|---|---|
| 4059 | error | First attempt — `TH OpenRouter` credential had an **expired** API key. Fixed by updating the credential; left in place rather than deleted. |
| 4060 | success | Test 1, approved (published row written). |
| 4061 | canceled | Superseded run, stopped after fixing the If-branch wiring (see below). |
| 4062 | canceled | Superseded run, stopped after the `TH Rejected` table was recreated. |
| 4063 | success | Test 2, rejected (rejected row written). |
| 4064 | success | Test 3, approved (second published row). |
| 4065 | **waiting** | Test 4 — deliberately left paused for review. |

## Notes / lessons

- **Both branches fired at first.** The If node was wired as
  `"main": [[Approved, Rejected]]` — one output with two targets — so an
  approval also wrote a `rejected` row. An If node needs
  `"main": [[Approved], [Rejected]]`: output 0 is true, output 1 is false.
  `TH Rejected` was recreated empty after the fix and Test 2 re-run, so the
  table now holds only genuine rejections.
- **The resume URL is per execution** and is signed. It comes from
  `$execution.resumeUrl` while the run is still executing — that is why the
  Respond to Webhook node returns it *before* the Wait node pauses the run.
- **The webhook body is nested.** A Webhook node emits the whole HTTP request,
  so brief fields live under `$json.body.*`; the same is true for the reviewer's
  decision after the Wait node resumes.
- **Publish before testing.** The runs above went to the production
  `/webhook/th-content-brief` URL of the published workflow, which is also what
  keeps a run waiting after the editor is closed.
- No credentials are stored in this repo. The n8n API key comes from
  `N8N_API_KEY` (see `AGENTS.md`); `content-pipeline.json` contains node
  parameters, the OpenRouter credential ID/name, and the Data Table IDs only.
