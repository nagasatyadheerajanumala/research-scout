"""Curated discovery, article extraction, and explicit date provenance."""

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import json
import re
import xml.etree.ElementTree as ET

from .net import FetchError, fetch


@dataclass(frozen=True)
class Channel:
    name: str
    url: str
    kind: str
    tags: str


CHANNELS = {
    "openai-python": Channel("OpenAI Python SDK", "https://api.github.com/repos/openai/openai-python/releases?per_page=30", "github", "openai responses python sdk tool structured"),
    "anthropic-python": Channel("Anthropic Python SDK", "https://api.github.com/repos/anthropics/anthropic-sdk-python/releases?per_page=30", "github", "anthropic claude python sdk tool"),
    "langgraph": Channel("LangGraph", "https://api.github.com/repos/langchain-ai/langgraph/releases?per_page=30", "github", "langgraph langchain agent agents workflow checkpoint"),
    "mcp-python": Channel("MCP Python SDK", "https://api.github.com/repos/modelcontextprotocol/python-sdk/releases?per_page=30", "github", "mcp model context protocol tool python sdk"),
    "vllm": Channel("vLLM", "https://api.github.com/repos/vllm-project/vllm/releases?per_page=30", "github", "vllm inference latency serving gpu cache performance"),
    "huggingface": Channel("Hugging Face blog", "https://huggingface.co/blog/feed.xml", "feed", "hugging face open weights model models training multimodal research"),
}


def parse_date(value):
    if not value or not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        try:
            dt = parsedate_to_datetime(value)
        except (ValueError, TypeError, OverflowError):
            return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


class ArticleParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text, self.title, self.dates = [], [], []
        self.hidden, self.in_title = [], False
        self.jsonld, self.in_jsonld = [], False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script" and a.get("type") == "application/ld+json":
            self.in_jsonld = True
        if tag in {"script", "style", "nav", "footer", "header", "noscript", "svg"}:
            self.hidden.append(tag)
        if tag == "title":
            self.in_title = True
        if tag == "meta" and (a.get("property", "").lower() == "article:published_time"
                              or a.get("itemprop") == "datePublished"):
            self.dates.append((a.get("content", ""), "page publication metadata"))
        if tag in {"p", "div", "li", "section", "br", "h1", "h2", "h3", "tr"}:
            self.text.append("\n")

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_jsonld = False
        if self.hidden and tag == self.hidden[-1]:
            self.hidden.pop()
        if tag == "title":
            self.in_title = False
        if tag in {"p", "div", "li", "section", "h1", "h2", "h3", "tr"}:
            self.text.append("\n")

    def handle_data(self, data):
        if self.in_jsonld:
            self.jsonld.append(data)
        if self.in_title:
            self.title.append(data)
        if not self.hidden and not self.in_title:
            self.text.append(data)


def html_article(raw):
    p = ArticleParser()
    p.feed(raw)

    def dates(obj):
        if isinstance(obj, dict):
            # Ignore dateModified: retrieval and modification are not publication.
            if isinstance(obj.get("datePublished"), str):
                p.dates.append((obj["datePublished"], "JSON-LD datePublished"))
            for v in obj.values():
                dates(v)
        elif isinstance(obj, list):
            for v in obj:
                dates(v)

    for blob in p.jsonld:
        try:
            dates(json.loads(blob))
        except (ValueError, RecursionError):
            pass
    valid = [(parse_date(d), origin) for d, origin in p.dates if parse_date(d)]
    distinct = {d.isoformat() for d, _ in valid}
    date, origin = valid[0] if len(distinct) == 1 else (None, "conflicting publication metadata" if distinct else "publication date unavailable")
    text = "\n".join(re.sub(r"\s+", " ", line).strip() for line in "".join(p.text).splitlines() if line.strip())
    return {"title": "".join(p.title).strip(), "text": text,
            "published": date.isoformat() if date else None, "date_basis": origin}


def parse_github(raw, channel):
    rows = json.loads(raw)
    if not isinstance(rows, list):
        raise FetchError("Unexpected GitHub releases payload")
    result = []
    for row in rows[:30]:
        if row.get("draft") or not row.get("html_url"):
            continue
        date = parse_date(row.get("published_at"))
        text = row.get("body") or ""
        # Keep link labels, not long commit URLs, in the searchable extracted text.
        text = re.sub(r"\[([^\]]+)\]\(https?://[^)]+\)", r"\1", text)
        text = re.sub(r"(?m)^#{1,6}\s*", "", text)
        result.append({"url": row["html_url"], "title": channel.name + " · " + str(row.get("name") or row.get("tag_name")),
                       "text": text, "published": date.isoformat() if date else None,
                       "date_basis": "GitHub release published_at", "origin": channel.name,
                       "prerelease": bool(row.get("prerelease")), "needs_fetch": False})
    return result


def parse_feed(raw, channel):
    if "<!DOCTYPE" in raw.upper() or "<!ENTITY" in raw.upper():
        raise FetchError("DTD/entity declarations are not accepted in feeds")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError("Malformed XML feed") from exc
    result = []
    for row in root.iter():
        if row.tag.split("}")[-1] not in {"item", "entry"}:
            continue
        fields, url = {}, None
        for child in row:
            name = child.tag.split("}")[-1]
            fields[name] = "".join(child.itertext()).strip()
            if name == "link" and child.get("rel", "alternate") == "alternate":
                url = child.get("href") or child.text
        if not url:
            continue
        # Atom 'updated' is deliberately not used as original publication time.
        value = fields.get("published") or fields.get("pubDate")
        date = parse_date(value)
        result.append({"url": url.strip(), "title": fields.get("title", url),
                       "text": html_article(fields.get("description") or fields.get("summary") or "")["text"],
                       "published": date.isoformat() if date else None,
                       "date_basis": "feed publication field" if date else "publication date unavailable",
                       "origin": channel.name, "prerelease": False, "needs_fetch": True})
    return result[:60]


def discover(channel, get=fetch):
    raw, _, _ = get(channel.url)
    return parse_github(raw, channel) if channel.kind == "github" else parse_feed(raw, channel)


def fetch_article(url):
    # GitHub serves application state JSON if JSON is preferred in Accept.
    # Request the readable document representation, while feeds retain their own Accept.
    return fetch(url, accept="text/html, text/plain;q=0.9")


def read_article(url, get=fetch_article):
    raw, final_url, mime = get(url)
    if "html" in mime:
        doc = html_article(raw)
    elif mime.startswith("text/plain"):
        doc = {"title": final_url, "text": raw, "published": None, "date_basis": "publication date unavailable"}
    else:
        raise FetchError("Only HTML or plain-text articles are supported")
    if len(doc["text"].strip()) < 60:
        raise FetchError("No usable article text; page may need JavaScript or sign-in")
    return {**doc, "url": final_url, "origin": "user-provided URL", "prerelease": False, "needs_fetch": False}
