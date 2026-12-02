#!/usr/bin/env python3
"""Build the CIS 91 week 10 lab workflows.

Three workflows:
  * [Sub] Audit Logger      - callable logger writing rows to TH Logs
  * [Sub] Article Analyzer  - callable article analyzer using an LLM
  * [Main] Research Controller - daily RSS fetch, analysis, filtering, briefing

Prints the selected workflow as JSON. No secrets live here; the Data Table ids,
the two sub-workflow ids and the Shared OpenRouter credential id are flags or
constants already used by the other lab builders.

Usage:
    python3 build_research_assistant.py audit-logger --logs-table <id>
    python3 build_research_assistant.py article-analyzer
    python3 build_research_assistant.py controller \
        --logs-table <id> --briefings-table <id> \
        --logger-id <id> --analyzer-id <id>
"""
import argparse
import json
import uuid

INITIALS = "TH"
OPENROUTER_CRED_ID = "W9uBPl8BObqfpjkn"    # TH OpenRouter
OPENROUTER_CRED_NAME = "TH OpenRouter"
MODEL = "deepseek/deepseek-v4.1-flash-1017"
RSS_URL = "https://feeds.bbci.co.uk/news/technology/rss.xml"

uid = lambda: str(uuid.uuid4())


def conn(*targets):
    return {"main": [[{"node": t, "type": "main", "index": 0}] for t in targets]}


def set_node(name, fields, position, include_other=False):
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
        "id": uid(),
        "name": name,
        "type": "n8n-nodes-base.set",
        "typeVersion": 3.4,
        "position": position,
    }


def data_table_node(name, table_id, table_name, position):
    """Data Table node: Insert row, Map Automatically."""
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
        "id": uid(),
        "name": name,
        "type": "n8n-nodes-base.dataTable",
        "typeVersion": 1,
        "position": position,
    }


def execute_logger(name, position, fields, logger_id, execute_once=False):
    """Call [Sub] Audit Logger with its four declared string inputs."""
    schema = [
        {
            "id": f[0],
            "displayName": f[0],
            "required": False,
            "defaultMatch": False,
            "display": True,
            "canBeUsedToMatch": True,
            "type": "string",
        }
        for f in fields
    ]
    node = {
        "parameters": {
            "source": "database",
            "workflowId": {
                "__rl": True,
                "value": logger_id,
                "mode": "list",
                "cachedResultName": "[Sub] Audit Logger",
            },
            "workflowInputs": {
                "mappingMode": "defineBelow",
                "value": {f[0]: f[1] for f in fields},
                "matchingColumns": [],
                "schema": schema,
            },
            "mode": "once",
            "options": {},
        },
        "id": uid(),
        "name": name,
        "type": "n8n-nodes-base.executeWorkflow",
        "typeVersion": 1.3,
        "position": position,
    }
    if execute_once:
        node["executeOnce"] = True
    return node


# ---------------------------------------------------------------------------
# Part 1: Audit Logger
# ---------------------------------------------------------------------------
def audit_logger(logs_table_id):
    nodes = [
        {
            "parameters": {
                "inputSource": "workflowInputs",
                "workflowInputs": {
                    "values": [
                        {"name": "workflow", "type": "string"},
                        {"name": "event", "type": "string"},
                        {"name": "details", "type": "string"},
                        {"name": "status", "type": "string"},
                    ]
                },
            },
            "id": uid(),
            "name": "When Executed by Another Workflow",
            "type": "n8n-nodes-base.executeWorkflowTrigger",
            "typeVersion": 1.3,
            "position": [-420, 0],
        },
        set_node(
            "Prepare Log Entry",
            [
                ("timestamp", "={{ $now.toISO() }}", "string"),
                ("workflow", "={{ $json.workflow }}", "string"),
                ("event", "={{ $json.event }}", "string"),
                ("details", "={{ $json.details }}", "string"),
                ("status", "={{ $json.status }}", "string"),
            ],
            [-200, 0],
        ),
        data_table_node("Insert Log Row", logs_table_id, f"{INITIALS} Logs", [20, 0]),
        set_node(
            "Return Logged",
            [
                ("logged", True, "boolean"),
                ("timestamp", "={{ $json.timestamp.toISOString() }}", "string"),
            ],
            [240, 0],
        ),
    ]

    return {
        "name": "[Sub] Audit Logger",
        "nodes": nodes,
        "connections": {
            "When Executed by Another Workflow": conn("Prepare Log Entry"),
            "Prepare Log Entry": conn("Insert Log Row"),
            "Insert Log Row": conn("Return Logged"),
        },
        "settings": {"executionOrder": "v1", "binaryMode": "separate"},
    }


# ---------------------------------------------------------------------------
# Part 2: Article Analyzer
# ---------------------------------------------------------------------------
ANALYZE_PROMPT = """=You are a research analyst. Analyze this article and return a JSON object with:
- "summary": 2-3 sentence summary
- "relevance_score": 1-10 score for how relevant this is to technology and business trends
- "category": one of ["AI", "Business", "Technology", "Other"]
- "key_takeaway": one sentence a busy professional should know

Article Title: {{ $json.title }}
Article Description: {{ $json.description }}
Article Source: {{ $json.source }}

Return ONLY valid JSON, no other text."""

PARSE_ANALYSIS_CODE = """// The article as it arrived; the LLM Chain's output only has `text`
const original = $('When Executed by Another Workflow').item.json;
// Models often wrap JSON in Markdown code fences - strip them before parsing
const aiResponse = ($json.text ?? '').replace(/^`{3}(?:json)?\\s*|\\s*`{3}$/g, '');

try {
  const analysis = JSON.parse(aiResponse);
  return {
    json: {
      title: original.title,
      source: original.source,
      url: original.url,
      summary: analysis.summary,
      relevance_score: Number(analysis.relevance_score),
      category: analysis.category,
      key_takeaway: analysis.key_takeaway,
      analyzed_at: new Date().toISOString()
    }
  };
} catch (e) {
  return {
    json: {
      title: original.title,
      source: original.source,
      url: original.url,
      summary: "Analysis failed - could not parse AI response",
      relevance_score: 0,
      category: "Other",
      key_takeaway: "N/A",
      analyzed_at: new Date().toISOString()
    }
  };
}"""


def article_analyzer():
    nodes = [
        {
            "parameters": {"inputSource": "passthrough"},
            "id": uid(),
            "name": "When Executed by Another Workflow",
            "type": "n8n-nodes-base.executeWorkflowTrigger",
            "typeVersion": 1.3,
            "position": [-460, 0],
        },
        {
            "parameters": {
                "promptType": "define",
                "text": ANALYZE_PROMPT,
                "options": {},
            },
            "id": uid(),
            "name": "Analyze Article",
            "type": "@n8n/n8n-nodes-langchain.chainLlm",
            "typeVersion": 1.5,
            "position": [-240, 0],
        },
        {
            "parameters": {"model": MODEL, "options": {"temperature": 0}},
            "id": uid(),
            "name": "OpenRouter Chat Model",
            "type": "@n8n/n8n-nodes-langchain.lmChatOpenRouter",
            "typeVersion": 1,
            "position": [-240, 240],
            "credentials": {
                "openRouterApi": {"id": OPENROUTER_CRED_ID, "name": OPENROUTER_CRED_NAME}
            },
        },
        {
            "parameters": {"mode": "runOnceForEachItem", "jsCode": PARSE_ANALYSIS_CODE},
            "id": uid(),
            "name": "Parse Analysis",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [-20, 0],
        },
    ]

    return {
        "name": "[Sub] Article Analyzer",
        "nodes": nodes,
        "connections": {
            "When Executed by Another Workflow": conn("Analyze Article"),
            "OpenRouter Chat Model": {
                "ai_languageModel": [
                    [{"node": "Analyze Article", "type": "ai_languageModel", "index": 0}]
                ]
            },
            "Analyze Article": conn("Parse Analysis"),
        },
        "settings": {"executionOrder": "v1", "binaryMode": "separate"},
    }


# ---------------------------------------------------------------------------
# Part 3 + 4: Research Controller
# ---------------------------------------------------------------------------
STANDARDIZE_CODE = """const input = $input.all().map(item => item.json);

// newsdata.io returns ONE item holding a `results` array; RSS Read returns one item per article
const articles = (input.length === 1 && Array.isArray(input[0].results)) ? input[0].results : input;

// Take top 5 articles and standardize
const standardized = articles.slice(0, 5).map(article => ({
  title: article.title,
  description: article.description || article.contentSnippet || article.content || "No description",
  source: article.source_id || article.creator || article.source || "BBC News",
  url: article.link || article.url || "#"
}));

return standardized.map(a => ({ json: a }));"""

FILTER_CODE = """const articles = $input.all().map(item => item.json);
const relevant = articles.filter(a => a.relevance_score >= 5);
relevant.sort((a, b) => b.relevance_score - a.relevance_score);
return relevant.map(a => ({ json: a }));"""

FORMAT_CODE = """const articles = $input.all().map(item => item.json);
const date = new Date().toLocaleDateString('en-US', { 
  weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' 
});

let briefing = `# Daily Research Briefing\\n## ${date}\\n\\n`;
briefing += `**${articles.length} relevant articles found:**\\n\\n`;

articles.forEach((a, i) => {
  briefing += `### ${i + 1}. ${a.title}\\n`;
  briefing += `**Source:** ${a.source} | **Category:** ${a.category} | **Relevance:** ${a.relevance_score}/10\\n\\n`;
  briefing += `${a.summary}\\n\\n`;
  briefing += `**Key Takeaway:** ${a.key_takeaway}\\n\\n`;
  briefing += `[Read Full Article](${a.url})\\n\\n---\\n\\n`;
});

return [{ json: { briefing, article_count: articles.length, date } }];"""


def controller(logs_table_id, briefings_table_id, logger_id, analyzer_id):
    nodes = [
        {
            "parameters": {},
            "id": uid(),
            "name": "Manual Trigger",
            "type": "n8n-nodes-base.manualTrigger",
            "typeVersion": 1,
            "position": [-1180, -220],
        },
        {
            "parameters": {
                "rule": {"interval": [{"field": "days", "triggerAtHour": 8}]}
            },
            "id": uid(),
            "name": "Daily Schedule",
            "type": "n8n-nodes-base.scheduleTrigger",
            "typeVersion": 1.2,
            "position": [-1180, 20],
        },
        execute_logger(
            "Log Run Started",
            [-920, -100],
            [
                ("workflow", "Research Controller", "string"),
                ("event", "run_started", "string"),
                ("details", "Beginning daily research scan", "string"),
                ("status", "info", "string"),
            ],
            logger_id,
        ),
        {
            "parameters": {"url": RSS_URL, "options": {}},
            "id": uid(),
            "name": "Fetch Tech News",
            "type": "n8n-nodes-base.rssFeedRead",
            "typeVersion": 1.1,
            "position": [-680, -100],
            "onError": "continueErrorOutput",
        },
        execute_logger(
            "Log Fetch Failure",
            [-440, 180],
            [
                ("workflow", "Research Controller", "string"),
                ("event", "fetch_failed", "string"),
                ("details", "={{ 'News fetch failed: ' + ($json.error.message || 'unknown error') }}", "string"),
                ("status", "error", "string"),
            ],
            logger_id,
            execute_once=True,
        ),
        {
            "parameters": {"mode": "runOnceForAllItems", "jsCode": STANDARDIZE_CODE},
            "id": uid(),
            "name": "Standardize Articles",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [-440, -100],
        },
        {
            "parameters": {
                "source": "database",
                "workflowId": {
                    "__rl": True,
                    "value": analyzer_id,
                    "mode": "list",
                    "cachedResultName": "[Sub] Article Analyzer",
                },
                "mode": "once",
                "options": {},
            },
            "id": uid(),
            "name": "Analyze Articles",
            "type": "n8n-nodes-base.executeWorkflow",
            "typeVersion": 1.3,
            "position": [-200, -100],
            "onError": "continueErrorOutput",
        },
        execute_logger(
            "Log Analysis Failure",
            [-200, 180],
            [
                ("workflow", "Research Controller", "string"),
                ("event", "analysis_failed", "string"),
                ("details", "={{ 'Article analysis failed: ' + ($json.error.message || 'unknown error') }}", "string"),
                ("status", "error", "string"),
            ],
            logger_id,
            execute_once=True,
        ),
        {
            "parameters": {"mode": "runOnceForAllItems", "jsCode": FILTER_CODE},
            "id": uid(),
            "name": "Filter Relevant",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [40, -100],
        },
        {
            "parameters": {"mode": "runOnceForAllItems", "jsCode": FORMAT_CODE},
            "id": uid(),
            "name": "Format Briefing",
            "type": "n8n-nodes-base.code",
            "typeVersion": 2,
            "position": [280, -220],
        },
        data_table_node(
            "Log Briefing",
            briefings_table_id,
            f"{INITIALS} Briefings",
            [280, 20],
        ),
        execute_logger(
            "Log Run Completed",
            [520, 20],
            [
                ("workflow", "Research Controller", "string"),
                ("event", "run_completed", "string"),
                (
                    "details",
                    "={{ 'Processed ' + $('Standardize Articles').all().length + "
                    "' articles, ' + $('Filter Relevant').all().length + ' relevant' }}",
                    "string",
                ),
                ("status", "success", "string"),
            ],
            logger_id,
            execute_once=True,
        ),
    ]

    return {
        "name": "[Main] Research Controller",
        "nodes": nodes,
        "connections": {
            "Manual Trigger": conn("Log Run Started"),
            "Daily Schedule": conn("Log Run Started"),
            "Log Run Started": conn("Fetch Tech News"),
            # RSS Read: output 0 = success, output 1 = error output
            "Fetch Tech News": conn("Standardize Articles", "Log Fetch Failure"),
            "Standardize Articles": conn("Analyze Articles"),
            # Execute Sub-workflow: output 0 = success, output 1 = error output
            "Analyze Articles": conn("Filter Relevant", "Log Analysis Failure"),
            # Filter Relevant has one output: fan out to both the briefing and the log table
            "Filter Relevant": {
                "main": [
                    [
                        {"node": "Format Briefing", "type": "main", "index": 0},
                        {"node": "Log Briefing", "type": "main", "index": 0},
                    ]
                ]
            },
            "Log Briefing": conn("Log Run Completed"),
        },
        "settings": {"executionOrder": "v1", "binaryMode": "separate"},
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("workflow", choices=["audit-logger", "article-analyzer", "controller"])
    ap.add_argument("--logs-table", default="", help="Data Table id for TH Logs")
    ap.add_argument("--briefings-table", default="", help="Data Table id for TH Briefings")
    ap.add_argument("--logger-id", default="", help="n8n workflow id for [Sub] Audit Logger")
    ap.add_argument("--analyzer-id", default="", help="n8n workflow id for [Sub] Article Analyzer")
    args = ap.parse_args()

    if args.workflow == "audit-logger":
        wf = audit_logger(args.logs_table)
    elif args.workflow == "article-analyzer":
        wf = article_analyzer()
    else:
        wf = controller(args.logs_table, args.briefings_table, args.logger_id, args.analyzer_id)
    print(json.dumps(wf, indent=2))
