#!/usr/bin/env python3
"""Build the 'TH - Content Pipeline' workflow JSON (CIS 91 week 09 lab).

Prints the workflow JSON to stdout. No secrets here: only the OpenRouter
credential ID and the two Data Table IDs.

Usage:
    python3 build_content_pipeline.py \
        --published-table <id> --rejected-table <id> > labs/week09/content-pipeline.json
"""
import argparse
import json
import uuid

INITIALS = "TH"
WEBHOOK_PATH = "th-content-brief"          # webhook paths are shared on the course server
OPENROUTER_CRED_ID = "W9uBPl8BObqfpjkn"    # TH OpenRouter
OPENROUTER_CRED_NAME = "TH OpenRouter"
MODEL = "deepseek/deepseek-v4.1-flash-1017"

uid = lambda: str(uuid.uuid4())


def conn(*targets):
    return {"main": [[{"node": t, "type": "main", "index": 0} for t in targets]]}


# --- Step 2 prompt -----------------------------------------------------------
PROMPT = """=You are a professional content writer. Write a blog post based on the brief below.

Structure your response as a valid JSON object with these exact fields:
{
  "headline": "An engaging headline",
  "introduction": "Opening paragraph (2-3 sentences)",
  "key_points": ["point 1", "point 2", "point 3"],
  "conclusion": "Closing paragraph (2-3 sentences)",
  "word_count": approximate word count
}

Brief:
Topic: {{ $json.body.topic }}
Tone: {{ $json.body.tone }}
Target audience: {{ $json.body.target_audience }}
Target length: {{ $json.body.word_count }} words"""

# --- Step 3 quality check (verbatim from the lab) ----------------------------
VALIDATE_CODE = """const brief = $('Content Brief').item.json.body;
let draft;

try {
  // The LLM Chain puts its reply in `text`. Models often wrap JSON in Markdown code fences, so strip them first.
  const raw = ($json.text ?? '').replace(/^`{3}(?:json)?\\s*|\\s*`{3}$/g, '');
  draft = JSON.parse(raw);
} catch (e) {
  draft = { headline: 'Parse Error', key_points: [], introduction: '', conclusion: '', word_count: 0 };
}

const issues = [];
if (!draft.headline || draft.headline.length < 10) issues.push('Headline too short or missing');
if (!draft.key_points || draft.key_points.length < 2) issues.push('Fewer than 2 key points');
if (!draft.introduction) issues.push('Missing introduction');
if (!draft.conclusion) issues.push('Missing conclusion');

return {
  json: {
    brief: brief,
    draft: draft,
    quality_check: {
      passed: issues.length === 0,
      issues: issues,
      checked_at: new Date().toISOString()
    }
  }
};"""


def set_node(name, fields, position, node_id, include_other=False):
    """Set node (v3.4) with the given (name, value, type) assignments."""
    return {
        "parameters": {
            "assignments": {
                "assignments": [
                    {"id": uid(), "name": f[0], "value": f[1], "type": f[2]} for f in fields
                ]
            },
            "includeOtherFields": include_other,
            "options": {},
        },
        "id": node_id,
        "name": name,
        "type": "n8n-nodes-base.set",
        "typeVersion": 3.4,
        "position": position,
    }


def data_table(name, table_id, table_name, position, node_id):
    return {
        "parameters": {
            "dataTableId": {
                "__rl": True,
                "value": table_id,
                "mode": "list",
                "cachedResultName": table_name,
            },
            "columns": {
                "mappingMode": "autoMapInputData",
                "value": {},
                "matchingColumns": [],
                "schema": [],
            },
            "options": {},
        },
        "id": node_id,
        "name": name,
        "type": "n8n-nodes-base.dataTable",
        "typeVersion": 1,
        "position": position,
    }


def build(published_table_id, rejected_table_id):
    nodes = [
        # --- Step 1 ---------------------------------------------------------
        {
            "parameters": {
                "httpMethod": "POST",
                "path": WEBHOOK_PATH,
                "responseMode": "responseNode",
                "options": {},
            },
            "id": uid(),
            "name": "Content Brief",
            "type": "n8n-nodes-base.webhook",
            "typeVersion": 2,
            "position": [-720, 0],
            "webhookId": uid(),
        },
        # --- Step 2 ---------------------------------------------------------
        {
            "parameters": {"promptType": "define", "text": PROMPT, "options": {}},
            "id": uid(),
            "name": "Generate Draft",
            "type": "@n8n/n8n-nodes-langchain.chainLlm",
            "typeVersion": 1.5,
            "position": [-500, 0],
        },
        {
            "parameters": {"model": MODEL, "options": {"temperature": 0.4}},
            "id": uid(),
            "name": "OpenRouter Chat Model",
            "type": "@n8n/n8n-nodes-langchain.lmChatOpenRouter",
            "typeVersion": 1,
            "position": [-500, 240],
            "credentials": {
                "openRouterApi": {"id": OPENROUTER_CRED_ID, "name": OPENROUTER_CRED_NAME}
            },
        },
        # --- Step 3 ---------------------------------------------------------
        {
            "parameters": {"mode": "runOnceForEachItem", "jsCode": VALIDATE_CODE},
            "id": uid(),
            "name": "Validate Draft",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [-280, 0],
        },
        # --- Step 4 ---------------------------------------------------------
        set_node(
            "Review Package",
            [
                ("review_id", "={{ 'REV-' + $now.format('yyyyMMdd-HHmmss') }}", "string"),
                ("headline", "={{ $json.draft.headline }}", "string"),
                ("full_draft", "={{ JSON.stringify($json.draft, null, 2) }}", "string"),
                ("quality_passed", "={{ $json.quality_check.passed }}", "boolean"),
                ("quality_issues", "={{ $json.quality_check.issues.join(', ') || 'None' }}", "string"),
                ("topic", "={{ $json.brief.topic }}", "string"),
                ("target_audience", "={{ $json.brief.target_audience }}", "string"),
                ("resume_url", "={{ $execution.resumeUrl }}", "string"),
            ],
            [-60, 0],
            uid(),
        ),
        # --- Step 5 ---------------------------------------------------------
        {
            "parameters": {
                "respondWith": "json",
                "responseBody": (
                    "={{ JSON.stringify({ review_id: $json.review_id, headline: $json.headline, "
                    "quality_issues: $json.quality_issues, resume_url: $json.resume_url, "
                    'message: "Content generated and queued for review." }) }}'
                ),
                "options": {},
            },
            "id": uid(),
            "name": "Acknowledge Brief",
            "type": "n8n-nodes-base.respondToWebhook",
            "typeVersion": 1.1,
            "position": [160, 0],
        },
        # --- Step 6 ---------------------------------------------------------
        {
            "parameters": {"resume": "webhook", "httpMethod": "POST", "options": {}},
            "id": uid(),
            "name": "Await Review",
            "type": "n8n-nodes-base.wait",
            "typeVersion": 1.1,
            "position": [380, 0],
            "webhookId": uid(),
        },
        # --- Step 7 ---------------------------------------------------------
        {
            "parameters": {
                "conditions": {
                    "options": {
                        "caseSensitive": True,
                        "leftValue": "",
                        "typeValidation": "loose",
                        "version": 2,
                    },
                    "conditions": [
                        {
                            "id": uid(),
                            "leftValue": "={{ $json.body.decision }}",
                            "rightValue": "approve",
                            "operator": {
                                "type": "string",
                                "operation": "equals",
                                "name": "filter.operator.equals",
                            },
                        }
                    ],
                    "combinator": "and",
                },
                "options": {},
            },
            "id": uid(),
            "name": "Check Decision",
            "type": "n8n-nodes-base.if",
            "typeVersion": 2.2,
            "position": [600, 0],
        },
        # --- Approved path --------------------------------------------------
        set_node(
            "Approved",
            [
                ("review_id", "={{ $('Review Package').item.json.review_id }}", "string"),
                ("headline", "={{ $('Review Package').item.json.headline }}", "string"),
                ("status", "published", "string"),
                ("published_at", "={{ $now.toISO() }}", "string"),
                ("approved_by", "={{ $json.body.reviewer }}", "string"),
                ("feedback", "={{ $json.body.feedback }}", "string"),
            ],
            [820, -160],
            uid(),
        ),
        data_table(
            "Log Published",
            published_table_id,
            f"{INITIALS} Published",
            [1040, -160],
            uid(),
        ),
        # --- Rejected path --------------------------------------------------
        set_node(
            "Rejected",
            [
                ("review_id", "={{ $('Review Package').item.json.review_id }}", "string"),
                ("headline", "={{ $('Review Package').item.json.headline }}", "string"),
                ("status", "rejected", "string"),
                ("rejected_at", "={{ $now.toISO() }}", "string"),
                ("rejected_by", "={{ $json.body.reviewer }}", "string"),
                ("feedback", "={{ $json.body.feedback }}", "string"),
            ],
            [820, 160],
            uid(),
        ),
        data_table(
            "Log Rejected",
            rejected_table_id,
            f"{INITIALS} Rejected",
            [1040, 160],
            uid(),
        ),
    ]

    connections = {
        "Content Brief": conn("Generate Draft"),
        "OpenRouter Chat Model": {
            "ai_languageModel": [[{"node": "Generate Draft", "type": "ai_languageModel", "index": 0}]]
        },
        "Generate Draft": conn("Validate Draft"),
        "Validate Draft": conn("Review Package"),
        "Review Package": conn("Acknowledge Brief"),
        "Acknowledge Brief": conn("Await Review"),
        "Await Review": conn("Check Decision"),
        # If node: output 0 = true (approved), output 1 = false (rejected)
        "Check Decision": {
            "main": [
                [{"node": "Approved", "type": "main", "index": 0}],
                [{"node": "Rejected", "type": "main", "index": 0}],
            ]
        },
        "Approved": conn("Log Published"),
        "Rejected": conn("Log Rejected"),
    }

    return {
        "name": f"{INITIALS} - Content Pipeline",
        "nodes": nodes,
        "connections": connections,
        "settings": {"executionOrder": "v1", "binaryMode": "separate"},
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--published-table", required=True, help="Data Table id for TH Published")
    ap.add_argument("--rejected-table", required=True, help="Data Table id for TH Rejected")
    args = ap.parse_args()
    print(json.dumps(build(args.published_table, args.rejected_table), indent=2))
