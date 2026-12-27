"""Write the GitHub Pages landing page (index.html at the repository root) and .nojekyll."""
import json

import config as C

GH_USER = "Epresh-dotcom"
REPO = "cambridgeshire-community-insight"
SITE_URL = f"https://{GH_USER.lower()}.github.io/{REPO}/"
CODE_URL = f"https://github.com/{GH_USER}/{REPO}"
PBIX = "powerbi/CambridgeshireInsight.pbix"


def landing_page(f):
    cards = [
        ("outputs/dashboard.html", "Interactive dashboard", "Maps, scorecard, benchmarking, trends, forecasts and data quality"),
        ("outputs/briefing_note.pdf", "Briefing note (PDF)", "Two-page executive briefing with key messages and recommendations"),
        ("outputs/dashboard.pdf", "Dashboard (PDF)", "Print-ready version of the full dashboard"),
        ("outputs/data_quality_report.pdf", "Data quality report (PDF)", "Published-data reconciliation and line-of-business monitoring"),
        ("outputs/cambridgeshire_scorecard.xlsx", "Scorecard pack (Excel)", "District RAG scorecard, benchmarking, priority areas, forecasts"),
        (CODE_URL, "Source code (GitHub)", "Python pipeline, SQL, tests, Power BI model and methodology"),
    ]
    if (C.ROOT / PBIX).exists():
        cards.insert(5, (PBIX, "Power BI report (.pbix)",
                         "Native Power BI report: 5 pages, star-schema model, 29 DAX measures. Opens in Power BI Desktop"))
    card_html = "".join(f"<a class='card' href='{h}'><b>{t}</b><span>{d}</span></a>" for h, t, d in cards)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cambridgeshire Community Insight - Ebuka Ogbonna</title>
<meta name="description" content="Deprivation, ageing and adult social care demand across Cambridgeshire. A data analysis portfolio project.">
<style>
body{{font-family:Segoe UI,Arial,sans-serif;margin:0;color:#1f2937;background:#f8fafc;line-height:1.55}}
header{{background:linear-gradient(120deg,#003b5c,#005a8c);color:#fff;padding:2.2rem 1.5rem}}
.wrap{{max-width:980px;margin:0 auto}}header h1{{margin:0 0 .3rem;font-size:1.9rem}}header p{{margin:0;opacity:.92}}
main{{padding:1.5rem}}h2{{color:#003b5c}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:1rem}}
.card{{display:block;background:#fff;border:1px solid #e5e7eb;border-top:4px solid #00857c;border-radius:10px;padding:1rem;
  text-decoration:none;color:#1f2937}}.card:hover{{border-top-color:#005a8c;box-shadow:0 2px 8px rgba(0,0,0,.08)}}
.card b{{display:block;color:#003b5c;margin-bottom:.2rem}}.card span{{font-size:.9rem;color:#6b7280}}
ul.f li{{margin:.35rem 0}}img{{max-width:100%;border:1px solid #e5e7eb;border-radius:8px}}
footer{{font-size:.82rem;color:#6b7280;padding:1rem 1.5rem 2rem}}
</style></head><body>
<header><div class="wrap"><h1>Cambridgeshire Community Insight</h1>
<p>Deprivation, ageing and adult social care demand across Cambridgeshire's {f['lsoas']} neighbourhoods.
A data analysis portfolio project by Ebuka Ogbonna.</p></div></header>
<main><div class="wrap">
<h2>View the work</h2><div class="cards">{card_html}</div>
<h2>Key findings</h2><ul class="f">
<li><b>Falls:</b> emergency admissions for falls in people aged 65+ are significantly worse than England. Cambridgeshire
ranks 14 of {f['peer_group_size']} in its adult social care peer group.</li>
<li><b>Deprivation:</b> {f['fenland_lsoas_nat_most_deprived_20pct']} of the county's {f['lsoas_nat_most_deprived_20pct']}
neighbourhoods in England's most deprived 20% are in Fenland.</li>
<li><b>Demand:</b> ONS projects the 65+ population to grow {f['ons_pop65_growth_pct']}% and the 85+ population
{f['ons_pop85_growth_pct']}% by {f['forecast_to']}. A linear trend, which back-tests at {f['rolling_mape_65_h5']}% error five
years ahead, gives lower figures because it cannot anticipate the baby boom reaching 85.</li>
<li><b>Prevention:</b> a 10% lower falls admission rate would avoid about {f['falls_avoided_ons_10pct']:,} admissions a year
by {f['forecast_to']}.</li>
<li><b>Hidden need:</b> {f['opvi_top_quintile_rural']} of the {f['opvi_top_quintile_total']} neighbourhoods where older
residents are most vulnerable are rural. The exploratory index tracks hip fracture admissions, which it does not use.</li></ul>
<a href="outputs/dashboard.html"><img src="docs/images/dashboard_vulnerability_map.png" alt="Older People Vulnerability Index map"></a>
<h2>About the project</h2>
<p>An independent, end-to-end analytics pipeline in Python built on open data. It extracts IoD 2025, Census 2021,
ONS population estimates and projections, OHID Fingertips and ONS boundary data through public APIs. It then
quality-assures, joins, analyses and validates the data, and publishes a dashboard, briefing note, scorecard pack and
data quality report. Social care contact records are synthetic and used only to demonstrate data quality monitoring.</p>
</div></main>
<footer><div class="wrap">Contains public sector information licensed under the Open Government Licence v3.0.
Contains OS data &copy; Crown copyright and database right.</div></footer></body></html>"""


def main():
    print("Building GitHub Pages landing page")
    f = json.loads((C.OUTPUTS / "findings.json").read_text())
    (C.ROOT / "index.html").write_text(landing_page(f), encoding="utf-8")
    (C.ROOT / ".nojekyll").write_text("\n")
    print(f"  index.html (will be served at {SITE_URL})")


if __name__ == "__main__":
    main()
