# Live acceptance checks

`python3 evals/run_live.py --out reports/live-acceptance` uses the signed-in Codex CLI and consumes account usage. It performs real research; the offline test suite does not.

The research question deliberately requires distinctions between optional output schemas, server MUST requirements, client SHOULD recommendations, execution failures, and protocol errors in a versioned MCP specification. Acceptance checks require observed native searches, follow-up searches, successful source reads, verification in both rounds, supported claims with evidence, and recorded model usage.

A second live call evaluates nine authored claim/evidence cases. The fixtures are synthetic and clearly identified in the script. They cover two supported claims, four contradicted claims, and three claims with insufficient evidence, including an unsupported compound claim and an instruction injected into source text. They are not a representative benchmark or an accuracy estimate.

## Saved records

- `results/2026-11-27-initial-attempt.json`: the initial run did not pass overall acceptance because several source reads failed. All nine semantic cases passed. The failures led to explicit HTML content negotiation for articles and a larger, still bounded document limit.
- `results/2026-11-27-acceptance.json`: final live acceptance record, paired with `examples/research-agent/report.json`.

Full source snapshots remain local under `.scout/evidence/`. The committed example contains only the public report, short quotations, source fingerprints, and audit trail.
