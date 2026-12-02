# ShelfDrop — Web-to-Audiobookshelf Ingestion Pipeline

**Author:** Tat Thang Huynh (TH) · **Course:** CIS 091 — Agentic Automation

**One-sentence description:** ShelfDrop turns a public audiobook episode page into a fully catalogued, AI-classified multi-track book in a self-hosted Audiobookshelf library, with a human approval gate before anything is published.

## 1. Problem Statement

Serialized audiobooks are often published as dozens of individual MP3 episodes on one web page. Moving that content into a self-hosted library such as Audiobookshelf means downloading every episode, renaming files into track order, uploading them as one book, then hand-filling author, series, narrator, genres, tags, cover, and collections. A 39-episode book means 39 downloads and 10–15 minutes of metadata work, repeated for every title. Inconsistent page metadata — especially for non-English titles — makes categorization worse, and manual imports commonly produce duplicate books and mis-ordered tracks.

ShelfDrop automates **page URL → validated, ordered, categorized book on the local server** for homelab users, public-domain archivists, and language learners.

> **Scope and rights:** a personal-archival tool for public-domain works or content the operator is authorized to download. No redistribution, no DRM/paywall bypass, and `robots.txt`/site terms are respected.

## 2. Architecture

```
Webhook (?url=) / Schedule (watchlist)
  → Validate Request
  → Fetch Episode Page (HTTP)
  → Extract Episodes + Dedupe (Code; fail if 0)
  → Upsert Catalog (Data Table)
  → Ping ABS → Reachable? ──no──→ actionable error + stop
  → Find Existing Item → Already Imported? ──yes──→ refresh metadata only
       │ no
       ▼
  Download MP3s (HTTP; retry + resume)
  → Aggregate Binaries + ffprobe validation
  → [SUB-WORKFLOW] AI Classify & Summarize (LLM → JSON schema)
  → Human Approval (Form / Wait) ──reject──→ log + stop
       │ approve
       ▼
  Upload to Audiobookshelf (multipart)
  → Scan Library → Apply Metadata (series, genres, tags)
  → Cover → Playlists & Collections
  → Log to Data Table → Summary response

On failure: Error Trigger workflow → log + notify
```

**Data stores:** n8n Data Table for the episode catalog (`episode_id` upsert key), an import/audit log Data Table, and the Audiobookshelf library on local disk. The classifier is a separate sub-workflow invoked via Execute Workflow.

## 3. APIs and Services

| API | Purpose | Auth |
|---|---|---|
| Source episode page (HTML), configurable per site | Discover episode anchors, titles, series, audio URLs | Public page |
| Source audio CDN (`audio/mpeg`) | Stream MP3s; `Content-Length` enables resume/size checks | None |
| Audiobookshelf REST API (`/api/libraries`, `/api/upload`, `/api/items/:id/media`, `/api/items/:id/cover`, `/api/playlists`, `/api/collections`, `/api/libraries/:id/scan`) | Upload, scan, tag, categorize, de-duplicate | Bearer token in n8n Credential Manager |
| LLM API (OpenRouter / OpenAI-compatible) | Classify genre/tags/series and write a summary as structured JSON | API key in n8n Credential Manager |
| Open Library / Google Books (optional) | Canonicalize author, series, language, cover | None / API key |

## 4. AI Usage

The model receives the page title, series/channel, episode titles, description, and allowed taxonomy, then returns:

```json
{
  "title": "…", "author": "…", "series": "…", "sequence": 1,
  "genres": ["Classic Literature", "Radio Drama"],
  "tags": ["vietnamese", "fiction", "full-cast"],
  "summary": "2–3 sentence spoiler-free summary.",
  "confidence": 0.86,
  "evidence": "short quote from the page supporting the classification"
}
```

**Why AI:** source pages are inconsistent and multilingual. Rules can match "classic" but cannot separate radio drama from narrated fiction, normalize Vietnamese titles, or infer that 39 episodes are one book. An LLM handles synonymy and sparse metadata; a fixed vocabulary keeps output consistent.

**Guardrails:** allowed genres, three few-shot examples, "do not invent facts", and an evidence requirement; temperature 0. A Code node validates the JSON schema, retries once on invalid output, then falls back to `"Uncategorized"` with `confidence: 0` rather than guessing.

**Human-in-the-loop:** results with `confidence < 0.75`, an unmapped genre, or a missing author go to an approval form showing the proposed metadata beside the source page. The operator can edit or reject before anything is written to Audiobookshelf.

## 5. Risk Assessment

| Risk | Handling |
|---|---|
| Copyright / site terms | Public-domain or authorized content only; no redistribution; respect `robots.txt`/rate limits/ToS; log the rights check |
| Source markup changes | Extractor throws `No audio episodes found`; per-site selectors and saved fixtures; never import an empty book |
| Large books / timeouts (Cloudflare 100 MB, ABS 300 s) | Stream to disk; part-based upload or direct local path; resume `.part`; size/free-space preflight |
| ABS unreachable | `Ping ABS` + `Reachable?` gate returns an actionable error; backoff retry; error workflow notifies |
| Duplicate imports | `episode_id` upsert plus `relPath` match; skip transfer, refresh metadata only |
| AI misclassification | Controlled vocabulary, confidence threshold, evidence field, approval for low confidence, `Uncategorized` fallback |
| Corrupt/partial audio | Verify `Content-Length` and `ffprobe` each file; retry tracks; abort the book if any fails |
| Credential leakage | Tokens only in n8n Credential Manager / env vars, never exported JSON; least-privilege ABS token |
| Privacy | Log only public bibliographic metadata and status codes |

## 6. Timeline

| Dates | Milestone |
|---|---|
| Dec 3–5 | Proposal approved; refactor extractor into a reusable sub-workflow; define taxonomy and JSON schema |
| Dec 6–9 | Add AI classify/summarize sub-workflow, schema validation, fallback, and HITL approval form |
| Dec 10–12 | Complete ABS path: upload, scan, metadata, cover, playlists/collections, duplicate skip |
| Dec 13–14 | Add audit-log Data Table and Error Trigger workflow; harden retries and preflight checks |
| Dec 15–16 | Test happy path, duplicate re-run, changed markup, ABS down, low-confidence AI, oversized book; document 5+ cases |
| Dec 17–18 | Write `documentation.md` and `README.md`; record backup demo; rehearse presentation |
| Dec 19 | Submit final project and presentation |

**Feasibility:** extraction and Audiobookshelf legs are already verified end-to-end — a 39-episode, ~1.0 GB book was catalogued, downloaded, uploaded, scanned, and tagged; a re-run detected the existing book and skipped the transfer. Remaining work is the AI sub-workflow, approval gate, audit log, and error workflow.