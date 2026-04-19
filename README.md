# as-meta-http

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)

A Python app that fetches a URL and returns the top most interesting metadata.

It supports:
- **CLI mode** (terminal output)
- **Web GUI mode** (open in macOS browser) while still running in a **Podman container**

## Open source licensing

This project is open source under the **GNU General Public License v3.0 (GPL-3.0)**.
See [LICENSE](LICENSE).

## Reproducing this project with AI

- Prompt/workflow documentation: [AI_REPRODUCIBILITY.md](AI_REPRODUCIBILITY.md)
- Full stack inventory (including AI tooling): [TECHNOLOGY_STACK.md](TECHNOLOGY_STACK.md)

## Features

- Takes a URL input (with or without `http://` / `https://`)
- Queries the URL over HTTP(S)
- Extracts metadata from HTML (`title`, description, Open Graph, Twitter, author, canonical, language)
- Includes HTTP metadata (status code, content type, server, last-modified when available)
- Ranks metadata by usefulness
- Shows top 5 by default
- Containerized with Podman
- OWASP-focused hardening (SSRF protections, input validation, response-size limits, secure headers, non-root container user)

## Local usage

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### CLI mode

```bash
python app.py cli https://example.com
python app.py cli https://example.com --top 7
```

### Web GUI mode

```bash
python app.py web --host 127.0.0.1 --port 8080
```

Then open:

```text
http://127.0.0.1:8080
```

## Podman usage

Build image:

```bash
podman build -t as-meta-http:latest -f Containerfile .
```

### Run GUI in container (macOS-friendly)

```bash
podman run --rm -p 8080:8080 as-meta-http:latest
```

Then open in your macOS browser:

```text
http://localhost:8080
```

### Run CLI in container

```bash
podman run --rm as-meta-http:latest cli https://example.com
podman run --rm as-meta-http:latest cli https://example.com --top 7
```

## Security notes (OWASP-oriented)

- Only `http://` and `https://` URLs are accepted
- Blocks local/private/link-local/reserved targets to reduce SSRF risk
- Redirects are validated hop-by-hop and capped (`MAX_REDIRECTS=5`)
- HTML response size is capped (`MAX_CONTENT_BYTES=2MB`)
- Rejects non-HTML responses
- Web responses include baseline security headers (CSP, X-Frame-Options, nosniff, Referrer-Policy, Permissions-Policy)
- Container runs as a non-root user
