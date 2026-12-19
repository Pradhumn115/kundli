"""Markdown kundli report -> styled HTML -> PDF (printed by headless Google Chrome)."""
from __future__ import annotations

import os
from html import escape as html_escape
import shutil
import subprocess
import tempfile
from pathlib import Path

import markdown

CHROME_CANDIDATES = [
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
    'google-chrome', 'chromium', 'chromium-browser', 'microsoft-edge',
]

CSS = """
@page { size: A4 landscape; margin: 11mm 10mm 12mm 10mm; }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: -apple-system, "Segoe UI", "Helvetica Neue", Arial, "Noto Sans", sans-serif;
       font-size: 8.6pt; line-height: 1.38; color: #1d1b26; margin: 0; }
h1 { font-size: 20pt; margin: 0 0 4pt; color: #3b2a6b; border-bottom: 2.5pt solid #c9a227; padding-bottom: 5pt; }
h2 { font-size: 13pt; color: #3b2a6b; margin: 14pt 0 5pt; padding: 3pt 7pt; background: #f1edf9;
     border-left: 4pt solid #c9a227; break-after: avoid; }
h2:not(:first-of-type) { break-before: auto; }
h3 { font-size: 10.3pt; color: #4a3a85; margin: 10pt 0 3pt; break-after: avoid; }
p, li { margin: 2pt 0 4pt; }
ul { margin: 2pt 0 6pt 14pt; padding: 0; }
strong { color: #2a1f52; }
table { border-collapse: collapse; width: 100%; margin: 3pt 0 7pt; font-size: 8pt; break-inside: auto; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
th { background: #3b2a6b; color: #fff; font-weight: 600; text-align: left; padding: 2.5pt 4pt; }
td { padding: 2pt 4pt; border-bottom: 0.6pt solid #e2dcef; vertical-align: top; }
tr:nth-child(even) td { background: #faf8fd; }
code { font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 7.8pt; background: #f3f1f7; padding: 0 2pt; }
a { color: #4a3a85; text-decoration: none; }
/* divisional charts: 23 small tables -> two per row */
.vargas { column-count: 2; column-gap: 14pt; }
.vargas h3 { break-inside: avoid; margin-top: 6pt; }
.vargas table { break-inside: avoid; }
.cover { margin-bottom: 6pt; color: #5b5670; font-size: 8.4pt; }
"""


def _find_chrome() -> str:
    for c in CHROME_CANDIDATES:
        if Path(c).exists():
            return c
        found = shutil.which(c)
        if found:
            return found
    raise RuntimeError("Google Chrome / Chromium / Edge not found - needed to print the PDF.")


def markdown_to_html(md_text: str, title: str) -> str:
    # Reports contain user-supplied text (name, place). Never let raw HTML through: escape it before conversion,
    # so nothing can inject tags into the page Chrome prints. The page also carries a CSP (default-src 'none'):
    # no scripts and no network loads.
    md_text = md_text.replace('&', '&amp;').replace('<', '&lt;')
    title = html_escape(title)
    body = markdown.markdown(md_text, extensions=['tables', 'sane_lists'])
    # Put the divisional-chart section (h2 "5. Divisional charts") into a 2-column flow.
    start = body.find('<h2>5. Divisional charts')
    if start != -1:
        h3_start = body.find('<h3>', start)
        end = body.find('<h2>', start + 4)
        if h3_start != -1 and end != -1 and h3_start < end:
            body = body[:h3_start] + '<div class="vargas">' + body[h3_start:end] + '</div>' + body[end:]
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
            f'<title>{title}</title>'
            f'<style>{CSS}</style></head><body>{body}</body></html>')


def md_file_to_pdf(md_path: Path, pdf_path: Path | None = None) -> Path:
    md_path = Path(md_path)
    pdf_path = Path(pdf_path) if pdf_path else md_path.with_suffix('.pdf')
    title = md_path.stem.replace('_', ' ')
    html = markdown_to_html(md_path.read_text(encoding='utf-8'), title)
    chrome = _find_chrome()
    with tempfile.TemporaryDirectory() as tmp:
        html_file = Path(tmp) / 'report.html'
        html_file.write_text(html, encoding='utf-8')
        cmd = [chrome, '--headless=new', '--disable-gpu', '--no-pdf-header-footer',
               f'--user-data-dir={tmp}/profile', f'--print-to-pdf={pdf_path.resolve()}',
               html_file.resolve().as_uri()]
        # Chrome refuses to run as root with its sandbox on. Some hosts (Ubuntu with AppArmor
        # restricting user namespaces) cannot give a non-root container that sandbox either;
        # there KUNDLI_CHROME_NO_SANDBOX=1 opts out. The page is our own escaped Markdown under a
        # CSP that blocks scripts' network access, and the container should drop its capabilities.
        if (hasattr(os, 'geteuid') and os.geteuid() == 0) or os.environ.get('KUNDLI_CHROME_NO_SANDBOX') == '1':
            cmd.insert(1, '--no-sandbox')
        if os.environ.get('KUNDLI_IN_CONTAINER'):
            cmd.insert(1, '--disable-dev-shm-usage')
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if not pdf_path.exists() or pdf_path.stat().st_size == 0:
            raise RuntimeError(f"Chrome did not produce a PDF: {res.stderr[-500:]}")
    return pdf_path
