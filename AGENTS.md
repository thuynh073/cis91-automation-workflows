# Rules for working on the CIS 91 n8n server

## Identity and naming

- My initials are **TH**.
- Start every workflow name with `TH - ` when the assignment writes the name
  with initials (e.g. `XX - Agent Built Joke Formatter` → `TH - Agent Built
  Joke Formatter`). When the assignment gives an exact name, use that exact
  name — do not add a prefix it did not ask for.
- Create workflows only in my **Personal** project. Never change or delete a
  workflow you did not create in this session.
- Data Tables use the `TH ` prefix (e.g. `TH Books`, `TH Book Summary`).

## Safety

- Never publish, unpublish, activate, deactivate or archive a workflow, and
  never execute one for real. I do that myself after reviewing it.
- Never print `N8N_API_KEY`, `N8N_MCP_TOKEN` or any other secret. Never paste a
  secret into a workflow, a Code node, a sticky note or a commit.

## Talking to n8n

- The n8n API is at `https://n8n-cis091.codislabs.club/api/v1`.
- Send the key in the header `X-N8N-API-KEY: $N8N_API_KEY`.
- Use `curl` for writes: Python `urllib` gets a 403 from Cloudflare on
  `POST`/`PUT`, while the same request via curl succeeds.
- Workflows are JSON with `name`, `nodes`, `connections` and `settings`. Omit
  `projectId` on create — the API then places the workflow in my personal
  project.
- The public API cannot run a workflow (`/run`, `/execute`, `/test` are 405).
  Test the node logic locally instead; I click **Execute workflow** myself.

## Code nodes

- Every Code node must say its mode in a comment on its first line, and use the
  right pattern:
  - **Run Once for Each Item:** read `$json`, return one object
    `{ json: {...} }`.
  - **Run Once for All Items:** read `$input.all()`, return an array.
- Handle more than one input item and a missing/error input; never assume the
  upstream API returned data.

## Build and verify (my rule)

- Before creating a workflow, fetch one sample response from every external API
  it calls and run the Code node's JavaScript locally against it — with 1 item,
  with 3 items, and with an error item.
- Validate before creating. Read the workflow back after writing it, and read
  the execution before reporting success.
