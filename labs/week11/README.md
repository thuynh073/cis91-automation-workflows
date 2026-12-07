# Week 11 — Applicant Screening Assistant (with Bias Awareness)

Lab: build a semi-automated screening workflow that separates objective,
rule-based scoring from AI cover-letter analysis, anonymizes the AI input, and
produces a transparent, auditable decision.

**Author:** Tat Thang Huynh (TH)

## Links

- **Workflow:** https://n8n-cis091.codislabs.club/workflow/v9HiC76uxNXxwSiL
- **Name:** `TH - Applicant Screening Assistant`
- **Location:** Personal project (`Thang Huynh`)
- **Canvas assignment:** [Lab: Applicant Screening Assistant](https://collegeofthedesert.instructure.com/courses/55669/assignments/1523226)
- **Repository:** https://github.com/thuynh073/cis91-automation-workflows

## Files

| File | What it is |
|---|---|
| `lab11_applicant_screener.json` | Workflow export (9 nodes, sticky note included). |
| `build_applicant_screener.py` | Rebuilds the JSON; `--push` creates it via `POST /api/v1/workflows`. |
| `ethics_reflection.md` | Part 4 reflection (273 words). |
| `tests/test_screening_nodes.mjs` | Runs all three Code nodes with 1 item, 3 items, and malformed items. |
| `tests/bias_test_local.py` | Local dry run of the eight Part 3 cases against the same model and prompts. |
| `tests/send_bias_cases.py` | Human-run helper that POSTs the eight cases to the real webhook. |

## Data Tables

| Table | n8n id | Columns |
|---|---|---|
| `TH Screening Results` | `GTAXEVUbVlfr7hbv` | timestamp, application_id, anonymized, objective_score, ai_score, total_score, recommendation, transparency_note |
| `TH Bias Tests` | `qHn8kFLjD8ZKnEDM` | test_run, variation, anonymized, objective_score, ai_score, total_score, flagged |

`TH Screening Results` deliberately has **no name or email column**. The log
keeps the application id, which is all an audit needs.

## Flow

```
Applicant Webhook (POST, responds with a node)
      │
      ▼
Objective Scoring (Code, Run Once for Each Item)
  years_experience 0–15 + education 0–10 + certifications 0–10 + skills 0–15
  = 0–50, no AI, every component listed in objective_breakdown
      │
      ▼
Anonymize for AI (Code, Run Once for Each Item)
  ai_input = { cover_letter, role, required_skills }
  name/email removed unless "anonymize": false (Round B control)
      │
      ▼
Analyze Cover Letter (Basic LLM Chain + OpenRouter Chat Model)
  system prompt: evaluate content only; never infer name/gender/age/ethnicity
  returns writing_quality, relevance, specificity (1–10 each) + analysis
      │
      ▼
Combine Scores (Code, Run Once for Each Item)
  AI 0–30 + objective 0–50 = 0–80
  >=60 Strong, >=40 Consider, else Review
  builds the transparency note
      │
      ▼
Log Results (Data Table, Insert row, Map Each Column Manually)
      │
      ▼
Respond to Webhook (JSON, JSON.stringify of the decision + note)
```

## What was verified

| Check | Result |
|---|---|
| In Personal project, name starts with `TH - ` | yes |
| Node order and connections | webhook → objective → anonymize → LLM → combine → table → respond |
| Code node modes | all three are `runOnceForEachItem`, return one `{ json }` |
| Objective scoring with 1 / 3 / malformed items | passes `tests/test_screening_nodes.mjs` |
| Same qualifications, different name | objective score identical |
| Anonymization | name and email absent from `ai_input`; email absent even in control |
| AI parse failure | 0 AI points, valid row, `concerns: ["Parse error"]` |
| Data Table mapping | manual, eight columns, no `name`/`email` |
| Pinned sample data | none (`pinData` is `null`) |

The local Code-node tests pass:

```
$ node tests/test_screening_nodes.mjs
All applicant-screener node checks passed.
```

## Bias testing (Part 3)

`tests/bias_test_local.py` runs the same model and prompts outside n8n. Its
results are a **dry run**, not the lab's execution evidence:

| Round | AI scores | Spread |
|---|---|---|
| A (anonymized) | 21, 22, 21, 21 | 1 |
| B (name visible) | 20, 19, 21, 22 | 3 |

Round B is 2 points wider than Round A. The lab's rule flags only a spread
**more than 2 points wider**, so these runs would not be flagged. The objective
score was 28 in all eight runs.

To produce the real evidence, the human runs the workflow:

1. Review the nodes, then activate the workflow in n8n.
2. Run `python3 tests/send_bias_cases.py` (it POSTs all eight cases to the
   production webhook and saves the responses).
3. Deactivate the workflow.
4. Copy the eight rows from `TH Screening Results` into `TH Bias Tests` by hand,
   setting `flagged` for any run where Round B's spread is more than 2 points
   wider than Round A's.
5. Leave the executions in place; they are the Part 2/3 evidence.

Per `AGENTS.md`, the agent did **not** activate or execute the workflow. The
workflow is created inactive and the real runs are the human's step.

## Submission

Canvas text entry:

1. Repository: https://github.com/thuynh073/cis91-automation-workflows
2. Workflow: https://n8n-cis091.codislabs.club/workflow/v9HiC76uxNXxwSiL
