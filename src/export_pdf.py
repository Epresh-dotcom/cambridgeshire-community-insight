"""Export the HTML outputs to PDF using a locally installed Edge or Chrome (headless print-to-PDF)."""
import os
import subprocess
import tempfile
from pathlib import Path

import config as C

BROWSERS = [
    Path(os.environ.get("ProgramFiles(x86)", "")) / "Microsoft/Edge/Application/msedge.exe",
    Path(os.environ.get("ProgramFiles", "")) / "Microsoft/Edge/Application/msedge.exe",
    Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe",
]
PAGES = ["briefing_note", "dashboard", "data_quality_report"]


def find_browser():
    return next((b for b in BROWSERS if b.exists()), None)


def export(html, pdf, browser, wait_ms=20000):
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run([str(browser), "--headless=new", "--disable-gpu-sandbox", "--no-first-run",
                        f"--user-data-dir={profile}", "--no-pdf-header-footer",
                        f"--virtual-time-budget={wait_ms}", f"--print-to-pdf={pdf}", html.as_uri()],
                       check=True, capture_output=True, timeout=180)


def main():
    print("Exporting PDFs")
    browser = find_browser()
    if browser is None:
        print("  skipped: Edge or Chrome not found")
        return
    for name in PAGES:
        html, pdf = C.OUTPUTS / f"{name}.html", C.OUTPUTS / f"{name}.pdf"
        export(html, pdf, browser)
        print(f"  {pdf.name} ({pdf.stat().st_size / 1e3:.0f} KB)")


if __name__ == "__main__":
    main()
