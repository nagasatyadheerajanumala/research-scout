"""Portable reports: escaped HTML, Markdown, and a machine-readable evidence record."""

from html import escape
import json
from pathlib import Path
import re
from urllib.parse import urlsplit


def safe_url(value):
    try:
        p = urlsplit(value)
        if p.scheme == "https" and p.hostname and not p.username and not p.password and not re.search(r"[\s<>\"']", value):
            return value
    except ValueError:
        pass
    return "#"


def date_label(source):
    return source["published"][:10] if source.get("published") else "Publication date unknown"


def markdown_text(value):
    return re.sub(r"([\\`*_{}\[\]()#+.!|>-])", r"\\\1", escape(str(value))).replace("\n", " ")


def render_markdown(r):
    lines = ["# Research Scout", "", markdown_text(r["question"]), "",
             f"Mode: {r['mode']} · As of: {r['as_of']} · Collected: {r['generated_at']}", "",
             "## Scope", "", markdown_text(r["plan"]["method"]), "",
             f"Window: {r['plan']['days']} days. Channels: {', '.join(r['plan']['channels']) or 'provided URLs only'}.", ""]
    if r["findings"]:
        lines += ["## AI interpretation — review against evidence", ""]
        for f in r["findings"]:
            refs = ", ".join(f["citations"])
            lines += [f"- {markdown_text(f['claim'])} [{refs}]", f"  - Suggested implication: {markdown_text(f['implication'])}"]
    lines += ["", "## Evidence", "", "Excerpts are publisher statements; matching the source text does not prove the claim.", ""]
    for s in r["sources"]:
        lines += [f"### {s['id']}: {markdown_text(s['title'])}", "",
                  f"{date_label(s)} · {s['freshness']} · {'Prerelease' if s['prerelease'] else 'Release status not independently checked'}", "",
                  f"> {markdown_text(s['excerpt'])}", "", f"[Read source](<{safe_url(s['url'])}>)", "",
                  f"Date evidence: {markdown_text(s['date_basis'])}. Excerpt: matched to normalized retrieved text.", ""]
    lines += ["## Conflicting accounts", ""]
    if r["conflicts"]:
        for c in r["conflicts"]:
            lines.append(f"- Model-flagged: {markdown_text(c['description'])} [{', '.join(c['citations'])}]")
    else:
        lines.append("Not assessed in evidence mode." if r["mode"] == "evidence" else "The model flagged no conflicts in this small evidence packet; this is not proof of agreement.")
    lines += ["", "## Not verified", ""] + ["- " + markdown_text(x) for x in r["not_verified"]]
    lines += ["", "## Coverage log", "", "```json", json.dumps({"exclusions": r["exclusions"], "errors": r["errors"]}, indent=2), "```", ""]
    return "\n".join(lines)


def render_html(r):
    e = escape
    sources = []
    for s in r["sources"]:
        extra = '<span class="pill warning">Prerelease</span>' if s["prerelease"] else ""
        sources.append(f'''<article class="evidence-card" id="{s['id']}" data-status="{e(s['freshness'])}">
<div class="card-meta"><span class="source-id">{s['id']}</span><span>{e(s['origin'])}</span><span class="pill">{e(s['freshness'])}</span>{extra}</div>
<h3><a href="{e(safe_url(s['url']), quote=True)}" rel="noreferrer">{e(s['title'])}</a></h3>
<p class="date">{e(date_label(s))}</p><blockquote>{e(s['excerpt'])}</blockquote>
<details><summary>Inspect this evidence</summary><dl><dt>Excerpt check</dt><dd>Matched to normalized retrieved text. This does not verify the claim itself.</dd><dt>Date evidence</dt><dd>{e(s['date_basis'])}</dd><dt>Retrieved (UTC)</dt><dd>{e(s['retrieved_at'])}</dd><dt>Text fingerprint (SHA-256)</dt><dd class="fingerprint">{s['text_sha256']}</dd></dl><a href="{e(safe_url(s['url']), quote=True)}" rel="noreferrer">Open original source</a></details></article>''')
    findings = ""
    if r["findings"]:
        cards = []
        for f in r["findings"]:
            refs = " ".join(f'<a href="#{sid}">{sid}</a>' for sid in f["citations"])
            cards.append(f'<article class="finding"><p>{e(f["claim"])} <span class="refs">{refs}</span></p><p class="implication"><strong>Suggested implication</strong> {e(f["implication"])}</p></article>')
        findings = '<section><p class="eyebrow">Model interpretation · human review needed</p><h2>What it may mean.</h2>' + ''.join(cards) + '</section>'
    conflict_text = ("Conflicts have not been assessed. Evidence mode collects excerpts; it does not compare their meaning."
                     if r["mode"] == "evidence" else "The model flagged no conflicts in this small evidence packet. This is not proof that the sources agree.")
    conflicts = ''.join(f'<li>{e(c["description"])} <span class="refs">' + ' '.join(f'<a href="#{sid}">{sid}</a>' for sid in c['citations']) + '</span></li>' for c in r["conflicts"])
    conflict_html = '<ul>' + conflicts + '</ul>' if conflicts else '<p>' + conflict_text + '</p>'
    unknowns = ''.join(f'<li>{e(v)}</li>' for v in r["not_verified"])
    log = e(json.dumps({"plan": r["plan"], "exclusions": r["exclusions"], "errors": r["errors"], "usage": r["usage"]}, indent=2))
    mode = 'AI-assisted brief' if r['mode'] == 'ai-assisted' else 'Evidence report · no AI synthesis'
    empty = '<p class="empty">No readable sources matched this scope. Check the coverage log, broaden the window, or provide an original source URL.</p>' if not sources else ''
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><meta name="description" content="A Research Scout evidence report with source links, publication dates, and explicit limitations.">
<title>Research Scout — {e(r['question'])}</title><link rel="stylesheet" href="report.css"><script src="report.js" defer></script></head>
<body><a class="skip" href="#main">Skip to evidence report</a><header class="masthead"><a class="brand" href="https://dheerajanumala.com/research-scout">Research Scout<span>.</span></a><span class="edition">Field report / v0.1</span></header>
<main id="main"><section class="hero"><p class="eyebrow">{mode}</p><h1>{e(r['question'])}</h1><p class="intro">A brief you can inspect. Original sources, visible dates, and room for “not verified.”</p>
<div class="report-stats"><div><strong>{len(sources)}</strong><span>sources retained</span></div><div><strong>{r['plan']['days']} days</strong><span>requested window</span></div><div><strong>{e(r['as_of'][:10])}</strong><span>as-of date (UTC)</span></div></div>
<div class="actions"><a href="report.md" download>Download Markdown</a><a href="report.json" download>Download evidence JSON</a><a href="#coverage">Review coverage</a></div></section>
<aside class="scope"><strong>What this report covers</strong><p>{e(r['plan']['method'])} {e(', '.join(r['plan']['channels']) or 'User-provided URLs only')}.</p><p>Collected {e(r['generated_at'][:19].replace('T', ' '))} UTC. This is a saved report, not a live feed.</p></aside>
{findings}<section aria-labelledby="evidence-heading"><div class="section-top"><div><p class="eyebrow">Follow the evidence</p><h2 id="evidence-heading">At the source.</h2></div><label class="filter" hidden>Show<select id="source-filter"><option value="all">All evidence</option><option value="in window">Within window</option><option value="catch-up">Catch-up</option><option value="undated">Date unknown</option></select></label></div>
<p>These are short excerpts from publisher text. A successful text match is not independent fact-checking.</p><p id="filter-count" role="status" aria-live="polite"></p><div class="evidence-grid">{''.join(sources)}</div>{empty}</section>
<section class="limits"><div><p class="eyebrow">Keep the uncertainty</p><h2>Not verified.</h2><ul>{unknowns}</ul></div><div><h3>Conflicting accounts</h3>{conflict_html}</div></section>
<section id="coverage"><p class="eyebrow">Leave a trail</p><h2>Coverage & exclusions.</h2><p>{sum(r['exclusions'].values())} candidates excluded. {len(r['errors'])} source or model errors recorded.</p><details><summary>Open the run log</summary><pre>{log}</pre></details></section>
</main><footer><p>Built with Research Scout. Evidence first; conclusions open to inspection.</p><a href="https://github.com/nagasatyadheerajanumala/research-scout">Source & setup</a></footer></body></html>'''


def write_report(r, destination):
    dest = Path(destination)
    if dest.exists() and any(dest.iterdir()):
        raise ValueError("Output directory is not empty; choose a new directory to preserve existing reports")
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "report.json").write_text(json.dumps(r, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (dest / "report.md").write_text(render_markdown(r), encoding="utf-8")
    (dest / "index.html").write_text(render_html(r), encoding="utf-8")
    for name in ("report.css", "report.js"):
        (dest / name).write_text((Path(__file__).parent / "assets" / name).read_text(encoding="utf-8"), encoding="utf-8")
    return dest
