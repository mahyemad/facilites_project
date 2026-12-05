"""Build docs/d2/D2-Report.pdf from docs/d2/D2-Report.md with Google Chrome or Microsoft Edge.

    py -m pip install markdown
    py scripts/build_report_pdf.py

The PDF uses A4 pages. The script prints the page count, and D2 allows at most 8 pages.
Relative links become links to the files at the d2 tag on GitHub, so the PDF has no local paths.
"""

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "docs" / "d2" / "D2-Report.md"
TARGET = ROOT / "docs" / "d2" / "D2-Report.pdf"
REPOSITORY = "https://github.com/mahyemad/facilites_project/blob/d2/"
BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "google-chrome", "chromium", "msedge",
]
STYLE = """@page { size: A4; margin: 16mm 15mm; }
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 9.6pt; line-height: 1.35; color: #111; }
h1 { font-size: 16pt; margin: 0 0 6pt; } h2 { font-size: 12pt; margin: 12pt 0 4pt; border-bottom: 1px solid #999; }
p, li { margin: 3pt 0; } code { font-family: Consolas, monospace; font-size: 8.6pt; } a { color: #114; text-decoration: none; }
table { border-collapse: collapse; width: 100%; margin: 5pt 0; font-size: 8.6pt; page-break-inside: avoid; }
th, td { border: 1px solid #aaa; padding: 2.5pt 4pt; text-align: left; vertical-align: top; } th { background: #eee; }"""


def repository_link(match):
    """Point a link relative to the report at the same file on GitHub."""
    path = (SOURCE.parent / match.group(1)).resolve().relative_to(ROOT).as_posix()
    return f'href="{REPOSITORY}{path}{match.group(2) or ""}"'


def main():
    browser = next((b for b in BROWSERS if Path(b).exists() or shutil.which(b)), None)
    if browser is None:
        sys.exit("Install Google Chrome or Microsoft Edge to build the PDF.")
    body = markdown.markdown(SOURCE.read_text(encoding="utf-8"), extensions=["tables", "sane_lists"])
    body = re.sub(r'href="(?!https?:|mailto:|#)([^"#]+)(#[^"]*)?"', repository_link, body)
    page = f'<!doctype html><html><head><meta charset="utf-8"><style>{STYLE}</style></head><body>{body}</body></html>'
    with tempfile.TemporaryDirectory() as folder:
        html_file = Path(folder) / "report.html"
        html_file.write_text(page, encoding="utf-8")
        subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={TARGET}", html_file.as_uri()],
                       check=True, capture_output=True, timeout=120)
    pages = len(re.findall(rb"/Type\s*/Page[^s]", TARGET.read_bytes()))
    print(f"Wrote {TARGET.name}: {pages} pages" + ("" if pages <= 8 else " (more than the 8-page limit)"))


if __name__ == "__main__":
    main()
