#!/usr/bin/env python3
"""as-meta-http: CLI + web GUI to fetch URL metadata and show top interesting fields."""

from __future__ import annotations

import argparse
import html
import ipaddress
import logging
import re
import socket
import sys
from typing import Dict, List, Tuple
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from flask import Flask, request


HEADERS = {
    "User-Agent": "as-meta-http/1.0 (+https://example.local)",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

MAX_CONTENT_BYTES = 2_000_000  # 2 MB safety cap for fetched pages
MAX_REDIRECTS = 5

logger = logging.getLogger("as-meta-http")


def normalize_space(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def is_forbidden_ip(ip_str: str) -> bool:
    ip_obj = ipaddress.ip_address(ip_str)
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def host_is_forbidden(hostname: str) -> bool:
    host = hostname.strip().lower().rstrip(".")
    if not host:
        return True

    # Block direct local hostnames.
    if host in {"localhost", "localhost.localdomain"}:
        return True

    # If host is a literal IP, validate directly.
    try:
        return is_forbidden_ip(host)
    except ValueError:
        pass

    # Resolve DNS and block private/local address targets (SSRF mitigation).
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return True

    for info in infos:
        addr = info[4][0]
        try:
            if is_forbidden_ip(addr):
                return True
        except ValueError:
            continue

    return False


def validate_outbound_url(url: str) -> str:
    parsed = urlparse(url)

    if parsed.scheme not in {"http", "https"}:
        raise ValueError("Only http:// and https:// URLs are allowed")

    if parsed.username or parsed.password:
        raise ValueError("Credentials in URL are not allowed")

    if not parsed.hostname:
        raise ValueError("URL must include a hostname")

    if host_is_forbidden(parsed.hostname):
        raise ValueError("Target host is not allowed")

    return url


def normalize_url(url: str) -> str:
    raw = url.strip()
    if not raw:
        raise ValueError("URL is empty")

    if len(raw) > 2048:
        raise ValueError("URL is too long")

    parsed = urlparse(raw)
    if not parsed.scheme:
        raw = f"https://{raw}"
        parsed = urlparse(raw)

    if not parsed.netloc:
        raise ValueError(f"Invalid URL: {url}")

    # Normalize to include explicit path for consistency.
    if not parsed.path:
        raw = raw + "/"

    return validate_outbound_url(raw)


def fetch_response(url: str, timeout: int = 15) -> requests.Response:
    current_url = normalize_url(url)

    with requests.Session() as session:
        for _ in range(MAX_REDIRECTS + 1):
            response = session.get(
                current_url,
                headers=HEADERS,
                timeout=timeout,
                allow_redirects=False,
                stream=True,
            )

            if 300 <= response.status_code < 400:
                location = response.headers.get("Location")
                if not location:
                    response.raise_for_status()
                next_url = urljoin(current_url, location)
                current_url = validate_outbound_url(next_url)
                response.close()
                continue

            response.raise_for_status()

            content_type = (response.headers.get("Content-Type") or "").lower()
            if "text/html" not in content_type:
                response.close()
                raise ValueError("Only text/html responses are supported")

            content_len_hdr = response.headers.get("Content-Length")
            if content_len_hdr:
                try:
                    content_len = int(content_len_hdr)
                except ValueError:
                    response.close()
                    raise ValueError("Invalid Content-Length header")

                if content_len > MAX_CONTENT_BYTES:
                    response.close()
                    raise ValueError("Response too large")

            body = response.raw.read(MAX_CONTENT_BYTES + 1, decode_content=True)
            if len(body) > MAX_CONTENT_BYTES:
                response.close()
                raise ValueError("Response too large")

            response._content = body
            response.encoding = response.encoding or "utf-8"
            response.close()
            return response

    raise ValueError("Too many redirects")


def extract_metadata(response: requests.Response, url: str) -> Dict[str, str]:
    html_text = response.text
    soup = BeautifulSoup(html_text, "html.parser")
    metadata: Dict[str, str] = {}

    # HTTP-level metadata
    metadata["status_code"] = str(response.status_code)
    if response.headers.get("Content-Type"):
        metadata["content_type"] = response.headers["Content-Type"]
    if response.headers.get("Server"):
        metadata["server"] = response.headers["Server"]
    if response.headers.get("Last-Modified"):
        metadata["last_modified"] = response.headers["Last-Modified"]

    # Basic title
    if soup.title and soup.title.string:
        metadata["title"] = normalize_space(soup.title.string)

    # Description
    description = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
    if description and description.get("content"):
        metadata["description"] = normalize_space(description["content"])

    # Open Graph / Twitter / canonical / author
    interesting_meta_queries = [
        ("og:title", "meta", {"property": "og:title"}),
        ("og:description", "meta", {"property": "og:description"}),
        ("og:site_name", "meta", {"property": "og:site_name"}),
        ("twitter:title", "meta", {"name": "twitter:title"}),
        ("twitter:description", "meta", {"name": "twitter:description"}),
        ("author", "meta", {"name": re.compile("^author$", re.I)}),
        ("canonical", "link", {"rel": "canonical"}),
    ]

    for key, tag, attrs in interesting_meta_queries:
        el = soup.find(tag, attrs=attrs)
        if not el:
            continue
        val = el.get("content") if tag == "meta" else el.get("href")
        if val:
            metadata[key] = normalize_space(val)

    if soup.html and soup.html.get("lang"):
        metadata["language"] = normalize_space(soup.html.get("lang"))

    # Always include source URL for context
    metadata["url"] = url

    return metadata


def score_item(key: str, value: str) -> int:
    score = 0

    priority = {
        "og:title": 100,
        "title": 95,
        "og:description": 90,
        "description": 85,
        "twitter:title": 80,
        "twitter:description": 75,
        "og:site_name": 70,
        "author": 60,
        "canonical": 58,
        "language": 55,
        "content_type": 50,
        "status_code": 45,
        "server": 35,
        "last_modified": 30,
        "url": 10,
    }

    score += priority.get(key, 20)

    length = len(value)
    if 20 <= length <= 180:
        score += 10
    elif length > 180:
        score += 3

    lowered = value.lower()
    if "untitled" in lowered or lowered in {"n/a", "none", "null", ""}:
        score -= 30

    return score


def top_n_metadata(metadata: Dict[str, str], n: int = 5) -> List[Tuple[str, str]]:
    ranked = sorted(metadata.items(), key=lambda kv: score_item(kv[0], kv[1]), reverse=True)
    return ranked[:n]


def explain_metadata_key(key: str) -> str:
    if key.startswith("og:"):
        return "Open Graph field for social previews (e.g., Facebook/LinkedIn); improves how shared links appear."
    if key.startswith("twitter:"):
        return "Twitter/X card field controlling title/description preview when links are posted."
    if key == "canonical":
        return "Preferred URL for SEO; helps search engines avoid duplicate-content confusion."
    if key == "description":
        return "Page summary often used by search engines/snippets; useful for relevance."
    if key == "title":
        return "Primary page title; key signal for page topic and user-facing headline."
    if key == "author":
        return "Indicates content author/owner; useful for attribution and trust context."
    if key == "language":
        return "Declared page language; useful for localization and audience targeting."
    if key == "content_type":
        return "HTTP content type returned by server; confirms format (e.g., text/html)."
    if key == "status_code":
        return "HTTP response status; indicates success/failure of the request."
    if key == "server":
        return "Server software identifier from HTTP headers; useful for infrastructure diagnostics."
    if key == "last_modified":
        return "Server-reported last update time; helps judge content freshness."
    if key == "url":
        return "Final normalized source URL that was analyzed."
    return "Metadata field extracted from page or HTTP response; can help with discovery, sharing, and diagnostics."


def fetch_top_metadata(url: str, n: int = 5) -> List[Tuple[str, str]]:
    normalized_url = normalize_url(url)
    response = fetch_response(normalized_url)
    metadata = extract_metadata(response, normalized_url)
    return top_n_metadata(metadata, n=max(1, n))


def parse_args(argv: List[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Fetch URL metadata via CLI or run web GUI."
    )
    subparsers = parser.add_subparsers(dest="mode", required=True)

    cli_parser = subparsers.add_parser("cli", help="Run CLI metadata fetch")
    cli_parser.add_argument("url", help="URL to query")
    cli_parser.add_argument("-n", "--top", type=int, default=5, help="Number of items to show (default: 5)")

    web_parser = subparsers.add_parser("web", help="Run web GUI server")
    web_parser.add_argument("--host", default="0.0.0.0", help="Bind host (default: 0.0.0.0)")
    web_parser.add_argument("--port", type=int, default=8080, help="Bind port (default: 8080)")

    return parser.parse_args(argv)


def build_app() -> Flask:
    app = Flask(__name__)

    @app.after_request
    def set_security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'unsafe-inline'; img-src data:; form-action 'self'; base-uri 'none'"
        )
        return response

    @app.get("/")
    def index() -> str:
        url = request.args.get("url", "").strip()
        top_raw = request.args.get("top", "5").strip()

        try:
            top = max(1, int(top_raw))
        except ValueError:
            top = 5

        results: List[Tuple[str, str]] = []
        error = ""

        if url:
            try:
                results = fetch_top_metadata(url, n=top)
            except requests.exceptions.RequestException:
                logger.exception("Network error while fetching metadata")
                error = "Network error while fetching URL"
            except ValueError as exc:
                error = str(exc)
            except Exception:
                logger.exception("Unhandled error in web request")
                error = "Unexpected error while processing URL"

        rows = "".join(
            f"<tr><td>{i}</td><td><code>{html.escape(k)}</code></td><td>{html.escape(v)}</td><td>{html.escape(explain_metadata_key(k))}</td></tr>"
            for i, (k, v) in enumerate(results, start=1)
        )

        html_page = f"""
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>as-meta-http metadata GUI</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; margin: 2rem; }}
    h1 {{ margin-top: 0; }}
    form {{ display: flex; gap: 0.5rem; flex-wrap: wrap; margin-bottom: 1rem; }}
    input[type=text] {{ min-width: 420px; padding: 0.6rem; }}
    input[type=number] {{ width: 90px; padding: 0.6rem; }}
    button {{ padding: 0.6rem 1rem; cursor: pointer; }}
    table {{ border-collapse: collapse; width: 100%; max-width: 1100px; }}
    th, td {{ border: 1px solid #ddd; padding: 0.6rem; text-align: left; vertical-align: top; }}
    th {{ background: #f7f7f7; }}
    .error {{ color: #b00020; margin: 0.6rem 0 1rem; }}
    .muted {{ color: #666; }}
  </style>
</head>
<body>
  <h1>as-meta-http</h1>
  <p class="muted">Fetch a URL and display top metadata (containerized, macOS browser-friendly).</p>

  <form method="get" action="/">
    <input type="text" name="url" placeholder="https://example.com" value="{html.escape(url)}" required />
    <input type="number" name="top" min="1" max="20" value="{top}" />
    <button type="submit">Fetch metadata</button>
  </form>

  {f'<div class="error">{html.escape(error)}</div>' if error else ''}

  <table>
    <thead>
      <tr><th>#</th><th>Key</th><th>Value</th><th>Explanation / Relevance</th></tr>
    </thead>
    <tbody>
      {rows if rows else '<tr><td colspan="4" class="muted">No results yet. Enter a URL above.</td></tr>'}
    </tbody>
  </table>

</body>
</html>
"""
        return html_page

    return app


def run_cli(url: str, top: int) -> int:
    try:
        normalized = normalize_url(url)
        results = fetch_top_metadata(normalized, n=top)

        print(f"URL: {normalized}")
        print("Top metadata:")
        for idx, (k, v) in enumerate(results, start=1):
            explanation = explain_metadata_key(k)
            print(f"{idx}. {k}: {v}")
            print(f"   ↳ {explanation}")

        if not results:
            print("No metadata found.")

        return 0
    except requests.exceptions.RequestException:
        logger.exception("Network error in CLI")
        print("Network error while fetching URL", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception:
        logger.exception("Unhandled error in CLI")
        print("Unexpected error while processing URL", file=sys.stderr)
        return 1


def main(argv: List[str]) -> int:
    args = parse_args(argv)

    if args.mode == "cli":
        return run_cli(args.url, args.top)

    if args.mode == "web":
        app = build_app()
        app.run(host=args.host, port=args.port, debug=False)
        return 0

    print("Unknown mode", file=sys.stderr)
    return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    raise SystemExit(main(sys.argv[1:]))
