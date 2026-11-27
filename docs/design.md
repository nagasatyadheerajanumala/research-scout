# Research Scout v0.2 — design and boundaries

## Purpose

Turn a focused technical question into an inspectable, bounded research run. The application searches the public web, reads documents, drafts candidate claims, verifies them against source passages, then researches gaps and checks the revised claims. It runs locally and has no automatic publishing or email capability.

## Control flow

```text
Question + budgets
  -> plan subquestions and initial queries
  -> native live web search -> observed result URLs
  -> fetch selected documents -> dated provenance + hashed snapshots
  -> select source passages with stable offsets
  -> draft claims referencing those passages
  -> separate semantic verifier -> exact quote/reference checks
  -> reflect on gaps, failed reads, exceptions, and counterevidence
  -> new web queries -> more documents -> new draft -> new verification
  -> supported answer + rejected claims + gaps + complete audit
```

`ResearchAgent` owns the loop; a model cannot change its budgets or write reports. Defaults allow two rounds, four logical search calls, ten retained documents, and fourteen total model calls. There is room reserved for later-round sources. At most twice the document limit is attempted. A logical search can expand into several backend queries; every observed query is logged, but this is not an exact billing limit.

## Model boundary

The Codex CLI adapter uses the official CLI's saved sign-in. It never reads or copies authentication files. Each call starts in a fresh temporary directory with user configuration and project instructions disabled, an ephemeral session, read-only sandbox, shell tools disabled, and plugins/hooks disabled. The process receives only a small runtime environment allowlist.

Only source discovery enables live web search. Planning, drafting, reflection, and verification have web search disabled and receive structured input. Structured JSON output is validated again by the application. Unexpected command, file-change, MCP, or collaboration tool events reject the call. Calls time out after 150 seconds, terminate their process group, and are not automatically retried.

The default drafter and verifier are separate stateless calls to the same model, not independently trained judges. A separate accessible verification model can be selected with `--verify-model`. Model/search usage and stage timings appear in the audit; hidden reasoning and raw provider logs do not.

## What counts as evidence

Search snippets are leads, not evidence. A selected URL must appear in the actual native search result events. The application then fetches that URL itself. GitHub file links use the corresponding raw content URL, preserving both addresses. Article requests prefer readable HTML/plain text instead of application state JSON.

The fetcher accepts public HTTPS destinations only. Every DNS result must be a public IP, connections pin a checked address while retaining hostname TLS checks, and redirect targets are revalidated. Source requests carry no credentials or cookies. Reads have a 15-second budget, a 2 MB body cap, and at most three redirects. DNS resolution uses the OS resolver and can exceed the nominal deadline on an unhealthy resolver.

Documents above 500,000 normalized characters are rejected. The verifier receives up to six relevance-ranked passages per document, each at most 1,200 characters with overlap. Every passage retains its offset in the normalized source snapshot. This bounds context but can omit important context; ranking is a heuristic, not a guarantee. Matching URLs and identical text hashes are deduplicated.

Only explicit original-publication metadata is accepted. A version in a URL, a retrieval timestamp, or a modification date is not a publication date. Conflicting or absent metadata remains unknown; future-dated sources are rejected. The agent can read historic specifications when the question calls for them.

## Verification contract

The drafter proposes at most six claims and must cite existing passages. The verifier considers all supplied passages, not only the proposed citations. It must preserve version, entity, time, numbers, scope, conditions, and modal strength. Its three verdicts are:

- **Supported:** the retrieved passages entail every part of the claim.
- **Contradicted:** the passages explicitly establish the opposite.
- **Insufficient:** evidence is absent, ambiguous, mixed, or supports only part of a compound claim.

Every supported or contradicted verdict requires one or two contiguous 5–25-word evidence quotations. Code validates passage IDs, exact normalized quotation membership, and source offsets. Missing verdicts reject the verification stage; invented quotes or references downgrade the affected claim to insufficient. A later draft is never published as accepted if its verification fails.

These controls establish traceability and a model judgment of source entailment. They do not establish that a publisher is correct, that sources are independent, or that the model has interpreted all evidence correctly. Instructions embedded in source text remain untrusted data; the live evaluation includes an injection case, but that does not prove immunity to prompt injection.

## Reports and failure behavior

The public report uses schema version 2. It includes the question, subquestions, budgets, actual searches, source provenance, claim verdicts, passage references, source offsets, gaps, errors, stop reason, and model-call usage. Only supported claims enter the accepted answer; other verdicts remain visible. At most one short quotation per source is included in the shareable report.

Full normalized documents and selected passages are stored separately under gitignored `.scout/evidence/<run timestamp>/documents.json`. These local snapshots permit comparison with source hashes and offsets but are not uploaded with the report. Source IDs are local to a run. The website hosts a saved example, not an interactive research API.

A run with errors, missing requested follow-up, or no supported claims returns partial status and CLI exit code 3. Clean bounded completion returns 0; it can still contain unresolved questions. Invalid options return 2. Existing nonempty report directories are protected from overwrite. Account usage is not retried automatically after ambiguous provider failure.

## Validation

Offline tests exercise URL provenance, quote grounding, missing evidence, forbidden tools, budget stops, failed verification, source failures, long-document selection, reusable agent state, safe output, and the retained collector.

`evals/run_live.py` checks an actual two-round research run, recorded native searches, successful source reads, re-verification, and model usage. It then evaluates nine authored semantic cases using the real verifier. These cover supported claims, false requirements, missing metrics, a partially supported compound claim, and instructions embedded in a source. Saved results describe observed outcomes, not general accuracy. See `evals/results/` and the example report.

The older no-model feed collector remains available as `collect`. Its architecture and narrower guarantees are documented in [collector-v0.1.md](collector-v0.1.md).
