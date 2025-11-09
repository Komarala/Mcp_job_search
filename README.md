# MCP Job Search – LinkedIn dynamic tools

This workspace exposes an MCP server with lightweight LinkedIn tooling. It keeps a single tool to ensure a LinkedIn session and two generic tools to discover and call any public method from the underlying `linkedin-api` library, avoiding repetitive per-method wrappers.

Warning: The third‑party `linkedin-api` package uses undocumented LinkedIn endpoints and may violate LinkedIn’s Terms of Service. Prefer official APIs where possible and use at your own risk.

## What’s included

- `src/linkedin_mcp.py`: Thin client around `linkedin_api.linkedin.Linkedin` with:
	- `list_methods(...)` – discover callable methods with signature/doc
	- `call_method(...)` – invoke any public method dynamically
	- Convenience methods (e.g., `search_jobs`, `get_job`, `get_profile`) maintained for backwards compatibility
- `src/linkedin_tools.py`: MCP server exposing three tools to LLMs/clients:
	- `li_build_session()` – ensure session is authenticated
	- `li_methods(include_private=False, prefix=None)` – list available methods
	- `li_call(method, args=None, posargs=None)` – call any allowed method

## Requirements

- Python ≥ 3.13 (per `pyproject.toml`)
- Packages (installed automatically if you use `pip` on this project):
	- `mcp`, `mcp[cli]`, `requests`, `linkedin-api`

## Setup (Windows PowerShell)

You can use the provided script `src/env.ps1` to set environment variables for the current shell session.

```powershell
# (Optional) Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Configure LinkedIn credentials for this session
$env:LINKEDIN_EMAIL = "your-email@example.com"
$env:LINKEDIN_PASSWORD = "your-password"
# Alternatively, if you have a valid LI_AT cookie token
# $env:LINKEDIN_LI_AT = "<li_at_cookie_value>"

# Or source the helper (adjust values inside as needed)
./src/env.ps1
```

Notes
- Only one authentication path is required: either `LINKEDIN_EMAIL` + `LINKEDIN_PASSWORD` or `LINKEDIN_LI_AT` (cookie). The current code defaults to username/password unless you enable the cookie path inside `LinkedInClient` (commented due to upstream variability).

## Running the MCP server (LinkedIn)

The server is a simple `FastMCP` process speaking over stdio. You can run it directly for local testing or wire it into your MCP-enabled client.

```powershell
python .\src\linkedin_tools.py
```

Your MCP client (or LLM IDE integration) should then be able to discover the following tools:

- `li_build_session`
- `li_methods`
- `li_call`

## Tools exposed to LLMs/clients

### li_build_session()

Ensure the LinkedIn client is initialized and authenticated.

Response shape:
```json
{
	"ok": true,
	"auth": "username_password" | "LI_AT"
}
```

Errors: Raises a tool error if credentials are missing or login fails.

### li_methods(include_private: bool = false, prefix?: string)

List callable methods available on the underlying `linkedin_api.linkedin.Linkedin` instance.

Parameters
- `include_private` (default: false): include names starting with `_`.
- `prefix`: filter to methods beginning with the given prefix (e.g., `search_`).

Sample response (truncated):
```json
{
	"methods": [
		{
			"name": "get_profile",
			"signature": "(public_id: Optional[str] = None, urn_id: Optional[str] = None) -> Dict",
			"doc": "get_profile: Get a profile by public id or urn id ..."
		},
		{
			"name": "search_jobs",
			"signature": "(keywords: Optional[str] = None, companies: Optional[List[str]] = None, location_name: Optional[str] = None, limit: int = -1, ...) -> List[Dict]",
			"doc": "Perform a LinkedIn search for jobs."
		}
	]
}
```

### li_call(method: string, args?: object, posargs?: any[])

Invoke any public method on the underlying client dynamically.

Parameters
- `method`: name of the method to call (e.g., `search_jobs`, `get_profile`).
- `args`: key/value mapping of keyword arguments.
- `posargs`: array of positional arguments if the method requires positional usage.

Response shape:
```json
{
	"ok": true,
	"method": "search_jobs",
	"result": { /* method-specific return value */ }
}
```

Notes
- Argument names must match the method signature reported by `li_methods`. For example, `search_jobs` uses `location_name` (not `location`).
- Private methods (names starting with `_`) are blocked.

## Quick examples

Use these as reference for MCP tool requests (actual calling shape depends on your MCP client).

1) Ensure auth
```json
{
	"tool": "li_build_session",
	"params": {}
}
```

2) Discover available search methods
```json
{
	"tool": "li_methods",
	"params": { "prefix": "search_" }
}
```

3) Search jobs dynamically
```json
{
	"tool": "li_call",
	"params": {
		"method": "search_jobs",
		"args": { "keywords": "AI", "location_name": "Germany", "limit": 10 }
	}
}
``;

4) Get current user profile (if supported by your account)
```json
{
	"tool": "li_call",
	"params": {
		"method": "get_profile",
		"args": { "public_id": "me" }
	}
}
```

## Using the Python client directly (optional)

You can also call the thin client without MCP:

```python
from src.linkedin_mcp import LinkedInClient

cli = LinkedInClient()
cli.search_jobs(keywords="AI", location="Germany", limit=5)  # convenience wrapper

# Fully dynamic invocation
jobs = cli.call_method("search_jobs", args={"keywords": "AI", "location_name": "Germany", "limit": 5})
me = cli.call_method("get_profile", args={"public_id": "me"})
```

## Troubleshooting

- Missing `LINKEDIN_EMAIL`/`LINKEDIN_PASSWORD` or `LINKEDIN_LI_AT` → set environment variables (see Setup).
- Cookies or authentication changes upstream may break login; try updating `linkedin-api` or switching auth modes.
- Rate limiting/suspension risks exist; the third‑party library uses simple random waits. Consider lowering request volume.

## Legal and ToS

This project is for educational purposes. Interacting with LinkedIn via undocumented endpoints may violate their Terms of Service. You are responsible for compliance with all applicable terms and laws.

## Security & Secrets

- Never commit real passwords, OAuth client secrets, or cookie tokens. The file `src/env.ps1` contains only placeholder values.
- Set sensitive values per-session (for example in PowerShell: `$env:LINKEDIN_EMAIL = "you@example.com"`), or use a secrets manager.
- Rotate any credentials that were previously committed in plaintext.
- Ensure all debug output stays on stderr and avoid dumping large payloads; `MCP_DEBUG_SMOKE` now logs only a short summary.

