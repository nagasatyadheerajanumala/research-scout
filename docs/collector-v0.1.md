# Research Scout v0.1 — design and boundaries

## Goal

A solo startup engineer should be able to inspect the evidence behind an engineering brief in minutes. The first version prioritizes traceability and honest failure over broad search coverage. It runs locally, needs no database or background service, and cannot publish or mutate external systems.

## Flow

```text
Question + source/date/request budgets
    -> explicit channels or keyword source plan
    -> public release/feed discovery + supplied URLs
    -> publication window + relevance selection
    -> read source -> duplicate check -> matching excerpt
    -> optional tool-free synthesis -> citation-ID validation
    -> local HTML / Markdown / JSON + exclusions and unknowns
```

The collector is useful without a model. The optional model performs interpretation, suggested engineering implications, and potential conflict comparison. It is never the authority for URLs or publication dates. No generated statement is labeled a verified fact.

## Contract

`collect(question, channels, urls, days, limit, as_of, ...)` returns schema version 1. The output includes `plan`, `sources`, `findings`, `conflicts`, `not_verified`, `exclusions`, `errors`, and optional numeric `usage`.

Each source has a stable ID within its run, URL, title, origin, original publication value or null, date provenance, retrieval time, freshness label, prerelease flag, matching excerpt, and SHA-256 of the normalized fetched text. IDs are not stable across runs. Full source text is held in memory during a run, not exported. The fingerprint detects equality; without retained full text it is not an archival verification service.

`synthesize(report, model, key)` makes one bounded Responses request, requires completed JSON, validates shape and citation membership, then atomically applies the generated fields. Refusal, truncation, malformed JSON, missing references, and fake IDs leave the original evidence intact. At most 6 findings and 2 conflict candidates are accepted. At least two different source IDs are required for a conflict candidate, but this is not a test of logical incompatibility.

## Networking and trust

- Source requests carry no cookies, API keys, or GitHub credentials.
- Source URLs must use HTTPS on port 443. DNS results must all be public IPs. The socket connects to a checked IP while TLS validates the original hostname, avoiding a second DNS lookup at connect time.
- Redirect targets are checked again, with at most three redirects. Model POSTs refuse redirects. API credentials can go only to the fixed OpenAI Responses endpoint.
- Response bodies and read budgets are bounded. Network/parse failures are recorded. DNS resolution uses the operating system and may exceed the request timeout on an unhealthy resolver; this is a local CLI, not a hardened public fetch service.
- Source content is untrusted. It cannot execute shell commands or invoke tools. HTML output escapes it, and link output allows only HTTPS. Model instructions frame it as data, but prompt injection could still distort interpretation; that remaining risk is explicit.
- Do not expose this CLI as a multi-user network service without a separate egress policy, authentication, isolation, and abuse controls.

## Selection and date tradeoffs

Keyword intersection is transparent and inexpensive but misses synonyms. Rankings prefer items within the requested window, then keyword overlap, then date. Multi-channel runs retain at most two items per origin to preserve diversity. Feed coverage is bounded, so this cannot promise the latest item across the whole internet.

Only explicit publication fields are accepted. Retrieval time, Atom `updated`, and HTML `dateModified` are not original publication dates. Conflicting publication metadata becomes unknown. A page publication field can disqualify a feed entry. A feed's publication date is used if the page has no such field; this provenance remains visible. Unzoned dates are interpreted as UTC. We do not independently authenticate publishers' timestamps.

Exact URL and text deduplication is conservative; distinct versions with similar titles remain separate. Public reports use excerpts of at most 25 whitespace-delimited words per retained source. This keeps them inspectable, but it also limits the context available to optional synthesis. A source quotation is evidence of what the publisher wrote, not of runtime behavior or benchmark validity.

## Reliability and scale

The serial workflow favors simple, reproducible failure behavior. A typical run performs several HTTPS reads and optionally one model request. There is no queue, storage service, billing account, scheduler, or automatic publishing hook. Existing output directories are protected from overwrite. Partial source failure yields a report with coverage errors; complete absence of evidence has exit code 3. Paid model calls are never automatically retried after ambiguous failures.

If this becomes a hosted product, revisit concurrency, per-host limits, persistent source snapshots, search-provider quotas, retention/privacy, and an entailment evaluation set before adding automatic distribution.
