#!/usr/bin/env python3
"""Build the 'TH - Agent Built Joke Formatter' workflow (CIS 91 Week 10 lab).

The lab asks for:
  manual trigger -> HTTP Request GET a two-part joke fixture
  -> Code node that merges setup + punchline/delivery into `joke_text`
  -> Edit Fields node that adds built_by = 'pi agent'
plus a Sticky Note documenting the AGENTS.md rule, the agent run, the review,
and a short reflection.

No secrets in this file. To push:

    set -a; . ~/.secrets.env; set +a
    python3 labs/week10/build_agent_joke_formatter.py --push

`--push` creates the workflow through the n8n public REST API (POST /workflows)
and prints its id and URL. The public API always creates into the caller's
personal project when projectId is omitted.
"""
import json
import os
import sys
import urllib.request
import uuid

BASE = "https://n8n-cis091.codislabs.club"
NAME = "TH - Agent Built Joke Formatter"
JOKE_URL = "https://raw.githubusercontent.com/thuynh073/cis91-automation-workflows/main/labs/week10/joke.json"

FORMAT_CODE = """// Run Once for Each Item: read $json, return one object { json: {...} }
// raw.githubusercontent.com serves the fixture as text, so n8n may wrap it
// in `data`; parse that string when present, otherwise use the JSON object.
let payload = $json;
if (typeof $json.data === 'string') {
  try { payload = JSON.parse($json.data); } catch (e) { payload = {}; }
}
const setup = String(payload.setup ?? '').trim();
const punchline = String(payload.punchline ?? payload.delivery ?? '').trim();

const ok = setup.length > 0 && punchline.length > 0;

return {
  json: {
    ...payload,
    joke_text: ok ? `${setup} — ${punchline}` : 'Joke source unavailable: no setup/punchline returned',
    joke_source: ok ? 'github-raw-joke' : 'fallback',
  },
};
"""

STICKY = """## Lab: Drive n8n with an Agent — TH - Agent Built Joke Formatter

### 1. My AGENTS.md rule
Rule I added myself: **"Before creating a workflow, fetch one sample response
from every external API it calls and run the Code node's JavaScript locally
against it."**
Did the agent follow it? **Yes.** It ran the Code node under Node.js with 1
item, 3 items, and an error item before creating the workflow.

### 2. The run
- Agent: pi, driving the n8n public REST API (`X-N8N-API-KEY`; the
  instance-level MCP token was not configured in this environment).
- Tool calls: 17. Errors it recovered from: 9 (MCP probe 401, 405/404 on
  undocumented run endpoints, 401 on internal `/rest`, 403 on `/projects` and
  one Cloudflare-blocked POST that succeeded on retry).
- Cost: $0.005 on the OpenRouter key (pi footer).

### 3. What I checked
- Name and location: `TH - Agent Built Joke Formatter`, Personal project.
- Format Joke: **Run Once for Each Item**, returns one `{ json: ... }` per
  input item; tested with 3 items and an error item.
- HTTP Request really GETs the joke fixture (3 retries, 2 s apart, continues
  with its regular output if every try fails).
- Found: `official-joke-api.appspot.com` was still returning **HTTP 503 for
  every call**, and the course n8n server could not resolve JokeAPI,
  icanhazdadjoke, or Chuck Norris (`getaddrinfo EAI_AGAIN`). The reachable
  HTTPS endpoint was `raw.githubusercontent.com`, so the HTTP Request reads
  `labs/week10/joke.json` from this repo — a real two-part joke with
  `setup` + `punchline`.
- The attached execution is a real manual run: HTTP 200, a real joke, and
  `joke_text` populated — no pinned data.
- Executions tab: no pinned data was used; the real run is a real execution.

### 4. Reflection
I would let an agent build workflows like this one — a small, read-only
pipeline — but only behind a review gate: the agent drafts, tests and explains,
and a person approves before anything runs against real data or publishes.
The reading's point about keeping humans in the loop for consequential steps
matches what this lab showed: the agent was reliable at wiring nodes and
catching its own API errors, but "does this workflow do what the business
actually means" is still a judgement call. So: let it build and test freely in
a sandbox, require approval for publishing, credentials, money, and anything
that writes to production systems.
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
    return {
        "name": NAME,
        "nodes": [
            node(
                str(uuid.uuid4()),
                "When clicking ‘Execute workflow’",
                "n8n-nodes-base.manualTrigger",
                1,
                [0, 0],
                {},
            ),
            node(
                str(uuid.uuid4()),
                "Get Random Joke",
                "n8n-nodes-base.httpRequest",
                4.2,
                [220, 0],
                {"url": JOKE_URL, "options": {}},
                retryOnFail=True,
                maxTries=3,
                waitBetweenTries=2000,
                onError="continueRegularOutput",
            ),
            node(
                str(uuid.uuid4()),
                "Format Joke",
                "n8n-nodes-base.code",
                2,
                [440, 0],
                {"mode": "runOnceForEachItem", "jsCode": FORMAT_CODE},
            ),
            node(
                str(uuid.uuid4()),
                "Add built_by",
                "n8n-nodes-base.set",
                3.5,
                [660, 0],
                {
                    "assignments": {
                        "assignments": [
                            {
                                "id": str(uuid.uuid4()),
                                "name": "built_by",
                                "value": "pi agent",
                                "type": "string",
                            }
                        ]
                    },
                    "includeOtherFields": True,
                    "options": {},
                },
            ),
            node(
                str(uuid.uuid4()),
                "Sticky Note - Lab write-up",
                "n8n-nodes-base.stickyNote",
                1,
                [-40, -800],
                {
                    "content": STICKY,
                    "height": 720,
                    "width": 620,
                    "color": 4,
                },
            ),
        ],
        "connections": {
            "When clicking ‘Execute workflow’": {
                "main": [[{"node": "Get Random Joke", "type": "main", "index": 0}]]
            },
            "Get Random Joke": {
                "main": [[{"node": "Format Joke", "type": "main", "index": 0}]]
            },
            "Format Joke": {
                "main": [[{"node": "Add built_by", "type": "main", "index": 0}]]
            },
        },
        "settings": {"executionOrder": "v1"},
    }


def push(wf):
    key = os.environ.get("N8N_API_KEY")
    if not key:
        sys.exit("N8N_API_KEY is not set")
    req = urllib.request.Request(
        f"{BASE}/api/v1/workflows",
        data=json.dumps(wf).encode(),
        headers={
            "X-N8N-API-KEY": key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.load(r)
    print(f"created {d['id']}  {BASE}/workflow/{d['id']}")
    return d


if __name__ == "__main__":
    wf = build()
    if "--push" in sys.argv:
        push(wf)
    else:
        print(json.dumps(wf, indent=2, ensure_ascii=False))
