"""Portable research reports with claim verdicts and the actual research trail."""

from dataclasses import asdict
from html import escape as e
from hashlib import sha256
import json
from pathlib import Path

from .report import markdown_text as md, safe_url


def render_agent_markdown(r):
    supported = [c for c in r["claims"] if c["verdict"] == "supported"]
    lines = ["# Research Scout", "", md(r["question"]), "", f"Run: {r['generated_at']} · {r['status']} · v{r['agent_version']}", "",
             "## Supported by retrieved evidence", "", "Each claim passed a separate model review and exact-quote checks. This is not independent proof of the underlying facts.", ""]
    for c in supported:
        refs = ', '.join(dict.fromkeys(ref['source_id'] for ref in c['evidence']))
        lines += [f"- {md(c['claim'])} [{refs}]", f"  - Verification: {md(c['reason'])}"]
    if not supported:
        lines.append("No claims passed verification. The research question remains unresolved.")
    lines += ["", "## Claims not accepted", ""]
    for c in r["claims"]:
        if c["verdict"] != "supported":
            lines += [f"- **{c['verdict']}**: {md(c['claim'])}", f"  - {md(c['reason'])}"]
    lines += ["", "## Sources", ""]
    for s in r["sources"]:
        date = s['published'][:10] if s['published'] else 'publication date unknown'
        lines += [f"### {s['id']}: {md(s['title'])}", "", f"[Original source](<{safe_url(s['url'])}>) · {date}", "",
                  f"Date evidence: {md(s['date_basis'])}. Retrieved: {s['retrieved_at']}.", ""]
        if s["excerpt"]:
            lines += ["> " + md(s["excerpt"]), ""]
    lines += ["## Follow-up research", ""]
    for search in r["searches"]:
        lines.append(f"- Round {search['round']}: {md(search['query'])}")
    lines += ["", "## Not verified", ""] + ["- " + md(x) for x in r["not_verified"]]
    lines += ["", f"Stopped: {r['stop_reason']}. Model calls: {r['model_calls']}. Source read attempts: {r['source_read_attempts']}.", ""]
    if r["errors"]:
        lines += ["## Run errors", "", "```json", json.dumps(r["errors"], indent=2), "```", ""]
    return '\n'.join(lines)


def render_agent_html(r):
    assets = Path(__file__).parent / 'assets'
    asset_version = sha256((assets/'report.css').read_bytes() + (assets/'report.js').read_bytes()).hexdigest()[:12]
    report_version = sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()[:12]
    supported = sum(c["verdict"] == "supported" for c in r["claims"])
    rounds = len([t for t in r['trace'] if t['stage'] == 'round'])
    claims = []
    for c in r["claims"]:
        source_ids = list(dict.fromkeys(ref['source_id'] for ref in c['evidence']))
        refs = ' '.join(f'<a href="#{sid}">{sid}</a>' for sid in source_ids)
        label = {'supported':'Supported by sources','contradicted':'Contradicted — excluded from answer','insufficient':'Insufficient evidence — excluded from answer'}[c['verdict']]
        claims.append(f'''<article class="claim-card {c['verdict']}" data-verdict="{c['verdict']}"><span class="pill">{label}</span><h3>{e(c['claim'])}</h3><p class="refs">{refs}</p><details><summary>Why this verdict?</summary><p>{e(c['reason'])}</p><p class="date">A separate model evaluated the claim against fetched passages. Quoted evidence was then matched to the source text in code.</p></details></article>''')
    sources = []
    for s in r["sources"]:
        date = s['published'][:10] if s['published'] else 'Publication date unknown'
        quote = f'<blockquote>{e(s["excerpt"])}</blockquote>' if s['excerpt'] else '<p class="date">Read during research; not quoted by the final verifier.</p>'
        sources.append(f'''<article class="evidence-card" id="{s['id']}"><div class="card-meta"><span class="source-id">{s['id']}</span><span>{e(date)}</span></div><h3><a href="{e(safe_url(s['url']), quote=True)}" rel="noreferrer">{e(s['title'])}</a></h3>{quote}<details><summary>Inspect source provenance</summary><dl><dt>Publication date evidence</dt><dd>{e(s['date_basis'])}</dd><dt>Retrieved</dt><dd>{e(s['retrieved_at'])}</dd><dt>Passages read by the verifier</dt><dd>{s['passage_count']}</dd><dt>Retrieved text fingerprint</dt><dd class="fingerprint">{s['text_sha256']}</dd></dl><a href="{e(safe_url(s['retrieved_url']), quote=True)}" rel="noreferrer">Open retrieved document</a></details></article>''')
    searches = ''.join(f'<li><span class="eyebrow">Round {s["round"]}</span><p>{e(s["query"])}</p><small>{len(s.get("selected_urls", []))} URLs selected from observed search results</small></li>' for s in r['searches'])
    gaps = ''.join(f'<li>{e(x)}</li>' for x in r['not_verified'])
    trace = e(json.dumps({"stop_reason":r['stop_reason'],"budget":r['budget'],"trace":r['trace'],"errors":r['errors'],"provider_calls":r['provider_calls']},indent=2))
    empty = '<p class="empty">No claims passed verification. The question remains unresolved.</p>' if not r['claims'] else ''
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><title>Research Scout — {e(r['question'])}</title><meta name="description" content="A research agent report with live search, follow-up questions, and individually verified claims."><link rel="stylesheet" href="report.css?v={asset_version}"><script src="report.js?v={asset_version}" defer></script></head><body><a class="skip" href="#main">Skip to research report</a><header class="masthead"><a class="brand" href="https://dheerajanumala.com/research-scout">Research Scout<span>.</span></a><span class="edition">Research report / v0.2</span></header><main id="main">
<section class="hero"><p class="eyebrow">Web research · follow-up · claim verification</p><h1>{e(r['question'])}</h1><p class="intro">The answer, the evidence, and the research that connected them.</p><div class="report-stats"><div><strong>{supported} / {len(r['claims'])}</strong><span>claims supported</span></div><div><strong>{rounds}</strong><span>research rounds</span></div><div><strong>{len(r['sources'])}</strong><span>sources read</span></div></div><div class="actions"><a href="report.md?v={report_version}" download>Download Markdown</a><a href="report.json?v={report_version}" download>Download audit JSON</a><a href="#trail">Follow the research</a></div></section>
<aside class="scope"><strong>What “supported” means here</strong><p>A separate model call judged each claim against fetched source passages. Code checked that its evidence quotes actually occur in those passages. A model can still miss context or make mistakes; this is source-based verification, not proof that the world matches the sources.</p><p>Saved run: {e(r['generated_at'][:19].replace('T',' '))} UTC. Execution status: {e(r['status'])}. This page does not run new searches.</p></aside>
<section><div class="section-top"><div><p class="eyebrow">Claim by claim</p><h2>What the evidence supports.</h2></div><label class="filter" hidden>Show claims<select id="claim-filter"><option value="all">All verdicts</option><option value="supported">Supported</option><option value="rejected">Not accepted</option></select></label></div><p id="claim-count" role="status" aria-live="polite"></p><div class="claim-grid">{''.join(claims)}</div>{empty}</section>
<section id="trail"><p class="eyebrow">Not a one-shot answer</p><h2>The research trail.</h2><ol class="research-trail">{searches}</ol><p class="date">Stopped because: {e(r['stop_reason'])}. {r['model_calls']} model calls; {r['source_read_attempts']} source read attempts.</p></section>
<section><p class="eyebrow">Open the original</p><h2>The sources.</h2><div class="evidence-grid">{''.join(sources)}</div></section>
<section class="limits"><div><p class="eyebrow">Keep the uncertainty</p><h2>Not verified.</h2><ul>{gaps}</ul></div><div><h3>Bounded research</h3><p>The run can stop with unanswered questions. Search results are leads, not evidence. Only successfully fetched passages are given to the claim verifier.</p><p>The full text snapshots stay local to the operator. This shareable report includes short excerpts, source hashes, passage references, and the research log.</p></div></section>
<section><h2>Run log.</h2><details><summary>Inspect searches, checks and errors</summary><pre>{trace}</pre></details></section></main><footer><p>Built with Research Scout. Every accepted claim keeps a path back to its evidence.</p><a href="https://github.com/nagasatyadheerajanumala/research-scout">Source code & setup</a></footer></body></html>'''


def write_agent_report(report, destination, documents, private_root=None):
    dest = Path(destination)
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        raise ValueError("Output directory must be new or empty")
    dest.mkdir(parents=True, exist_ok=True)
    (dest/'report.json').write_text(json.dumps(report, indent=2, ensure_ascii=False)+'\n')
    (dest/'report.md').write_text(render_agent_markdown(report))
    (dest/'index.html').write_text(render_agent_html(report))
    assets = Path(__file__).parent/'assets'
    for name in ('report.css','report.js'):
        (dest/name).write_text((assets/name).read_text())
    private = Path(private_root or '.scout/evidence') / report['generated_at'].replace(':','-')
    private.mkdir(parents=True, exist_ok=True)
    (private/'documents.json').write_text(json.dumps([asdict(d) for d in documents], ensure_ascii=False, indent=2))
    return private/'documents.json'
