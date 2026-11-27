"""Deterministic source selection and evidence preparation; no generated facts."""

from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .net import FetchError
from .sources import CHANNELS, discover, parse_date, read_article

STOP = set("a an the of in on to for with and or is are was were be been do does did what which how can should would could i we you my our it its this that these those about from by have has latest recent new changed changes release releases notes news sdk engineering".split())


def tokens(text):
    words = set(re.findall(r"[a-z0-9]+", text.lower())) - STOP
    return {w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w for w in words}


def canonical(url):
    p = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
             if not k.lower().startswith("utm_") and k.lower() not in {"gclid", "fbclid"}]
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), p.path.rstrip("/") or "/", urlencode(sorted(query)), ""))


def normalized(text):
    return re.sub(r"\s+", " ", text).strip()


def relevance(question, text):
    return len(tokens(question) & tokens(text))


def excerpt(text, question, max_words=25):
    lines = [normalized(line).lstrip("* -") for line in text.splitlines() if len(normalized(line)) > 30]
    useful = [line for line in lines if not re.match(r"(?i)^(?:`?(?:pip|npm|uv) (?:install|add)|docs:|\*?full changelog)", line)]
    if useful:
        lines = useful
    if not lines:
        lines = [normalized(text)]
    # Names inside code and URLs can swamp explanatory sentences. Rank the prose.
    def prose_score(line):
        prose = re.sub(r"`[^`]*`|https?://\S+", " ", line)
        return relevance(question, prose), min(len(prose), 240)
    line = max(lines, key=prose_score)
    words = line.split()
    # Select a bounded window with the greatest query overlap, preserving source order.
    windows = [" ".join(words[i:i + max_words]) for i in range(max(1, len(words) - max_words + 1))]
    return max(windows, key=lambda x: relevance(question, x))


def choose_channels(question):
    matches = [k for k, c in CHANNELS.items() if relevance(question, c.tags)]
    return matches or list(CHANNELS)


def age_status(doc, as_of, days, catch_up=False, include_undated=False):
    date = parse_date(doc.get("published"))
    if date is None:
        return "undated" if include_undated else "exclude: undated"
    if date > as_of:
        return "exclude: future dated"
    if date < as_of - timedelta(days=days):
        return "catch-up" if catch_up else "exclude: outside time window"
    return "in window"


def collect(question, *, channels=None, urls=(), days=14, limit=6, as_of=None,
            catch_up=False, include_undated=False, discover_fn=discover, read_fn=read_article):
    as_of = as_of or datetime.now(timezone.utc)
    selected_channels = choose_channels(question) if channels is None and not urls else (channels or [])
    report = {
        "schema_version": 1, "agent_version": "0.1.0", "question": question,
        "generated_at": datetime.now(timezone.utc).isoformat(), "as_of": as_of.isoformat(),
        "mode": "evidence", "plan": {"channels": selected_channels, "provided_urls": list(urls),
        "days": days, "max_sources": limit, "include_undated": include_undated, "catch_up": catch_up,
        "max_feed_article_reads": 12,
        "method": "Keyword matching across selected public release feeds and supplied URLs; not a search of the whole web."},
        "sources": [], "findings": [], "conflicts": [], "not_verified": [],
        "exclusions": {}, "errors": [], "usage": None,
    }
    candidates, counts = [], Counter()
    for key in selected_channels:
        try:
            candidates.extend(discover_fn(CHANNELS[key]))
        except (FetchError, ValueError, KeyError, TypeError) as exc:
            report["errors"].append({"source": key, "reason": str(exc)[:200]})
    for url in urls:
        try:
            candidates.append(read_fn(url))
        except (FetchError, ValueError, KeyError, TypeError) as exc:
            report["errors"].append({"source": url, "reason": str(exc)[:200]})
    ranked = []
    for doc in candidates:
        status = age_status(doc, as_of, days, catch_up, include_undated)
        if status.startswith("exclude:"):
            counts[status.removeprefix("exclude: ")] += 1
            continue
        score = relevance(question, doc["title"] + " " + doc["text"])
        if tokens(question) and score == 0:
            counts["no keyword overlap"] += 1
            continue
        ranked.append({**doc, "freshness": status, "score": score})
    ranked.sort(key=lambda d: (d["freshness"] == "in window", d["score"], d.get("published") or ""), reverse=True)
    seen_urls, seen_content = set(), set()
    origin_counts = Counter()
    article_reads = 0
    for doc in ranked:
        urlkey = canonical(doc["url"])
        if urlkey in seen_urls:
            counts["duplicate URL"] += 1
            continue
        if len(report["sources"]) >= limit:
            counts["source budget"] += 1
            continue
        if origin_counts[doc["origin"]] >= 2 and len(selected_channels) > 1:
            counts["per-channel diversity limit"] += 1
            continue
        if doc.get("needs_fetch"):
            if article_reads >= 12:
                counts["article read budget"] += 1
                continue
            article_reads += 1
            try:
                article = read_fn(doc["url"])
                # The article's own publication metadata takes precedence, when present.
                if not article.get("published") and article.get("date_basis") != "conflicting publication metadata":
                    article["published"], article["date_basis"] = doc.get("published"), doc["date_basis"]
                doc = {**doc, **article, "origin": doc["origin"], "title": article["title"] or doc["title"]}
                doc["freshness"] = age_status(doc, as_of, days, catch_up, include_undated)
                if doc["freshness"].startswith("exclude:"):
                    counts[doc["freshness"].removeprefix("exclude: ")] += 1
                    continue
            except (FetchError, ValueError, KeyError, TypeError) as exc:
                report["errors"].append({"source": doc["url"], "reason": str(exc)[:200]})
                continue  # Never represent a feed snippet as a successfully read article.
        text = normalized(doc["text"])
        if tokens(question) and not relevance(question, doc["title"] + " " + text):
            counts["no keyword overlap after reading"] += 1
            continue
        if len(text) < 40:
            counts["insufficient source text"] += 1
            continue
        digest = sha256(text.encode()).hexdigest()
        urlkey = canonical(doc["url"])
        if digest in seen_content or urlkey in seen_urls:
            counts["duplicate content or final URL"] += 1
            continue
        quote = excerpt(doc["text"], question)
        if not quote or quote not in text:
            counts["excerpt failed match"] += 1
            continue
        sid = f"S{len(report['sources']) + 1}"
        report["sources"].append({"id": sid, "title": doc["title"], "url": doc["url"],
            "origin": doc["origin"], "published": doc.get("published"), "date_basis": doc["date_basis"],
            "freshness": doc["freshness"], "prerelease": doc["prerelease"], "excerpt": quote,
            "excerpt_match": True, "text_sha256": digest, "retrieved_at": report["generated_at"]})
        seen_urls.add(urlkey)
        seen_content.add(digest)
        origin_counts[doc["origin"]] += 1
    report["exclusions"] = dict(counts)
    report["not_verified"].extend([
        "Source excerpts are publisher statements, not independent verification of their claims.",
        "The scan is limited to the selected channels (up to 30 releases or 60 feed entries each) and supplied URLs. Missing coverage is not evidence that nothing changed.",
        "Semantic duplicates, unannounced changes, compatibility, and performance have not been tested.",
    ])
    if not report["sources"]:
        report["not_verified"].insert(0, "No matching readable sources met this scope. The requested question remains unanswered.")
    if any(not s["published"] for s in report["sources"]):
        report["not_verified"].append("Some source publication dates could not be established; retrieval dates do not prove freshness.")
    if report["errors"]:
        report["not_verified"].append("Some sources could not be read. Review the coverage log before drawing conclusions.")
    return report
