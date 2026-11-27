"""Fetch source documents and retain passages for semantic verification."""

from dataclasses import dataclass, asdict
from hashlib import sha256
import re
from urllib.parse import urlsplit

from .evidence import normalized, relevance
from .sources import read_article


@dataclass
class Document:
    id: str
    url: str
    retrieved_url: str
    title: str
    published: str | None
    date_basis: str
    text_sha256: str
    passages: list
    text: str

    def packet(self):
        return {"id": self.id, "url": self.url, "title": self.title, "published": self.published,
                "date_basis": self.date_basis, "passages": self.passages}


def chunk_text(text, size=1200, overlap=180):
    text = normalized(text)
    chunks, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            boundary = text.rfind(" ", start + size // 2, end)
            if boundary > start:
                end = boundary
        chunks.append({"start": start, "end": end, "text": text[start:end]})
        if end == len(text):
            break
        next_start = text.find(" ", max(start + 1, end - overlap))
        start = next_start + 1 if next_start >= 0 else end
    return chunks


def fetch_document(result, sid, question, read=read_article):
    url = result["url"]
    p = urlsplit(url)
    read_url = url
    # Search provenance is kept on the original blob URL; raw content avoids GitHub UI chrome.
    segments = p.path.strip("/").split("/")
    if p.hostname == "github.com" and len(segments) >= 5 and segments[2] == "blob":
        read_url = "https://raw.githubusercontent.com/" + "/".join(segments[:2] + segments[3:])
    article = read(read_url)
    text = normalized(article["text"])
    if len(text) > 500_000:
        raise ValueError("Document exceeds the 500,000-character analysis limit")
    chunks = chunk_text(text)
    ranked = sorted(enumerate(chunks), key=lambda pair: relevance(question, pair[1]["text"]), reverse=True)[:6]
    selected = [{"id": f"{sid}:P{index+1}", **chunk} for index, chunk in sorted(ranked)]
    return Document(sid, url, article["url"], result.get("title") or article["title"],
                    article.get("published"), article.get("date_basis", "publication date unavailable"),
                    sha256(text.encode()).hexdigest(), selected, text)


def passage_index(documents):
    return {p["id"]: {**p, "source_id": d.id, "source_url": d.url} for d in documents for p in d.passages}

