"""Small, bounded HTTPS client. No credentials or cookies go to research sources."""

import http.client
import ipaddress
import json
import socket
import ssl
import time
from urllib.parse import urljoin, urlsplit, urlunsplit

MAX_BYTES = 2_000_000


class FetchError(Exception):
    pass


def public_addresses(url):
    try:
        parts = urlsplit(url)
        if (parts.scheme != "https" or not parts.hostname or parts.username
                or parts.password or parts.port not in (None, 443)
                or any(ord(c) < 33 for c in url)):
            raise ValueError()
        addresses = sorted({item[4][0] for item in socket.getaddrinfo(
            parts.hostname, 443, type=socket.SOCK_STREAM)})
        if not addresses or any(not ipaddress.ip_address(ip).is_global for ip in addresses):
            raise ValueError()
        return parts, addresses
    except (ValueError, OSError) as exc:
        raise FetchError("URL must resolve only to public HTTPS addresses on port 443") from exc


class PinnedHTTPS(http.client.HTTPSConnection):
    """Connect to a checked IP, while preserving hostname TLS verification."""

    def __init__(self, host, address, timeout):
        super().__init__(host, timeout=timeout, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        raw = socket.create_connection((self.address, 443), self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except Exception:
            raw.close()
            raise


def fetch(url, *, timeout=15, max_bytes=MAX_BYTES, payload=None, api_key=None, accept=None):
    """GET public data, or POST only to the fixed OpenAI endpoint. Never retry POSTs."""
    if payload is not None and (url != "https://api.openai.com/v1/responses" or not api_key):
        raise FetchError("Model requests require the fixed OpenAI endpoint and an API key")
    deadline = time.monotonic() + timeout
    for redirect in range(4):
        parts, addresses = public_addresses(url)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise FetchError("Request time budget exceeded")
        conn = PinnedHTTPS(parts.hostname, addresses[0], remaining)
        headers = {"User-Agent": "ResearchScout/0.2 (read-only research)",
                   "Accept": accept or "application/json, application/atom+xml, application/rss+xml, text/html, text/plain",
                   "Accept-Encoding": "identity"}
        body = None
        if payload is not None:
            body = json.dumps(payload).encode()
            headers.update({"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"})
        try:
            path = urlunsplit(("", "", parts.path or "/", parts.query, ""))
            conn.request("POST" if body else "GET", path, body=body, headers=headers)
            response = conn.getresponse()
            if response.status in (301, 302, 303, 307, 308):
                if payload is not None:
                    raise FetchError("Refusing redirect on authenticated model request")
                location = response.getheader("Location")
                if not location:
                    raise FetchError("Redirect has no Location")
                url = urljoin(url, location)
                continue
            if response.status != 200:
                raise FetchError(f"HTTP {response.status}")
            if response.getheader("Content-Encoding", "identity") != "identity":
                raise FetchError("Unexpected compressed response")
            chunks, size = [], 0
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise FetchError("Request time budget exceeded")
                if conn.sock:
                    conn.sock.settimeout(remaining)
                chunk = response.read1(min(65536, max_bytes + 1 - size))
                if not chunk:
                    break
                chunks.append(chunk)
                size += len(chunk)
                if size > max_bytes:
                    raise FetchError("Response exceeds size limit")
            return b"".join(chunks).decode("utf-8", errors="replace"), url, response.getheader("Content-Type", "")
        except (OSError, http.client.HTTPException) as exc:
            raise FetchError(f"Network failure: {type(exc).__name__}") from exc
        finally:
            conn.close()
    raise FetchError("Too many redirects")
