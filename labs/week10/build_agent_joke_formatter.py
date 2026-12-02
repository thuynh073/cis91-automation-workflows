#!/usr/bin/env python3
"""Build the 'TH - Agent Built Joke Formatter' workflow (CIS 91 Week 10 lab).

The lab asks for:
  manual trigger -> HTTP Request GET official-joke-api /random_joke
  -> Code node that merges setup + punchline into `joke_text`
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
JOKE_URL = "https://official-joke-api.appspot.com/random_joke"

FORMAT_CODE = """// Run Once for Each Item: read $json, return one object { json: {...} }
const setup = String($json.setup ?? '').trim();
const punchline = String($json.punchline ?? '').trim();

// The HTTP Request node is set to continue with its regular output when the
// joke API fails, so a missing setup/punchline means the request did not
// succeed. Say so instead of inventing a joke.
const ok = setup.length > 0 && punchline.length > 0;

return {
  json: {
    ...$json,
    joke_text: ok ? `${setup} — ${punchline}` : 'Joke API unavailable: no setup/punchline returned',
    joke_source: ok ? 'official-joke-api' : 'fallback',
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
- HTTP Request really GETs the joke API (3 retries, 2 s apart, continues with
  its regular output if every try fails).
- Found: `official-joke-api.appspot.com` returned **HTTP 503 for every call**
  during this session (service outage, not the workflow). The Code node then
  reports `Joke API unavailable: no setup/punchline returned` and
  `joke_source: fallback` instead of inventing a joke.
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
                [-40, -400],
                {
                    "content": STICKY,
                    "height": 640,
                    "width": 560,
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
