"""Run the full pipeline: extract -> transform -> synthetic LOB data -> data quality -> analysis -> outputs.

Usage:  py run_all.py            (uses cached downloads in data/raw)
        py run_all.py --refresh  (re-downloads all source data)
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))
sys.path.insert(1, str(Path(__file__).parent / "powerbi"))

import analysis  # noqa: E402
import build_pbip  # noqa: E402
import build_site  # noqa: E402
import dashboard  # noqa: E402
import export_pdf  # noqa: E402
import extract  # noqa: E402
import package  # noqa: E402
import quality  # noqa: E402
import reports  # noqa: E402
import run_sql  # noqa: E402
import synthetic_lob  # noqa: E402
import transform  # noqa: E402

if __name__ == "__main__":
    start = time.time()
    extract.main(refresh="--refresh" in sys.argv)
    lsoa, districts, population, benchmarks = transform.main()
    synthetic_lob.main(lsoa)
    quality.main(lsoa, population, benchmarks)
    analysis.main()
    run_sql.main(show=False)
    reports.main()
    dashboard.main()
    export_pdf.main()
    dashboard.main()  # rebuild so the freshly exported PDFs are embedded in the Downloads section
    build_pbip.main()
    build_site.main()
    package.main()
    print(f"\nDone in {time.time() - start:.0f}s. Open outputs/dashboard.html")
