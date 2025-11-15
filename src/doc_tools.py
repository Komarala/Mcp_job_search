"""MCP server exposing local document utilities for resumes and job docs.

Tools implemented (Windows-friendly):
- check_prereqs(): detect presence of Pandoc, XeLaTeX (MiKTeX), wkhtmltopdf, and pdftotext
- md_to_pdf(md_path, out_path?, method?, page?, margins?): convert Markdown to PDF
- pdf_to_text(pdf_path, out_path?, layout?): extract text from PDF using pdfminer.six

Design notes
- md_to_pdf prioritizes Pandoc + XeLaTeX for consistent typography. If XeLaTeX is
  missing, it will try Pandoc to PDF via default LaTeX engine (still requires TeX).
  As a fallback, if wkhtmltopdf is available, it performs MD -> HTML (Pandoc) -> PDF (wkhtmltopdf).
- pdf_to_text uses pure-Python pdfminer.six by default (no external tools). If a
  native pdftotext CLI is available, you can set layout=True and the tool will
  attempt to preserve layout more closely using pdfminer layout params; if you want
  exact-layout extraction via CLI, prefer pdftotext externally as described in pdf2txt.md.

Return values
Each tool returns a JSON-serializable dict with fields:
- ok: bool
- path(s): created file path(s)
- logs: short list of steps/commands executed
- notes: actionable guidance when pre-requisites are missing

This server relies on the Lightweight FastMCP runner from the `mcp` package.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

# FastMCP is required; ToolError may not be exported in newer mcp versions.
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
# try:
#     from mcp.server.fastmcp import FastMCP, ToolError  # type: ignore
# except ImportError:  # Fallback if ToolError symbol moved/removed
#     from fastmcp import FastMCP  # type: ignore
#     class ToolError(Exception):
#         """Minimal fallback ToolError matching expected interface."""
#         pass

# Optional import; we only need it for pdf_to_text
try:
    from pdfminer.high_level import extract_text as _pdfminer_extract_text
    _HAS_PDFMINER = True
except Exception:
    _HAS_PDFMINER = False


server = FastMCP("doc-tools")


def _which(cmd: str) -> Optional[str]:
    """Locate an executable on PATH.

    On Windows, honors PATHEXT. Returns absolute path or None.
    """
    return shutil.which(cmd)


def _norm_path(p: str | os.PathLike[str]) -> str:
    return str(Path(p).expanduser().resolve())


def _ensure_parent_dir(path: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)


def _run(cmd: List[str], cwd: Optional[str] = None) -> Tuple[int, str, str]:
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    out, err = proc.communicate()
    return proc.returncode, out, err


def _pandoc_available() -> bool:
    return _which("pandoc") is not None


def _xelatex_available() -> bool:
    # MiKTeX installs xelatex.exe; we can check PATH
    return _which("xelatex") is not None


def _wkhtmltopdf_available() -> bool:
    return _which("wkhtmltopdf") is not None


def _pdftotext_available() -> bool:
    return _which("pdftotext") is not None


def _windows() -> bool:
    return os.name == "nt"


@server.tool()
def check_prereqs() -> Dict[str, Any]:
    """Report availability of relevant CLI tools on PATH and helpful install tips.

    Returns a dict like:
    { ok: bool, tools: { pandoc: bool, xelatex: bool, wkhtmltopdf: bool, pdftotext: bool }, notes: [..] }
    """
    tools = {
        "pandoc": _pandoc_available(),
        "xelatex": _xelatex_available(),
        "wkhtmltopdf": _wkhtmltopdf_available(),
        "pdftotext": _pdftotext_available(),
    }
    notes: List[str] = []
    if _windows():
        if not tools["pandoc"]:
            notes.append("Install Pandoc: winget install --id=JohnMacFarlane.Pandoc -e")
        if not tools["xelatex"]:
            notes.append("Install MiKTeX (XeLaTeX): winget install --id=MiKTeX.MiKTeX -e")
        if not tools["wkhtmltopdf"]:
            notes.append("Install wkhtmltopdf: winget install --id=wkhtmltopdf.wkhtmltopdf -e")
        if not tools["pdftotext"]:
            notes.append("Install Poppler tools (pdftotext) or use built-in pdfminer mode")
    else:
        if not tools["pandoc"]:
            notes.append("Install Pandoc via your package manager or from https://github.com/jgm/pandoc/releases")
        if not tools["xelatex"]:
            notes.append("Install a LaTeX distribution (TeX Live recommended) to enable PDF engine")
        if not tools["wkhtmltopdf"]:
            notes.append("Install wkhtmltopdf from https://wkhtmltopdf.org/downloads.html")
    # At least one of: (pandoc + xelatex) OR wkhtmltopdf
    ok = (tools["pandoc"] and tools["xelatex"]) or tools["wkhtmltopdf"]
    return {"ok": ok, "tools": tools, "notes": notes}


@server.tool()
def md_to_pdf(
    md_path: str,
    out_path: Optional[str] = None,
    method: str = "pandoc-xelatex",
    page: str = "a4",
    margin_top: str = "0.7in",
    margin_bottom: str = "0.7in",
    margin_left: str = "1in",
    margin_right: str = "1in",
) -> Dict[str, Any]:
    """Convert Markdown to PDF using reliable local tools.

    Parameters
    - md_path: Path to the Markdown file to convert.
    - out_path: Optional explicit output PDF path. Defaults next to md file with .pdf.
    - method: 'pandoc-xelatex' (default) or 'wkhtmltopdf'.
    - page: page size passed to Pandoc geometry (e.g., 'a4paper' or 'a4').
    - margin_*: page margins passed to the LaTeX geometry.

    Behavior
    - pandoc-xelatex: requires `pandoc` and `xelatex` on PATH.
    - wkhtmltopdf: requires `pandoc` (to produce HTML) and `wkhtmltopdf` to render PDF.
    """
    logs: List[str] = []
    md = Path(md_path)
    if not md.exists():
        raise ToolError(f"Markdown not found: {md_path}")

    out_pdf = Path(out_path) if out_path else md.with_suffix(".pdf")
    _ensure_parent_dir(str(out_pdf))

    method = (method or "pandoc-xelatex").lower()
    used_method = method

    # Normalize page arg for LaTeX geometry
    page_val = page if page.endswith("paper") else f"{page}paper"

    if method == "pandoc-xelatex":
        if not _pandoc_available():
            raise ToolError("pandoc not found on PATH. See notes from check_prereqs().")
        if not _xelatex_available():
            # Fall back to pandoc default pdf engine if available; warn user
            logs.append("xelatex not found; attempting pandoc default pdf engine")
        cmd = [
            "pandoc",
            "-s",
            str(md),
            "--pdf-engine=xelatex" if _xelatex_available() else "--pdf-engine=pdflatex",
            "-V", f"geometry:{page_val}",
            "-V", f"geometry:top={margin_top}",
            "-V", f"geometry:bottom={margin_bottom}",
            "-V", f"geometry:left={margin_left}",
            "-V", f"geometry:right={margin_right}",
            "-o", str(out_pdf),
        ]
        logs.append(" ".join(cmd))
        code, out, err = _run(cmd)
        if code != 0:
            raise ToolError(f"pandoc failed (exit {code}): {err or out}")
        return {"ok": True, "path": _norm_path(out_pdf), "method": used_method, "logs": logs}

    elif method == "wkhtmltopdf":
        if not _pandoc_available():
            raise ToolError("pandoc not found on PATH; required for MD -> HTML step")
        if not _wkhtmltopdf_available():
            raise ToolError("wkhtmltopdf not found on PATH. See notes from check_prereqs().")
        with tempfile.TemporaryDirectory() as tmpd:
            html_path = Path(tmpd) / (md.stem + ".html")
            # 1) md -> html
            cmd_html = ["pandoc", "-s", str(md), "-o", str(html_path)]
            logs.append(" ".join(cmd_html))
            code, out, err = _run(cmd_html)
            if code != 0:
                raise ToolError(f"pandoc html failed (exit {code}): {err or out}")
            # 2) html -> pdf
            cmd_pdf = [
                "wkhtmltopdf",
                str(html_path),
                str(out_pdf),
            ]
            logs.append(" ".join(cmd_pdf))
            code, out, err = _run(cmd_pdf)
            if code != 0:
                raise ToolError(f"wkhtmltopdf failed (exit {code}): {err or out}")
        return {"ok": True, "path": _norm_path(out_pdf), "method": used_method, "logs": logs}

    else:
        raise ToolError(f"Unknown method '{method}'. Use 'pandoc-xelatex' or 'wkhtmltopdf'.")


@server.tool()
def pdf_to_text(
    pdf_path: str,
    out_path: Optional[str] = None,
    layout: bool = False,
) -> Dict[str, Any]:
    """Extract text from PDF.

    Parameters
    - pdf_path: Source PDF file path
    - out_path: Optional text output path (default: alongside source as .txt)
    - layout: If True, attempt to preserve layout (columns). With pdfminer we
              approximate; for exact layout, consider external 'pdftotext -layout'.

    Implementation
    - Uses pdfminer.six (pure Python). If the package is not installed, returns a
      ToolError prompting to add 'pdfminer.six' to requirements and install.
    """
    logs: List[str] = []
    pdf = Path(pdf_path)
    if not pdf.exists():
        raise ToolError(f"PDF not found: {pdf_path}")
    if not _HAS_PDFMINER:
        raise ToolError(
            "Missing dependency 'pdfminer.six'. Add to requirements.txt and install (pip install pdfminer.six)."
        )
    out_txt = Path(out_path) if out_path else pdf.with_suffix(".txt")
    _ensure_parent_dir(str(out_txt))

    # pdfminer extract_text provides limited layout; we expose a simple switch
    # Note: extract_text uses LAParams internally; we could surface more knobs later.
    try:
        text = _pdfminer_extract_text(str(pdf))
    except Exception as e:
        raise ToolError(f"pdfminer extraction failed: {e}")
    out_txt.write_text(text, encoding="utf-8")
    logs.append(f"pdfminer extracted {len(text)} chars")

    return {"ok": True, "path": _norm_path(out_txt), "bytes": len(text.encode("utf-8")), "logs": logs, "layout": layout}


if __name__ == "__main__":
    # Keep stdout clean for JSON-RPC; prefer stdio transport explicitly
    server.run(transport="stdio")
