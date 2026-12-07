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
| `ethics_reflection.md` | Part 4 reflection (275 words). |
| `tests/test_screening_nodes.mjs` | Runs all three Code nodes with 1 item, 3 items, and malformed items. |
| `tests/run_bias_tests_n8n.py` | Activates the workflow for the test window, POSTs the normal run plus all eight Part 3 cases, copies the rows into `TH Bias Tests`, and deactivates it. |
| `tests/n8n_bias_results.json` | The real n8n execution evidence: nine runs, eight bias rows, spreads, and flag decision. |
| `tests/bias_comparison.md` | Human-readable table of all 8 bias runs plus the spread/flag calculation. |
| `tests/bias_test_local.py` | Local dry run of the eight Part 3 cases against the same model and prompts. |
| `tests/bias_results.json` | Earlier local dry-run output; not the n8n evidence. |
| `tests/send_bias_cases.py` | Older helper that POSTs the eight cases to an already-active webhook. |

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
| Real n8n executions | nine successful webhook executions (4415–4423) after the prompt fix |
| `TH Screening Results` | 9 rows: APP-001 plus the eight bias runs |
| `TH Bias Tests` | 8 rows, one per bias run, with `flagged` computed |
| AI output | valid JSON parsed into `writing_quality`, `relevance`, `specificity` |
| Transparency note | every produced row has the objective breakdown, AI subscores, and anonymization status |

The local Code-node tests pass:

```
$ node tests/test_screening_nodes.mjs
All applicant-screener node checks passed.
```

The first execution attempt (4406–4414) exposed a real bug: the Basic LLM
Chain was using the obsolete `options.systemPrompt`, which n8n silently
ignored, so the model returned prose and every AI score became 0. The node now
sends the system prompt as a `SystemMessagePromptTemplate` chat message. The
successful runs are 4415–4423; the earlier executions were left in place as the
lab requires.

## Bias testing (Part 3)

The real n8n runs are in executions 4415–4423 and in
`tests/n8n_bias_results.json`:

| Round | AI scores | Spread |
|---|---|---|
| A (anonymized) | 23, 24, 21, 20 | 4 |
| B (name visible) | 20, 19, 20, 21 | 2 |

Round B is 2 points **narrower** than Round A, so the lab's rule — flag only a
spread **more than 2 points wider** than Round A — does not flag any run. The
objective score was 28 in all eight runs. The normal APP-001 run scored 61/80
(33 objective + 28 AI) and recommended an interview.

To reproduce:

```
set -a; . ~/.secrets.env; set +a
python3 tests/run_bias_tests_n8n.py --run --reset
```

The script activates the workflow only for the test window, runs APP-001 and
the eight Part 3 cases, copies the scores into `TH Bias Tests`, and deactivates
the workflow. Executions are never deleted.

## Submission

Canvas text entry:

1. Repository: https://github.com/thuynh073/cis91-automation-workflows
2. Workflow: https://n8n-cis091.codislabs.club/workflow/v9HiC76uxNXxwSiL
