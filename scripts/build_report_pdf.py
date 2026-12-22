"""Build PDF reports from Markdown with Google Chrome or Microsoft Edge.

    python -m pip install markdown
    python scripts/build_report_pdf.py              # builds docs/d3/D3-Report.pdf (<= 12 pages)
    python scripts/build_report_pdf.py --peer-log   # builds docs/d3/D3-Peer-Contribution-Log.pdf
    python scripts/build_report_pdf.py --work-log   # builds docs/d3/D3-Agent-Work-Log.pdf
    python scripts/build_report_pdf.py --d2         # builds docs/d2/D2-Report.pdf (<= 8 pages)
"""

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "google-chrome", "chromium", "msedge",
]
STYLE = """@page { size: A4; margin: 15mm 14mm; }
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 9.4pt; line-height: 1.36; color: #111; }
h1 { font-size: 15.5pt; margin: 0 0 6pt; } h2 { font-size: 11.8pt; margin: 11pt 0 4pt; border-bottom: 1px solid #999; }
h3 { font-size: 10.2pt; margin: 8pt 0 3pt; }
p, li { margin: 3pt 0; } code { font-family: Consolas, monospace; font-size: 8.4pt; }
pre { background: #f5f5f5; padding: 5pt 7pt; border: 1px solid #ddd; font-size: 8.2pt; overflow-x: auto; }
a { color: #114; text-decoration: none; }
table { border-collapse: collapse; width: 100%; margin: 5pt 0; font-size: 8.4pt; page-break-inside: avoid; }
th, td { border: 1px solid #aaa; padding: 2.5pt 4pt; text-align: left; vertical-align: top; } th { background: #eee; }"""


def build_pdf(source: Path, target: Path, max_pages: int | None = None) -> int:
    browser = next((b for b in BROWSERS if Path(b).exists() or shutil.which(b)), None)
    if browser is None:
        sys.exit("Install Google Chrome or Microsoft Edge to build the PDF.")
    body = markdown.markdown(
        source.read_text(encoding="utf-8"), extensions=["tables", "sane_lists", "fenced_code"]
    )
    page = f'<!doctype html><html><head><meta charset="utf-8"><style>{STYLE}</style></head><body>{body}</body></html>'
    with tempfile.TemporaryDirectory() as folder:
        html_file = Path(folder) / "report.html"
        html_file.write_text(page, encoding="utf-8")
        subprocess.run(
            [browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
             f"--print-to-pdf={target}", html_file.as_uri()],
            check=True, capture_output=True, timeout=120,
        )
    pages = len(re.findall(rb"/Type\s*/Page[^s]", target.read_bytes()))
    note = "" if max_pages is None or pages <= max_pages else f" (more than the {max_pages}-page limit)"
    print(f"Wrote {target.relative_to(ROOT)}: {pages} pages{note}")
    return pages


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--d2", action="store_true", help="rebuild docs/d2/D2-Report.pdf (<= 8 pages)")
    parser.add_argument("--peer-log", action="store_true", help="build docs/d3/D3-Peer-Contribution-Log.pdf")
    parser.add_argument("--work-log", action="store_true", help="build docs/d3/D3-Agent-Work-Log.pdf")
    args = parser.parse_args()
    if args.d2:
        build_pdf(ROOT / "docs/d2/D2-Report.md", ROOT / "docs/d2/D2-Report.pdf", max_pages=8)
    elif args.peer_log:
        build_pdf(ROOT / "docs/d3/D3-Peer-Log.md", ROOT / "docs/d3/D3-Peer-Contribution-Log.pdf")
    elif args.work_log:
        build_pdf(ROOT / "docs/d3/D3-Agent-Work-Log.md", ROOT / "docs/d3/D3-Agent-Work-Log.pdf")
    else:
        build_pdf(ROOT / "docs/d3/D3-Report.md", ROOT / "docs/d3/D3-Report.pdf", max_pages=12)


if __name__ == "__main__":
    main()
