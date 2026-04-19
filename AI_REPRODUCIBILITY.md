# AI Reproducibility Guide

This document captures the prompts, workflow, and acceptance checks used to recreate **as-meta-http** with an AI coding agent.

## Goal

Build a Python project that:
- Accepts a URL
- Fetches that URL
- Extracts and ranks interesting metadata
- Outputs top results in terminal (CLI)
- Also provides a macOS-friendly browser GUI while still running in a Podman container
- Includes OWASP-oriented security hardening

## Recommended AI workflow

Use an agent with file-system + terminal tools and this sequence:

1. **Scaffold project**
   - Create repository folder
   - Add `app.py`, `requirements.txt`, `Containerfile`, `README.md`
2. **Implement core CLI logic**
   - URL input
   - HTTP fetch
   - HTML metadata extraction
   - Ranking and top-N output
3. **Containerize**
   - Python base image
   - Install dependencies
   - Run app in CLI/web mode
4. **Add web GUI**
   - Form input for URL and top-N
   - Render metadata table
5. **Improve UX**
   - Normalize URLs missing scheme (`example.com` -> `https://example.com`)
   - Add explanation/relevance per metadata row
6. **Security hardening (OWASP-oriented)**
   - SSRF protections
   - Input validation
   - Redirect validation + limits
   - Response size limits
   - Security headers
   - Non-root container user
7. **Verify**
   - Build and run with Podman
   - Test GUI and CLI
   - Confirm security controls
8. **Open source release**
   - Add GPL license
   - Publish technology + reproducibility docs

---

## Prompt pack (copy/paste)

### Prompt 1 — Initial project

```text
Create a new repository called as-meta-http. Build a simple Python app that takes a URL as input, queries it, and outputs the top 5 most interesting metadata in the terminal.
The app must run in a Podman container.
```

### Prompt 2 — Add GUI while containerized

```text
Add a GUI that works on macOS, but still runs as a container on Podman.
```

### Prompt 3 — URL normalization fix

```text
When entering URL in the web app, this error occurs: Invalid URL with no scheme.
Please accept inputs like www.example.com and normalize to https:// automatically.
```

### Prompt 4 — Per-result explanations

```text
Always include an explanation of metadata relevance for each returned item, even if more than 5 results are chosen.
```

### Prompt 5 — Remove redundancy

```text
Remove any redundant generic metadata legend if each result row already has Explanation / Relevance.
```

### Prompt 6 — OWASP-oriented review

```text
Act as a security analyst and harden this project against OWASP Top 10 risks relevant to this app.
Implement concrete fixes and verify them.
```

### Prompt 7 — Open-source licensing + documentation

```text
Make this project open source under GPL. Document all relevant prompts to recreate the same outcomes using AI.
Also list all technologies used, including the AI part.
```

---

## Acceptance criteria checklist

Use these checks to confirm recreation matches expected behavior:

- [ ] `podman build -t as-meta-http:latest -f Containerfile .` succeeds
- [ ] GUI runs: `podman run --rm -p 8080:8080 as-meta-http:latest`
- [ ] `http://localhost:8080` loads
- [ ] Scheme-less URL works (e.g., `example.com`)
- [ ] Web table includes `Explanation / Relevance` column
- [ ] CLI works:
  - `podman run --rm as-meta-http:latest cli https://example.com --top 7`
- [ ] CLI includes explanation for each returned metadata item
- [ ] SSRF blocked for localhost/private targets
- [ ] Security headers present on web responses
- [ ] Container runs as non-root

---

## Reproducibility notes

- AI outputs can vary by model/provider and temperature.
- To improve consistency:
  - Keep prompts explicit and sequential.
  - Validate each step with terminal checks.
  - Pin Python dependency versions.
  - Capture all edits in version control.
