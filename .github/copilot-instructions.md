# Copilot instructions for this repository

This project ships two MCP servers (LinkedIn tools and Document tools) plus prompt agents for a job‑search workflow. Code targets Python 3.13 and uses FastMCP over stdio. Keep servers quiet on stdout and return small, JSON‑serializable dicts.

## Architecture (what to know first)
- LinkedIn MCP: `src/linkedin_tools.py` wraps `LinkedInClient` (`src/linkedin_mcp.py`). Exposes dynamic tools `li_build_session`, `li_methods`, `li_call` so agents can discover and invoke underlying `linkedin-api` methods. Use `location_name` (not `location`) with `search_jobs`.
- Document MCP: `src/doc_tools.py` provides resume/job‑doc utilities: `check_prereqs`, `md_to_pdf` (Pandoc→PDF via XeLaTeX preferred, `wkhtmltopdf` fallback), `pdf_to_text` (pdfminer.six).
- Prompt agents: `.github/prompts/*.prompt.md` implement workflows (Aggregator → Tailor → Recruiter). They expect the MCP servers to be running over stdio.

## Developer workflows (Windows PowerShell)
- Install: `pip install -r requirements.txt` (Python ≥ 3.13).
- Auth (LinkedIn): set `LINKEDIN_EMAIL` and `LINKEDIN_PASSWORD`; or `LINKEDIN_LI_AT` (cookie). The client defaults to username/password; cookie path is commented in `LinkedInClient._ensure_api`.
- Run servers (stdio):
  - LinkedIn: `python .\src\linkedin_tools.py`
  - Docs: `python .\src\doc_tools.py`
- Debug safely: `MCP_DEBUG_SMOKE=1` runs a tiny LinkedIn search and logs to stderr. Never print to stdout before `server.run()`.

## Patterns and conventions
- Register tools with `@server.tool()` and raise `ToolError` for user‑visible failures. Return compact dicts like `{ ok, method, path, logs }`.
- All diagnostics go to stderr; stdout is reserved for the JSON‑RPC stream.
- Dynamic LinkedIn flow:
  - Discover: `li_methods(prefix="search_")`
  - Invoke: `li_call(method="search_jobs", args={"keywords":"AI", "location_name":"Germany", "limit":10})`
- Doc tools behavior:
  - `md_to_pdf`: prefers `pandoc` + `xelatex`; if `xelatex` missing, tries Pandoc default engine; or `method="wkhtmltopdf"` (Pandoc→HTML→wkhtmltopdf).
  - `pdf_to_text`: uses `pdfminer.six`; if missing, surface an actionable ToolError to install it.

## External dependencies (Windows‑friendly)
- Pandoc: `winget install --id=JohnMacFarlane.Pandoc -e`
- MiKTeX (XeLaTeX): `winget install --id=MiKTeX.MiKTeX -e`
- wkhtmltopdf: `winget install --id=wkhtmltopdf.wkhtmltopdf -e`
- Poppler (pdftotext) optional; `pdf_to_text` relies on `pdfminer.six` by default.

## Key files
- `src/linkedin_mcp.py` — Thin client (auth, dynamic method discovery/invocation; convenience wrappers like `search_jobs`).
- `src/linkedin_tools.py` — LinkedIn MCP server (3 tools; stdio). Honors `MCP_DEBUG_SMOKE` for a minimal smoke test.
- `src/doc_tools.py` — Document MCP server (3 tools). Returns `{ ok, path, logs }` and install notes from `check_prereqs`.
- `.github/prompts/` — Agents for Job Digest, CV/Cover Letter tailoring, and Recruiter workflow.

Notes
- The `linkedin-api` library uses undocumented endpoints and may violate LinkedIn ToS; prefer official APIs when possible.
