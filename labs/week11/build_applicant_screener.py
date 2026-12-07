#!/usr/bin/env python3
"""Build the CIS 91 Week 11 lab workflow: Applicant Screening Assistant.

The lab asks for a deliberately split design:

    Webhook -> Objective Scoring (no AI) -> Anonymize for AI
            -> Basic LLM Chain (cover letter only)
            -> Combine Scores + transparency report
            -> Data Table (TH Screening Results) -> Respond to Webhook

The two Data Tables were created through the public API first:

    TH Screening Results  GTAXEVUbVlfr7hbv
    TH Bias Tests         qHn8kFLjD8ZKnEDM

Usage:
    python3 build_applicant_screener.py            # write JSON
    python3 build_applicant_screener.py --push     # create via n8n API
    python3 build_applicant_screener.py --update ID  # replace an existing workflow

No secrets are stored in this file. `--push` reads N8N_API_KEY from the
environment (set -a; . ~/.secrets.env; set +a).
"""
import argparse
import json
import os
import pathlib
import subprocess
import sys
import uuid

BASE = "https://n8n-cis091.codislabs.club"
NAME = "TH - Applicant Screening Assistant"
WEBHOOK_PATH = "th-applicant-screening"

INITIALS = "TH"
SCREENING_TABLE_ID = "GTAXEVUbVlfr7hbv"
SCREENING_TABLE_NAME = f"{INITIALS} Screening Results"

OPENROUTER_CRED_ID = "W9uBPl8BObqfpjkn"  # TH OpenRouter
OPENROUTER_CRED_NAME = "TH OpenRouter"
MODEL = "deepseek/deepseek-v4.1-flash-1017"

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "lab11_applicant_screener.json"

uid = lambda: str(uuid.uuid4())


def conn(*targets):
    return {"main": [[{"node": t, "type": "main", "index": 0}] for t in targets]}


# ---------------------------------------------------------------------------
# Node 2: objective scoring. Rule-based only, no AI.
# ---------------------------------------------------------------------------
OBJECTIVE_CODE = r"""// Run Once for Each Item: read $json, return one object { json: {...} }
// The Webhook node puts the POSTed JSON under "body".
const body = $json.body || {};
const applicant = body && typeof body === "object" ? body : {};

let score = 0;
const breakdown = [];

// Experience (0-15 points)
const exp = Number(applicant.years_experience) || 0;
if (exp >= 5) { score += 15; breakdown.push("Experience: 15/15 (5+ years)"); }
else if (exp >= 3) { score += 10; breakdown.push(`Experience: 10/15 (${exp} years)`); }
else if (exp >= 1) { score += 5; breakdown.push(`Experience: 5/15 (${exp} years)`); }
else { breakdown.push("Experience: 0/15 (< 1 year)"); }

// Education (0-10 points)
const edu = String(applicant.education || "").toLowerCase();
if (edu.includes("master") || edu.includes("phd")) { score += 10; breakdown.push("Education: 10/10"); }
else if (edu.includes("bachelor")) { score += 7; breakdown.push("Education: 7/10"); }
else if (edu.includes("associate")) { score += 4; breakdown.push("Education: 4/10"); }
else { breakdown.push("Education: 0/10"); }

// Certifications (0-10 points, 2 each, max 5)
const certs = Array.isArray(applicant.certifications) ? applicant.certifications : [];
const certScore = Math.min(certs.length * 2, 10);
score += certScore;
breakdown.push(`Certifications: ${certScore}/10 (${certs.length} certs)`);

// Skills match (0-15 points)
const requiredSkills = ["n8n", "python", "api_integration", "sql", "javascript"];
const applicantSkills = (Array.isArray(applicant.skills) ? applicant.skills : [])
  .map((s) => String(s).toLowerCase());
const matchedSkills = requiredSkills.filter((s) => applicantSkills.includes(s));
const skillScore = Math.min(matchedSkills.length * 3, 15);
score += skillScore;
breakdown.push(`Skills: ${skillScore}/15 (matched: ${matchedSkills.join(", ") || "none"})`);

return {
  json: {
    ...applicant,
    objective_score: score,
    objective_max: 50,
    objective_breakdown: breakdown,
  },
};
"""

# ---------------------------------------------------------------------------
# Node 3: anonymization. Name/email never reach the AI unless this is a
# deliberately un-anonymized control run (Part 3 Round B).
# ---------------------------------------------------------------------------
ANONYMIZE_CODE = r"""// Run Once for Each Item: read $json, return one object { json: {...} }
const data = $json || {};

// Anonymized by default. For the bias-test control runs (Part 3), send
// "anonymize": false in the request so the AI can see the applicant's name.
const anonymize = data.anonymize !== false;

const ai_input = {
  cover_letter: String(data.cover_letter || ""),
  role: "Automation Specialist",
  required_skills: ["n8n", "workflow automation", "API integration"],
};
if (!anonymize) {
  ai_input.applicant_name = data.name;
}

return {
  json: {
    ...data,
    anonymized: anonymize,
    // Only ai_input goes into the AI prompt, never name or email
    // (unless this is a control run).
    ai_input,
  },
};
"""

# ---------------------------------------------------------------------------
# Node 5: combine the rule-based and AI scores, explain the result.
# ---------------------------------------------------------------------------
COMBINE_CODE = r"""// Run Once for Each Item: read $json, return one object { json: {...} }
// The LLM node outputs only { text }, so applicant data comes from the
// Anonymize node and the AI reply from this node's own input.
const data = $('Anonymize for AI').item.json;
const aiResponse = String($json.text || "");

let aiScore = 0;
let aiAnalysis = {};

try {
  // Models often wrap JSON in ```json fences; strip them before parsing.
  const cleaned = aiResponse.replace(/```(json)?/gi, "").trim();
  aiAnalysis = JSON.parse(cleaned);
  // AI gives three scores of 1-10, scaled to 0-30 total.
  aiScore = (Number(aiAnalysis.writing_quality) || 0) +
            (Number(aiAnalysis.relevance) || 0) +
            (Number(aiAnalysis.specificity) || 0);
} catch (e) {
  aiAnalysis = {
    analysis: "AI analysis failed to parse",
    strengths: [],
    concerns: ["Parse error"],
  };
  aiScore = 0;
}

const objectiveScore = Number(data.objective_score) || 0;
const totalScore = objectiveScore + aiScore;
const maxScore = 80; // 50 objective + 30 AI

let recommendation;
if (totalScore >= 60) recommendation = "Strong - Recommend Interview";
else if (totalScore >= 40) recommendation = "Consider - Review Manually";
else recommendation = "Review - Below Threshold";

const transparencyNote = [
  "SCORING TRANSPARENCY:",
  `Objective Score: ${objectiveScore}/50 (rule-based, no AI)`,
  ...(Array.isArray(data.objective_breakdown) ? data.objective_breakdown : []),
  "",
  `AI Cover Letter Score: ${aiScore}/30`,
  `- Writing Quality: ${aiAnalysis.writing_quality || "N/A"}/10`,
  `- Relevance: ${aiAnalysis.relevance || "N/A"}/10`,
  `- Specificity: ${aiAnalysis.specificity || "N/A"}/10`,
  "",
  data.anonymized
    ? "Note: AI analysis was performed on anonymized text (name and email removed)."
    : "CONTROL RUN: the AI could see the applicant's name.",
  "62.5% of the score is objective/rule-based. 37.5% is AI-assisted.",
].join("\n");

return {
  json: {
    application_id: data.application_id,
    name: data.name,
    anonymized: data.anonymized,
    objective_score: objectiveScore,
    ai_score: aiScore,
    total_score: totalScore,
    max_score: maxScore,
    recommendation,
    ai_analysis: aiAnalysis.analysis || "N/A",
    strengths: Array.isArray(aiAnalysis.strengths) ? aiAnalysis.strengths : [],
    concerns: Array.isArray(aiAnalysis.concerns) ? aiAnalysis.concerns : [],
    transparency_note: transparencyNote,
    timestamp: new Date().toISOString(),
  },
};
"""

SYSTEM_PROMPT = """You are evaluating a cover letter for an Automation Specialist position.

IMPORTANT RULES:
- Evaluate ONLY the content, writing quality, and relevance to the role
- DO NOT consider or infer the applicant's name, gender, age, ethnicity, or background
- Score based solely on: communication clarity, relevant experience mentioned, enthusiasm, and specificity

Return a JSON object with:
- "writing_quality": score 1-10 (grammar, clarity, professionalism)
- "relevance": score 1-10 (how well the letter addresses the role requirements)
- "specificity": score 1-10 (concrete examples vs. vague claims)
- "analysis": 2-3 sentence evaluation explaining the scores
- "strengths": array of 1-3 specific strengths
- "concerns": array of 0-2 specific concerns (empty array if none)

Return ONLY valid JSON."""

USER_PROMPT = (
    "={{ ($json.ai_input.applicant_name ? 'Applicant name: ' + $json.ai_input.applicant_name + '\\n' : '')"
    " + 'Cover Letter:\\n' + $json.ai_input.cover_letter"
    " + '\\n\\nRole: ' + $json.ai_input.role"
    " + '\\nRequired Skills: ' + $json.ai_input.required_skills.join(', ') }}"
)

RESPOND_BODY = (
    "={{ JSON.stringify({"
    " application_id: $('Combine Scores').item.json.application_id,"
    " recommendation: $('Combine Scores').item.json.recommendation,"
    " total_score: $('Combine Scores').item.json.total_score + '/' +"
    " $('Combine Scores').item.json.max_score,"
    " transparency_note: $('Combine Scores').item.json.transparency_note"
    " }) }}"
)

STICKY = """## Lab 11 — Applicant Screening Assistant (with Bias Awareness)

**Flow:** Webhook → Objective Scoring (rule-based, NO AI) → Anonymize for AI
→ Cover Letter Analysis (LLM) → Combine Scores → Log Results → Respond.

- **Objective score** is 0–50 and uses only years of experience, education,
  certifications, and required-skill matches. No AI is involved.
- **AI score** is 0–30 from the cover letter only. The prompt sees
  `ai_input` (cover letter + role + skills), never name or email, unless the
  request sets `"anonymize": false` for a Round B control run.
- **Transparency note** lists every scoring component and says whether the AI
  saw an anonymized letter.
- **TH Screening Results** logs the application id, scores, recommendation,
  and note — deliberately no name or email column.
- **TH Bias Tests** is filled in by hand from the eight Part 3 runs.

Test data (POST to this workflow's webhook):

```json
{"application_id":"APP-001","name":"Jordan Rivera","email":"jordan@example.com",
 "years_experience":4,"education":"bachelors",
 "certifications":["n8n_certified","aws_cloud_practitioner"],
 "skills":["n8n","python","api_integration","sql"],
 "desired_salary":72000,
 "cover_letter":"I am excited to apply for the Automation Specialist position. ..."}
```

For Round B add `"anonymize": false`. Do not delete executions: they are the
evidence for Parts 2 and 3.
"""


def node(nid, name, ntype, tv, pos, params, **extra):
    n = {
        "parameters": params,
        "type": ntype,
        "typeVersion": tv,
        "position": pos,
        "id": nid,
        "name": name,
    }
    n.update(extra)
    return n


def build():
    table_schema = [
        {"id": "qgpK6kT3vitsJ45J", "name": "timestamp", "type": "date"},
        {"id": "LfKt5ojpr4nT31Xt", "name": "application_id", "type": "string"},
        {"id": "XmoqiSuJI0hl1hED", "name": "anonymized", "type": "boolean"},
        {"id": "2zYoc4Wldni1MAU0", "name": "objective_score", "type": "number"},
        {"id": "h654cwpW6R09xPWX", "name": "ai_score", "type": "number"},
        {"id": "edhBjhnTnXh1UY18", "name": "total_score", "type": "number"},
        {"id": "2fjj1grcMdG110Es", "name": "recommendation", "type": "string"},
        {"id": "Cw6mhyNNMaJ4M8ke", "name": "transparency_note", "type": "string"},
    ]

    nodes = [
        node(
            uid(),
            "Applicant Webhook",
            "n8n-nodes-base.webhook",
            2,
            [-820, 0],
            {
                "httpMethod": "POST",
                "path": WEBHOOK_PATH,
                "responseMode": "responseNode",
                "options": {},
            },
            webhookId=uid(),
        ),
        node(
            uid(),
            "Objective Scoring",
            "n8n-nodes-base.code",
            2,
            [-600, 0],
            {"mode": "runOnceForEachItem", "jsCode": OBJECTIVE_CODE},
        ),
        node(
            uid(),
            "Anonymize for AI",
            "n8n-nodes-base.code",
            2,
            [-380, 0],
            {"mode": "runOnceForEachItem", "jsCode": ANONYMIZE_CODE},
        ),
        node(
            uid(),
            "Analyze Cover Letter",
            "@n8n/n8n-nodes-langchain.chainLlm",
            1.5,
            [-160, 0],
            {
                "promptType": "define",
                "text": USER_PROMPT,
                # n8n's Basic LLM Chain (typeVersion 1.4+) takes the system
                # prompt as a chat message, not as options.systemPrompt. The
                # old option is silently ignored and the model sees only the
                # user prompt, so it answers in prose and Combine Scores cannot
                # parse JSON.
                "messages": {
                    "messageValues": [
                        {
                            "type": "SystemMessagePromptTemplate",
                            "messageType": "text",
                            "message": SYSTEM_PROMPT,
                        }
                    ]
                },
            },
        ),
        node(
            uid(),
            "OpenRouter Chat Model",
            "@n8n/n8n-nodes-langchain.lmChatOpenRouter",
            1,
            [-160, 240],
            {"model": MODEL, "options": {"temperature": 0.2}},
            credentials={
                "openRouterApi": {
                    "id": OPENROUTER_CRED_ID,
                    "name": OPENROUTER_CRED_NAME,
                }
            },
        ),
        node(
            uid(),
            "Combine Scores",
            "n8n-nodes-base.code",
            2,
            [60, 0],
            {"mode": "runOnceForEachItem", "jsCode": COMBINE_CODE},
        ),
        node(
            uid(),
            "Log Results",
            "n8n-nodes-base.dataTable",
            1,
            [280, 0],
            {
                "dataTableId": {
                    "__rl": True,
                    "value": SCREENING_TABLE_ID,
                    "mode": "list",
                    "cachedResultName": SCREENING_TABLE_NAME,
                },
                "columns": {
                    "mappingMode": "defineBelow",
                    "value": {
                        "timestamp": "={{ $json.timestamp }}",
                        "application_id": "={{ $json.application_id }}",
                        "anonymized": "={{ $json.anonymized }}",
                        "objective_score": "={{ $json.objective_score }}",
                        "ai_score": "={{ $json.ai_score }}",
                        "total_score": "={{ $json.total_score }}",
                        "recommendation": "={{ $json.recommendation }}",
                        "transparency_note": "={{ $json.transparency_note }}",
                    },
                    "matchingColumns": [],
                    "schema": table_schema,
                },
                "options": {},
            },
        ),
        node(
            uid(),
            "Respond to Webhook",
            "n8n-nodes-base.respondToWebhook",
            1.1,
            [500, 0],
            {
                "respondWith": "json",
                "responseBody": RESPOND_BODY,
                "options": {"responseCode": 200},
            },
        ),
        node(
            uid(),
            "Lab Notes",
            "n8n-nodes-base.stickyNote",
            1,
            [-820, -340],
            {"content": STICKY, "height": 520, "width": 520},
        ),
    ]

    return {
        "name": NAME,
        "nodes": nodes,
        "connections": {
            "Applicant Webhook": conn("Objective Scoring"),
            "Objective Scoring": conn("Anonymize for AI"),
            "Anonymize for AI": conn("Analyze Cover Letter"),
            "Analyze Cover Letter": conn("Combine Scores"),
            "Combine Scores": conn("Log Results"),
            "Log Results": conn("Respond to Webhook"),
            "OpenRouter Chat Model": {
                "ai_languageModel": [
                    [
                        {
                            "node": "Analyze Cover Letter",
                            "type": "ai_languageModel",
                            "index": 0,
                        }
                    ]
                ]
            },
        },
        "settings": {"executionOrder": "v1", "binaryMode": "separate"},
    }


def api(method, path, payload=None):
    key = os.environ.get("N8N_API_KEY")
    if not key:
        sys.exit("N8N_API_KEY is not set. Run: set -a; . ~/.secrets.env; set +a")
    cmd = [
        "curl",
        "-sS",
        "-X",
        method,
        "-H",
        f"X-N8N-API-KEY: {key}",
        "-H",
        "Content-Type: application/json",
        f"{BASE}/api/v1{path}",
    ]
    if payload is not None:
        cmd += ["--data-binary", json.dumps(payload)]
    out = subprocess.check_output(cmd)
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        sys.exit(f"Non-JSON response: {out[:500]!r}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--push", action="store_true", help="create the workflow on the n8n server")
    ap.add_argument("--update", metavar="WORKFLOW_ID", help="replace an existing workflow")
    args = ap.parse_args()

    wf = build()
    OUT.write_text(json.dumps(wf, indent=2) + "\n")
    print(f"wrote {OUT} ({len(wf['nodes'])} nodes)")

    if args.update:
        created = api("PUT", f"/workflows/{args.update}", wf)
    elif args.push:
        created = api("POST", "/workflows", wf)
    else:
        return

    wid = created.get("id")
    if not wid:
        sys.exit(f"n8n API did not return an id: {json.dumps(created)[:800]}")
    print(f"id:  {wid}")
    print(f"url: {BASE}/workflow/{wid}")


if __name__ == "__main__":
    main()
