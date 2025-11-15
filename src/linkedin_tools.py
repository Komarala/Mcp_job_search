"""MCP server exposing LinkedIn tools (unofficial) with low CPU footprint.

Tools:
 - li_build_session(): ensure auth / returns brief info
 - li_search_jobs(keywords?, location?, limit=10)
 - li_job_detail(job_id)
 - li_my_profile()
 - li_profile(public_id)
 - li_company(company_id_or_universal_name)

Auth:
 - Use env LINKEDIN_EMAIL & LINKEDIN_PASSWORD, or LINKEDIN_LI_AT cookie.

DISCLAIMER: May violate LinkedIn ToS. Prefer official APIs. Use at your own risk.
"""
from __future__ import annotations

from typing import Any, Dict, Optional
import os

try:
    # Newer versions of the mcp package may not export ToolError from fastmcp
    from mcp.server.fastmcp import FastMCP  # type: ignore
    from mcp.server.fastmcp.exceptions import ToolError
except ImportError:  # Fallback if ToolError symbol moved/removed
    from mcp.server.fastmcp import FastMCP  # type: ignore
    class ToolError(Exception):
        """Minimal fallback ToolError matching expected interface."""
        pass

from linkedin_mcp import LinkedInClient, LinkedInAuthError, LinkedInClientError

server = FastMCP("linkedin-tools", port=int(os.getenv("MCP_PORT", "5001")))

_client: Optional[LinkedInClient] = None

def _client_lazy() -> LinkedInClient:
    global _client
    if _client is None:
        _client = LinkedInClient()
    return _client

@server.tool()
def li_build_session() -> Dict[str, Any]:
    """Ensure LinkedIn session is established. Returns auth method used."""
    try:
        c = _client_lazy()
        # force init
        c._ensure_api()
        return {
            "ok": True,
            "auth": "LI_AT" if os.getenv("LINKEDIN_LI_AT") else "username_password",
        }
    except LinkedInAuthError as e:
        raise ToolError(str(e))

@server.tool()
def li_methods(include_private: bool = False, prefix: Optional[str] = None) -> Dict[str, Any]:
    """List available public linkedin client methods for dynamic invocation."""
    try:
        methods = _client_lazy().list_methods(include_private=include_private, prefix=prefix, exclude=["list_methods", "call_method"])
        return {"methods": methods}
    except (LinkedInClientError, LinkedInAuthError) as e:
        raise ToolError(str(e))

@server.tool()
def li_call(method: str, args: Optional[Dict[str, Any]] = None, posargs: Optional[list] = None) -> Dict[str, Any]:
    """Invoke any allowed linkedin client method.

    Args:
      method: method name on underlying client (e.g. 'search_jobs').
      args: keyword arguments dict.
      posargs: optional positional args list.
    Returns wrapper with 'ok', 'result', 'method'.
    """
    if not method:
        raise ToolError("Missing method")
    try:
        result = _client_lazy().call_method(method=method, args=args, posargs=posargs)
        return {"ok": True, "method": method, "result": result}
    except (LinkedInClientError, LinkedInAuthError) as e:
        raise ToolError(str(e))

if __name__ == "__main__":
    # IMPORTANT: Do not print to stdout before starting the MCP server.
    # Any diagnostics must go to stderr to avoid corrupting the JSON-RPC stream.
    import sys
    if os.getenv("MCP_DEBUG_SMOKE"):
        # Lightweight structured debug output (stderr only) without dumping full raw JSON.
        import logging
        logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
        try:
            cli = _client_lazy()
            res = cli.search_jobs(keywords="AI", location="Germany", limit=1)
            summaries = res.get("summaries", []) if isinstance(res, dict) else []
            logging.info("smoke search_jobs count=%s sample=%s", len(summaries), summaries[:1])
        except Exception:
            logging.exception("Debug preflight failed")
    if os.getenv("MCP_DEBUG"):
        import logging
        logging.basicConfig(stream=sys.stderr, level=logging.DEBUG, format="%(asctime)s %(levelname)s %(message)s")
        logging.debug("Starting FastMCP server 'linkedin-tools' on stdio")
    server.run(transport="stdio")
