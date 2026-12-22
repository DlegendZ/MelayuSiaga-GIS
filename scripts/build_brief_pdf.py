"""Print docs/brief/technical_brief.html to docs/TECHNICAL_BRIEF.pdf and enforce two A4 pages.

The final reports use the same printer with another source, and the full report a higher limit::

    python scripts/build_brief_pdf.py --source docs/report/final_submission.html \
        --output docs/FINAL_SUBMISSION.pdf
    python scripts/build_brief_pdf.py --source docs/report/final_report_full.html \
        --output docs/FINAL_REPORT_FULL.pdf --max-pages 12
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/brief/technical_brief.html"
OUTPUT = ROOT / "docs/TECHNICAL_BRIEF.pdf"
MAX_PAGES = 2
BROWSERS = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    "msedge",
    "google-chrome",
    "chromium",
)


def find_browser():
    for candidate in BROWSERS:
        found = shutil.which(candidate) or (candidate if os.path.isfile(candidate) else None)
        if found:
            return found
    raise FileNotFoundError("Install Microsoft Edge or Google Chrome to print the brief")


def page_count(pdf_bytes):
    return len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", pdf_bytes))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--max-pages", type=int, default=MAX_PAGES)
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run(
            [
                find_browser(),
                "--headless",
                "--disable-gpu",
                "--no-pdf-header-footer",
                f"--user-data-dir={profile}",
                f"--print-to-pdf={args.output.resolve()}",
                args.source.resolve().as_uri(),
            ],
            check=True,
            capture_output=True,
            timeout=120,
        )
    pages = page_count(args.output.read_bytes())
    print(f"{args.output}: {pages} page(s)")
    if not 1 <= pages <= args.max_pages:
        sys.exit(f"build_brief_pdf: {args.output.name} has {pages} pages, limit {args.max_pages}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
