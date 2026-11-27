# Research Scout

**A research workflow that keeps the evidence attached.**

Give Scout a focused AI engineering question. It searches a bounded set of original-source release feeds, reads matching material, checks dates, removes exact duplicates, and produces a local evidence report. Add an OpenAI API key to turn that evidence into a cited, AI-assisted brief.

[Project & walkthrough](https://dheerajanumala.com/research-scout) · [Explore a saved report](https://dheerajanumala.com/research-scout-demo/)

## Run it

Python **3.11+**. No runtime dependencies or API key needed for evidence collection.

```sh
git clone https://github.com/nagasatyadheerajanumala/research-scout.git
cd research-scout
python3 -m research_scout sources
python3 -m research_scout research "What changed in MCP transport and tool validation?" \
  --source mcp-python --days 90 --limit 3
```

Open the printed `index.html` path in your browser. Every run writes a new directory containing an HTML report, Markdown, JSON evidence, and local CSS/JS. Nothing is published or sent by email. You can also install the command in a virtual environment with `python3 -m pip install .` and use `research-scout`.

### Your own source URLs

```sh
python3 -m research_scout research "How does MCP streamable HTTP work?" \
  --url https://modelcontextprotocol.io/specification/2025-11-25/basic/transports \
  --include-undated
```

URLs alone disable automatic feed selection. Add `--source` to combine both. Only public HTTPS HTML/text pages are supported; JavaScript-only pages, PDFs, private networks, and authenticated sources are outside v0.1. An unreadable page becomes a coverage error, never a fabricated summary.

### Optional AI synthesis

Set `OPENAI_API_KEY` through your normal environment/secret manager. Then choose a model available to your account with **Responses API structured-output support**:

```sh
python3 -m research_scout research "What changed in MCP tool validation?" \
  --source mcp-python --days 90 --ai --model YOUR_MODEL_ID
```

This sends the question and retained excerpts/metadata to OpenAI in one API request. API usage may be billed by your provider. Scout sets `store: false`, provides no tools, and caps output at 4,000 tokens. It does not reuse your ChatGPT/CLI subscription credentials. See the [Responses reference](https://developers.openai.com/api/reference/resources/responses/methods/create) and [Structured Outputs guide](https://developers.openai.com/api/docs/guides/structured-outputs).

AI findings are labeled **interpretation**. Each needs an existing source ID. Unknown or missing IDs reject the entire synthesis, preserving the evidence report. A citation-ID check **does not prove that the excerpt supports the claim**. The conflict section is model-assisted; evidence-only runs explicitly say it was not assessed.

## Scope and controls

| Option | Behavior |
| --- | --- |
| `--source NAME` | Repeat for explicit feeds; otherwise choose channels by question keywords. |
| `--url URL` | Up to 8 public HTTPS articles. |
| `--days 14` | Default rolling publication window; 1–365 days. |
| `--limit 6` | Retain up to 6 sources by default; maximum 12. |
| `--catch-up` | Allow older items with their original dates and a visible label. |
| `--include-undated` | Allow sources whose publication time is unknown; label them. |
| `--as-of ISO_TIMESTAMP` | Reproduce date filtering; a date without time means midnight UTC. |
| `--out DIRECTORY` | Write to a new or empty directory; never overwrite an earlier report. |

Built-in channels: OpenAI Python SDK, Anthropic Python SDK, LangGraph, MCP Python SDK, vLLM, and the Hugging Face blog. GitHub discovery uses the public [releases endpoint](https://docs.github.com/en/rest/releases/releases#list-releases), without authentication, so public rate limits apply. A scan reads at most 30 releases or 60 feed entries per channel and attempts at most 12 feed-linked article reads. Each source request has a 15-second time budget and a 2 MB body cap. No blind retries.

The report preserves source URLs, publisher-provided publication dates and their provenance, retrieval timestamps, a text fingerprint, one short matching excerpt per source, exclusions, and failures. Dates are not inferred from model memory or from `dateModified`. Duplicate checks cover canonical URLs and identical normalized text, not semantic duplicates.

Exit codes: **0** = evidence produced (inspect coverage for partial failures), **2** = invalid invocation or failed/rejected AI synthesis, **3** = no qualifying evidence. A no-match scan still writes a report; it does not claim that nothing happened in the world.

## What is working in v0.1

- Live source discovery and read-only fetching, with explicit date and coverage checks.
- Local reports with expandable evidence details, freshness filters, and downloads.
- Optional tool-free OpenAI synthesis with a strict schema and citation-ID validation.
- Tests for stale/future/unknown dates, bad citations, duplicate sources, unreadable pages, request bounds, private-address rejection, escaping, and failure recovery.

The included MCP example is an **evidence-mode snapshot collected on November 27, 2026**, using a 90-day window. It is not a live news feed or an AI-generated answer. Its run settings and original dates are in [`examples/mcp-transport/report.json`](examples/mcp-transport/report.json).

**Validation boundary:** source collection was exercised against live public endpoints. The optional OpenAI path was tested with simulated API responses, including refusals and invalid citations; no paid live-model request was run during initial development. Do not interpret the example as evidence that semantic claim verification works.

## Develop

```sh
python3 -m unittest discover -s tests -v
python3 -m compileall -q research_scout
```

Architecture, threat boundaries, and next steps: [docs/design.md](docs/design.md).

## Next experiments

- Compare each generated claim against a larger evidence passage using an independent verifier and a hand-labeled evaluation set.
- Add optional search-provider discovery, with the same evidence requirements and bounded requests.
- Improve near-duplicate detection and relevance ranking; measure what was missed.
- Support full passages for private analysis while retaining short public excerpts.

MIT-licensed code. Third-party excerpts in the example retain their original owners' rights and link to their sources.
