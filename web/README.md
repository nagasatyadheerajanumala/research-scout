# Research Scout on the web

The hosted application uses OpenAI's Responses API with native web search, Cloudflare Pages Functions, and D1. The Python CLI remains a separate local mode using Codex sign-in. No browser or hosted request can invoke that local CLI.

## Development

Node 24 is used for the test SQLite adapter. Production has no npm runtime dependencies.

```sh
cd web
npm ci --ignore-scripts
npm test
npm run dev
```

The development server prints a loopback URL and prominently labels **local test fixtures**. It exercises the actual API handler and database queries, with deterministic model/source adapters. It is not a live research demonstration. Production bundles exclude the fixture adapters entirely.

## Cloudflare deployment

1. Create a D1 database and execute `schema.sql` using its dashboard console or Wrangler.
2. Bind it to the Pages production environment as `SCOUT_DB`.
3. Add `OPENAI_API_KEY` as an **encrypted secret**, never a frontend/build constant.
4. Set `SCOUT_DAILY_LIMIT_USD` to the owner-approved daily OpenAI allowance. Missing, zero or invalid values disable new research. Currently the portfolio owner approved **5 USD/day**. This does not change an OpenAI account-wide spending setting or cover other uses of the key.
5. Run `node build.mjs /absolute/path/to/portfolio-repo`. This copies static assets to `dist/research-scout/app` and bundles the server handler to `functions/api/research-scout/[[path]].js`.
6. Commit those generated assets with their source revision recorded in the portfolio, then deploy through the existing GitHub Pages integration. The portfolio's build command remains `python3 build.py`.

The API accepts only the main portfolio's known production hostnames. Configure this allowlist for a fork. Preview deployments have no production secret and cannot run paid research by default.

## Research execution

Each request advances one durable step: plan → search → read selected sources → draft → verify → reflect → follow-up search/read → revised draft → verify. There are at most eight paid calls, two web-search rounds, six fetched sources and five final claims. A source read failure is preserved; it does not count as evidence. Only URLs in completed search source records or native API citation annotations can enter the fetch queue. Generated URL selections are preferences: tracking-only differences are matched, and missing or mismatched selections are backfilled from provider-recorded candidates. Invented URLs and unfinished tool events are never fetched. Selection counts are saved with each search round. The verifier runs separately and must check every claim. Exact 5–25 word quotes must match known passages; otherwise the verdict is downgraded to insufficient.

The browser must remain open to advance the job. Refreshing the same tab resumes committed state. D1 leases plus version checks prevent concurrent callers from duplicating a paid step. If a lease expires after an ambiguous failure, the run stops with a partial report rather than retrying a potentially billed request. Deleting a job erases its report and prevents an in-flight request from resurrecting it, although a model request already in progress can still finish and incur its reserved cost.

## Cost and abuse bounds

Standard pricing is pinned to `gpt-5.4-mini-2026-03-17` with `service_tier: default`: $0.75/M input tokens, $4.50/M output tokens, and $0.01/web-search call, checked November 27, 2026. See the [model card](https://developers.openai.com/api/docs/models/gpt-5.4-mini) and [tool pricing](https://developers.openai.com/api/docs/pricing). Recheck these before changing the model, tier or limits.

Before every paid step, a single conditional SQL insert reserves a conservative bound from a shared ledger: $0.05 for reasoning, $0.25 for web search. Input packets are limited to 26,000 UTF-8 bytes; output is capped at 4,000 tokens. The request asks for one tool call with parallel calls disabled and a low context setting (documented search context maximum 128k). The parser counts completed events, ignores unfinished attempts and accepts at most two completed tool events per round; the allowance covers two search events. Provider-returned event counts are checked rather than assumed to equal the requested maximum. Known successful reasoning usage settles its reservation down. Search steps retain the full bounded allowance because search content may be accounted separately from response token usage; ambiguous failures also retain their allowance. No automatic provider retries. The daily boundary is America/New_York. A run can stop partway if the next reservation cannot fit. This is application accounting, not a guarantee against future vendor price changes or key use outside this application.

Three new investigations per network per day, four simultaneous steps globally, and 100 new jobs/day cap anonymous usage. Network identities are day-scoped hashes salted with the server secret. Deleting a report does not remove its rate-limit record. IP throttles can inconvenience shared networks and are not bot identity verification; the global cost ledger is the final spending backstop. Cloudflare's free-plan quotas remain separate.

## Privacy and limitations

A random 256-bit session token is kept in browser sessionStorage and sent only in a request header. D1 stores its hash. No public report index or token URLs. API responses are no-store. Access expires after 24 hours; expired application records are lazily removed on subsequent job creation. Cloudflare backup retention and OpenAI platform retention are separate from application access expiry. Requests use `store:false`; do not describe that as zero retention.

Source retrieval allows public HTTPS hostnames, no credentials, ports other than 443, IP literals, known local domains, or unchecked redirects. It carries no visitor cookies or private headers. This reader runs on Cloudflare, not a visitor's device or private network. It is not a general-purpose URL proxy. It reads at most 1MB within 18 seconds, supports HTML/text rather than PDF or JavaScript rendering, and extracts two bounded passages per source. Extraction may miss context or lack reliable publication dates. The semantic verifier can still be wrong; separate calls to the same model are not independent models. Public exports omit full source text and include at most 25 quoted words per source.

## Tests

`tests/hosted.test.mjs` covers the full two-round state machine, private access, idempotency, concurrent execution, atomic budget reservation/refund, unknown failures, exhausted budgets, expiry, cancellation races, rate limits, exact quote checks, private URL/redirect rejection, search provenance, and cross-origin rejection. Live acceptance must additionally exercise an actual paid provider run on the deployment. Do not represent fixture tests as live acceptance.
