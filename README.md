# Research Scout

**A bounded research agent that searches, follows up, and checks its claims.**

Research Scout takes a question through an actual loop: plan searches → discover sources on the web → read source passages → draft claims → verify each claim in a separate model call → research gaps or counterevidence → verify again. It produces a report that separates supported claims, contradicted claims, and insufficient evidence.

[Project page](https://dheerajanumala.com/research-scout) · [Web app beta](https://dheerajanumala.com/research-scout/app/) · [Saved CLI research report](https://dheerajanumala.com/research-scout-demo/)

## Use it in your browser

The hosted beta in [`web/`](web/) uses OpenAI API web search, direct source reads, follow-up research and separate claim verification. It includes progress, private session access, and HTML/Markdown/JSON downloads. Cloudflare Pages Functions run the backend; D1 persists the job and enforces a shared daily budget. The key is a server-side secret, never part of the browser bundle.

See [`web/README.md`](web/README.md) for deployment, the 24-hour access window, concurrency and spending controls, and the smaller hosted research limits. The browser must remain open while research progresses. The Python CLI below is still available for larger local runs.

## Start with the code

| File | What it implements |
| --- | --- |
| [`agent.py`](research_scout/agent.py) | The research loop, follow-up decisions, budgets, and failure recovery |
| [`search.py`](research_scout/search.py) | Live web search; selected URLs must appear in observed search results |
| [`documents.py`](research_scout/documents.py) | Source fetching, text fingerprints, and passages with source offsets |
| [`verification.py`](research_scout/verification.py) | Separate semantic claim review plus exact-quote validation |
| [`models.py`](research_scout/models.py) | Restricted Codex CLI adapter using your existing sign-in |
| [`agent_report.py`](research_scout/agent_report.py) | HTML, Markdown, audit JSON, and separate local evidence snapshots |
| [`cli.py`](research_scout/cli.py) | Commands and options |
| [`web/server/`](web/server/) | Hosted API, OpenAI provider, durable research steps, access and budget controls |
| [`web/public/`](web/public/) | Browser question form, progress, report and downloads |
| [`tests/`](tests/) · [`evals/`](evals/) | Offline failure-path tests and live acceptance checks |

## Run real research

Requires **Python 3.11+**, macOS or Linux, and a signed-in [Codex CLI](https://developers.openai.com/codex/cli/). The adapter was tested with `codex-cli 0.171.0`. It uses the official CLI's saved authentication and consumes your account's model/search usage; it does not read or copy credentials. No separate search API key is needed.

```sh
git clone https://github.com/nagasatyadheerajanumala/research-scout.git
cd research-scout
codex login
python3 -m research_scout research \
  "In MCP 2025-06-18, is outputSchema mandatory, and how should tools signal execution errors?"
```

Open the printed `index.html` path. This CLI workflow runs locally. The separate web application uses a hosted OpenAI API backend. Neither mode automatically publishes or emails a report.

For an installed command, use a virtual environment and `python3 -m pip install .`, then `research-scout research "your question"`.

## What happens in a run

1. **Plan:** the model turns the question into subquestions and initial search queries, preserving requested versions and dates.
2. **Search:** native live web search runs through Codex. The adapter records actual search events and results. A model-suggested URL absent from those results is rejected.
3. **Read:** the application fetches selected public HTTPS documents. It keeps relevant passages, original URLs, date provenance, text hashes, and offsets. Search snippets are not treated as evidence.
4. **Draft:** the model proposes up to six factual claims, citing specific fetched passages.
5. **Verify:** a separate, stateless model call checks each claim's meaning against the passages, including scope, conditions, versions, numbers, and MUST/SHOULD distinctions. It returns `supported`, `contradicted`, or `insufficient`. Its evidence quotes must also exactly match the fetched passages; a fabricated quote downgrades the claim to insufficient.
6. **Follow up:** the model chooses new searches for unresolved subquestions, exceptions, or counterevidence. The next round fetches more sources and repeats drafting and verification.
7. **Report:** only supported claims go into the accepted answer. Rejected claims, gaps, search history, budget limits, and errors remain inspectable.

By default, drafting and verification use separate calls to the same model. `--verify-model MODEL_ID` lets you choose another model your Codex account can access. This is model-assisted source verification, **not independent proof that a publisher is correct**, and it can still miss context or misjudge a passage.

## Control the scope

```sh
python3 -m research_scout research "Your question" \
  --rounds 2 --max-searches 4 --max-sources 10 --max-model-calls 14 \
  --out reports/my-question
```

| Option | Default and boundary |
| --- | --- |
| `--rounds` | 2; accepts 1–4 |
| `--max-searches` | 4 logical search calls; accepts 1–8 |
| `--max-sources` | 10 documents; accepts 1–16; space is reserved for later rounds |
| `--max-model-calls` | 14 total planning/search/draft/verification calls; accepts 3–24 |
| `--model` | CLI default model; optionally choose an accessible model ID |
| `--verify-model` | Same model, separate call; optionally choose a different model |
| `--out` | A new timestamped directory; existing reports are not overwritten |

A native search call may expand into multiple backend queries. The audit records the observed queries; the logical search budget is not a billing guarantee. Each model call times out after 150 seconds without an automatic retry. Source reads have a 15-second budget and a 2 MB response cap. Documents are limited to 500,000 normalized characters; up to six 1,200-character passages per document enter the model context. At most twice the source limit is attempted. These are bounded runs, not exhaustive research.

Exit code **0** means the bounded research run completed with supported claims and no recorded errors. **3** means partial/unresolved research; the report still includes available evidence and the reason it stopped. Invalid command options use exit code **2**.

## Inspect and share the output

The report directory contains `index.html`, `report.md`, `report.json`, `report.css`, and `report.js`. It can be opened directly in a browser or served as static files. The JSON contains claim verdicts, passage references, source offsets/hashes, actual search queries, and model-call usage.

Full fetched text and passages are saved separately under `.scout/evidence/`, which is gitignored. They support local inspection and replay; they are not included in the shareable report. Public reports contain at most one short source quotation per document. No source credentials, provider tokens, or model chain-of-thought are saved.

## Test it

Offline tests do not call models or the network:

```sh
python3 -m unittest discover -s tests -v
```

An optional GitHub Actions template is in `docs/github-actions-tests.yml`. Copy it to `.github/workflows/tests.yml` with a connection that can manage workflows to enable the offline suite on pushes and pull requests. CI is not enabled by the template alone.

Live acceptance checks use your signed-in Codex account. They run a real research question and a separate nine-case semantic evaluation covering modal strength, unsupported numbers, compound claims, release restrictions, and an instruction embedded in source text:

```sh
python3 evals/run_live.py --out reports/live-acceptance
```

To avoid repeating a research run you just completed:

```sh
python3 evals/run_live.py \
  --research-report reports/my-question/report.json \
  --out reports/live-acceptance
```

The authored cases are a small acceptance set, not a general accuracy benchmark. See the saved validation record in `evals/results/` for what was actually exercised.

## Keep the simpler collector

The original v0.1 feed workflow is still available as **`collect`**. In v0.2, `research` runs the agent above.

```sh
python3 -m research_scout sources
python3 -m research_scout collect "MCP tool validation" --source mcp-python --days 90
```

`collect` requires no model sign-in or key. Its optional `--ai --model MODEL_ID` mode uses `OPENAI_API_KEY` for one synthesis request; it does **not** perform the iterative research/verification loop. The old evidence-only example is retained under `examples/mcp-transport/` for comparison.

## Limits

- Search ranking and passage selection can miss relevant evidence; contradictory sources may remain undiscovered.
- Supported claims reflect a model judgment over retrieved passages. Exact-quote checks prevent invented evidence strings, not every reasoning mistake.
- Only public HTML/plain-text documents are fetched. PDFs, login-gated pages, and JavaScript-only content may fail; failures are recorded.
- Unknown publication dates remain unknown. A versioned URL is not proof of a publication date.
- The Codex adapter uses an isolated temporary working directory, read-only sandbox, disabled shell tools, disabled plugins/hooks, and no project instructions. Reasoning calls also disable web search. This is a local CLI, not a hardened multi-user service.

[Architecture and trust boundaries](docs/design.md). MIT-licensed code; third-party source material retains its original rights.
