# Technology Stack

This file documents all technologies required to build/run **as-meta-http**, including AI-assisted development components.

## Application stack

- **Language:** Python 3.12
- **Web framework:** Flask 3.0.3
- **HTTP client:** requests 2.32.3
- **HTML parsing:** beautifulsoup4 4.12.3 (BeautifulSoup)
- **Runtime modes:**
  - CLI mode (`python app.py cli ...`)
  - Web mode (`python app.py web ...`)

## Container/runtime stack

- **Container engine:** Podman
- **Image base:** `python:3.12-slim`
- **Container config:** `Containerfile`
- **Port mapping:** host `8080` -> container `8080`
- **Hardening:** non-root container user (`appuser`)

## Security controls implemented

- URL normalization and validation
- Scheme restrictions (`http`, `https` only)
- SSRF protections (block localhost/private/link-local/reserved ranges)
- Redirect cap and redirect target validation
- Response type restriction (`text/html`)
- Response size cap
- Web security headers (CSP, X-Frame-Options, nosniff, Referrer-Policy, Permissions-Policy)
- Error handling + logging hygiene

## AI-assisted development stack

- **AI agent:** Goose (general-purpose coding agent)
- **Interaction mode:** conversational prompts + tool-driven code edits
- **AI-enabled capabilities used:**
  - file creation/editing
  - shell execution
  - repository scaffolding
  - iterative refactoring
  - security hardening guidance
  - documentation generation

## Developer tooling used

- Shell (`bash`/`zsh`) commands
- Git repository initialization/status
- `sed`, `grep`, `curl`, `lsof`
- File-tree inspection tools

## Documentation artifacts

- `README.md` — usage and security notes
- `AI_REPRODUCIBILITY.md` — prompt/workflow for recreation
- `TECHNOLOGY_STACK.md` — this stack inventory
- `LICENSE` — GNU GPL v3
