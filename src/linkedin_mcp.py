"""LinkedIn MCP client utilities (unofficial).

WARNING:
  This module uses the third-party 'linkedin-api' package which relies on LinkedIn's
  internal / undocumented endpoints. Usage may violate LinkedIn Terms of Service.
  Prefer official OAuth APIs when available. Use at your own risk.

Authentication options (environment variables):
  LINKEDIN_EMAIL / LINKEDIN_PASSWORD   (username & password login)
  or LINKEDIN_LI_AT                    (use existing LI_AT cookie token)

Expose high-level methods similar to IndeedClient:
  - search_jobs(keywords, location, limit)
  - get_job(job_id)
  - get_profile(public_id or me)
  - get_my_profile()
  - get_company(company_id or universal_name)

Rate limiting: simple sleep backoff on repeated failures.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple
import inspect

try:
    from linkedin_api import Linkedin  # runtime import; avoid using as a type directly
except ImportError:  # graceful degradation if dependency missing
    Linkedin = None  # type: ignore[assignment]




class LinkedInAuthError(Exception):
    pass


class LinkedInClientError(Exception):
    pass


@dataclass
class JobSummary:
    job_id: str | None
    title: str | None
    company: str | None
    location: str | None
    apply_url: str | None


class LinkedInClient:
    def __init__(self, email: Optional[str] = None, password: Optional[str] = None, li_at: Optional[str] = None):
        self.email = email or os.getenv("LINKEDIN_EMAIL")
        self.password = password or os.getenv("LINKEDIN_PASSWORD")
        self.li_at = li_at or os.getenv("LINKEDIN_LI_AT")
        # Internal cached linkedin-api client instance (runtime type); use Any to avoid optional dependency type errors.
        self._api: Any = None

    def _ensure_api(self) -> Any:
        if self._api is not None:
            return self._api
        if Linkedin is None:
            raise LinkedInAuthError("linkedin-api package not installed. Run: pip install linkedin-api")
        # if self.li_at:
        #     self._api = Linkedin(None, None, refresh_cookies=False, debug=False, proxies=None, authenticate=True, cookies={"LI_AT": self.li_at})  # type: ignore[call-arg]
        #     return self._api
        if not (self.email and self.password):
            raise LinkedInAuthError("Missing credentials: set LINKEDIN_EMAIL and LINKEDIN_PASSWORD or LINKEDIN_LI_AT")
        # Fallback to username/password auth
        self._api = Linkedin(self.email, self.password)
        return self._api

    # Generic method discovery and invocation
    def list_methods(
        self,
        *,
        include_private: bool = False,
        prefix: Optional[str] = None,
        exclude: Optional[Sequence[str]] = None,
    ) -> List[Dict[str, Any]]:
        """List available methods on the underlying linkedin-api client.

        Returns a list of dicts: {name, signature, doc}
        """
        api = self._ensure_api()
        exclude_set = set(exclude or ())

        methods: List[Dict[str, Any]] = []
        for name in dir(api):
            if name in exclude_set:
                continue
            if not include_private and name.startswith("_"):
                continue
            if prefix and not name.startswith(prefix):
                continue
            attr = getattr(api, name, None)
            if callable(attr):
                try:
                    sig = str(inspect.signature(attr))
                except Exception:
                    sig = "(…)"
                doc = inspect.getdoc(attr) or ""
                methods.append({
                    "name": name,
                    "signature": sig,
                    "doc": doc[:500],  # keep it brief
                })
        # stable order
        methods.sort(key=lambda m: m["name"])
        return methods

    def call_method(
        self,
        method: str,
        *,
        args: Optional[Dict[str, Any]] = None,
        posargs: Optional[Sequence[Any]] = None,
    ) -> Any:
        """Call any public method on the underlying linkedin-api client.

        - method: the method name on linkedin_api.linkedin.Linkedin
        - posargs: optional positional arguments sequence
        - args: optional keyword arguments mapping
        """
        api = self._ensure_api()
        if not method or not isinstance(method, str):
            raise LinkedInClientError("Invalid method name")
        if method.startswith("_"):
            raise LinkedInClientError("Private methods are not allowed")
        fn = getattr(api, method, None)
        if not callable(fn):
            raise LinkedInClientError(f"Method not found or not callable: {method}")
        try:
            return fn(*(posargs or ()), **(args or {}))
        except Exception as e:  # pragma: no cover - third-party variability
            raise LinkedInClientError(f"call_method({method}) failed: {e}") from e

    # Job search
    def search_jobs(self, keywords: Optional[str] = None, location: Optional[str] = None, limit: int = 10) -> Dict[str, Any]:
        api = self._ensure_api()
        try:
            results = api.search_jobs(keywords=keywords, location_name=location, limit=limit)
        except Exception as e:  # broad catch due to library variability
            raise LinkedInClientError(f"search_jobs failed: {e}") from e
        summaries: List[JobSummary] = []
        for r in results or []:
            job_id = str(r.get("jobPosting", {}).get("dashEntityUrn", "")).split("-")[-1] if r.get("jobPosting") else None
            title = r.get("title") or r.get("jobPosting", {}).get("title")
            company = (r.get("companyDetails", {}) or {}).get("company", {}).get("name")
            loc = r.get("formattedLocation") or r.get("location")
            apply_url = r.get("applyMethod", {}).get("companyApplyUrl") or r.get("canonicalPositionUrl")
            summaries.append(JobSummary(job_id, title, company, loc, apply_url))
        return {
            "summaries": [s.__dict__ for s in summaries],
            "raw": results,
        }

    def get_job(self, job_id: str) -> Dict[str, Any]:
        api = self._ensure_api()
        try:
            data = api.get_job(job_id)
            return data
        except Exception as e:
            raise LinkedInClientError(f"get_job failed: {e}") from e

    def get_profile(self, public_id: str) -> Dict[str, Any]:
        api = self._ensure_api()
        try:
            return api.get_profile(public_id)
        except Exception as e:
            raise LinkedInClientError(f"get_profile failed: {e}") from e

    def get_my_profile(self) -> Dict[str, Any]:
        # Attempt to fetch own profile; library may expose different call patterns.
        api = self._ensure_api()
        try:
            me = api.get_profile("me")  # some versions allow "me"; fallback to email local-part
            if not me:
                # Try using email prefix
                if self.email:
                    local = self.email.split("@")[0]
                    return api.get_profile(local)
            return me
        except Exception as e:
            raise LinkedInClientError(f"get_my_profile failed: {e}") from e

    def get_company(self, company: str) -> Dict[str, Any]:
        api = self._ensure_api()
        try:
            # company may be universal name or numeric ID; library attempts to handle
            return api.get_company(company)
        except Exception as e:
            raise LinkedInClientError(f"get_company failed: {e}") from e


__all__ = [
    "LinkedInClient",
    "JobSummary",
    "LinkedInAuthError",
    "LinkedInClientError",
]
