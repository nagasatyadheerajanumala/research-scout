# Hosted Research Scout: what this project demonstrates

This is on-demand web RAG with an agent-directed follow-up loop. Retrieval happens for each question; there is no embedding model or vector database. D1 persists private jobs and spending records, not a semantic index.

```mermaid
flowchart TD
  U[Question in browser] --> J[Create private D1 session]
  J --> P[Plan subquestions and search]
  P --> B[Reserve API allowance]
  B --> W[OpenAI native web search]
  W --> F[Fetch observed public URLs]
  F --> E[Extract and rank bounded passages]
  E --> C[Draft claims with passage IDs]
  C --> V[Separate model verification]
  V --> Q[Validate IDs and exact quotes]
  Q --> R{First round?}
  R -->|Yes| G[Identify gaps and counterevidence]
  G --> B
  R -->|No| O[Report claims, sources, gaps and failures]
```

The implementation is intentionally explicit. The application controls the state transitions, maximum rounds, URL fetching, validation and billing ledger. The model chooses subquestions, search queries, source candidates, claims and follow-up questions. It cannot run shell commands, access the owner's machine, or freely call arbitrary tools.

## Engineering decisions

- **Inspectable evidence:** selected URLs must come from recorded search results. Search summaries alone do not become claim evidence. The app fetches source text and assigns stable passage IDs, timestamps and hashes.
- **Failure is part of the output:** unavailable pages, unmatched quotations and interrupted model calls remain visible. A failed check does not silently turn into a confident answer.
- **Separate drafting and verification:** this can expose unsupported claims, but correlated errors remain because both calls use the same model. An exact quote proves the quoted words were retrieved, not that the publisher or interpretation is correct.
- **Durable bounded work:** each browser request advances one saved step. A lease and version protect against concurrent execution, and ambiguous paid requests are not automatically retried.
- **Private temporary sessions:** bearer tokens live in sessionStorage and are hashed in D1. There is no public report listing. Access expires after 24 hours. See the web README for cleanup and provider-retention details.
- **Budget enforcement:** application-level reservations precede provider calls. Search allowances are held conservatively; known reasoning usage refunds unused allowance. The shared ledger is the spending backstop behind per-network limits.

## What is not proven

This project does not yet establish higher answer accuracy than a single-search baseline or another research product. The offline tests check behavior and boundaries, not general research quality. The saved live evaluations are small acceptance sets. Passage selection uses lexical matching, not a semantic reranker, and can miss important context.

A useful next evaluation would compare the same set of answerable, conflicting and unanswerable questions across: single-search answering, one-round RAG, and the two-round verified workflow. Report citation support precision, unsupported-claim rate, justified abstentions, source coverage, latency and total provider cost. Keep the questions and adjudication rubric fixed and publish failures alongside successes.

The portfolio claim is therefore concrete: a working, inspectable research workflow with hosted-system controls and documented limitations. It is not a claim to have solved hallucinations or outperformed commercial research agents.
