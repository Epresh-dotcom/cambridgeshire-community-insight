# Cambridgeshire Community Insight

**Deprivation, ageing and adult social care demand across Cambridgeshire's 395 neighbourhoods.**

This is an independent, end-to-end analytics project built entirely on open data. It pulls public datasets through
their APIs, quality-assures and joins them, analyses them at neighbourhood level, and turns the results into a
dashboard, a briefing note, a scorecard pack and a data quality report for data owners.

> **Live site:** [epresh-dotcom.github.io/cambridgeshire-community-insight](https://epresh-dotcom.github.io/cambridgeshire-community-insight/),
> including the [interactive dashboard](https://epresh-dotcom.github.io/cambridgeshire-community-insight/outputs/dashboard.html)
> and the [briefing note (PDF)](https://epresh-dotcom.github.io/cambridgeshire-community-insight/outputs/briefing_note.pdf)

![Dashboard overview](docs/images/dashboard_overview.png)

## The question

> *Where are older residents most likely to need support, how does Cambridgeshire compare with similar councils,
> and how will demand change by 2032?*

## Key findings

| | Finding |
|---|---|
| Deprivation | **9 of the county's 10** neighbourhoods in England's most deprived 20% (IMD 2025) are in **Fenland**. Its population-weighted IMD score (26.1) is about double the county's (13.4). |
| Falls | Emergency admissions for falls in people aged 65+ are **significantly worse than England** (2,148 vs 1,958 per 100k). Cambridgeshire ranks **14 of 16** in its NHS England adult social care peer group. Hip fractures also rank 14 of 16. |
| Demand | ONS projects the 65+ population to grow by **15.9%** and the 85+ population by **39.6%** by 2032. A linear trend gives +10.5% and +10.2%. It back-tests well (3.9% average error five years ahead), but it cannot anticipate the baby-boom generation reaching 85, so it is treated as a lower estimate. |
| Falls demand | At today's rate, falls admissions would rise from 3,030 to about 3,600 a year on the ONS projection. A 10% lower admission rate would avoid about 360 a year. Admissions are a proxy for potential need, not a forecast of social care referrals. |
| Vulnerability | An exploratory **Older People Vulnerability Index** identifies 79 priority neighbourhoods: 36 in Fenland, and **29 rural**, where living alone, no car and distance from services drive the score. It tracks hip fracture admissions, an outcome it does not use (rho = 0.36). |
| Dementia | The estimated diagnosis rate (60.5%) is below England (66.3%) and the 66.7% national ambition. |

![Older People Vulnerability Index map](docs/images/dashboard_vulnerability_map.png)

## What's in the box

| Output | What it is | Audience |
|---|---|---|
| [`outputs/dashboard.html`](outputs/dashboard.html) | Interactive single-file dashboard with neighbourhood maps, scorecard, benchmarking, trends, forecasts and data quality | Officers, managers |
| [`outputs/briefing_note.md`](outputs/briefing_note.md) / `.html` | Two-page briefing with key messages, evidence, recommendations and caveats. Generated from the data. | Senior leaders, members |
| [`outputs/dashboard.pdf`](outputs/dashboard.pdf), [`briefing_note.pdf`](outputs/briefing_note.pdf), [`data_quality_report.pdf`](outputs/data_quality_report.pdf) | Print-ready PDF versions, with static maps, exported through headless Edge or Chrome (`src/export_pdf.py`) | Anyone, including offline readers |
| [`outputs/cambridgeshire_scorecard.xlsx`](outputs/cambridgeshire_scorecard.xlsx) | Formatted Excel scorecard pack with district RAG ratings, benchmarking, priority areas, forecasts and data quality | Performance team |
| [`outputs/data_quality_report.html`](outputs/data_quality_report.html) | Reconciliation of published data, plus a RAG-rated data quality scorecard for a line-of-business system broken down by team | Data owners, service managers |
| [`outputs/dq_issues_log.csv`](outputs/dq_issues_log.csv) | Record-level issues log with a suggested action for each issue (pseudonymised) | System administrators |
| [`docs/blog_post.md`](docs/blog_post.md) | Plain-English blog post on the findings | Staff, public |
| [`data/processed/cambs_insight.sqlite`](data/processed) | Star-schema database, also exported as Power BI-ready CSVs | Analysts |
| [`powerbi/`](powerbi/README.md) | Native Power BI report (`.pbix`, plus a Power BI Project in TMDL and PBIR): 5 pages, 11-table model, 29 DAX measures | BI developers, Power BI users |
| [`sql/queries.sql`](sql/queries.sql) | Example analytical SQL with window functions, CTEs and conditional aggregation | Analysts |

![Benchmarking](docs/images/dashboard_benchmarking.png)

## Analytical competencies demonstrated

| Competency | Practical application |
|---|---|
| Data integration | Combining ONS, Census, IMD and OHID datasets from five APIs in CSV, JSON and GeoJSON, joined on LSOA 2021 codes (`src/extract.py`, `src/transform.py`) |
| Statistical analysis | Descriptive statistics, Spearman correlation, confidence-interval significance testing, and sensitivity analysis of the vulnerability index |
| Forecasting | Population projections with prediction intervals, rolling back-testing against a baseline, comparison with official ONS projections, growth scenarios and falls prevention scenarios |
| Geospatial analysis | Neighbourhood-level deprivation and vulnerability mapping on LSOA boundaries, with the rural-urban classification |
| Validation | Testing the vulnerability index against independent hospital outcomes at MSOA level, benchmarked against IMD alone |
| Data quality assurance | Automated validation, reconciliation and exception reporting: 20 published-data checks, 12 line-of-business rules with RAG ratings, and a record-level issues log (`src/quality.py`) |
| Business intelligence | A native Power BI report (star-schema model, Power Query, 29 DAX measures, slicers and drill-down), an interactive HTML dashboard, a district scorecard, peer benchmarking and analytical SQL |
| Stakeholder communication | Executive briefing, evidence-based recommendations, an Excel scorecard pack and a plain-English blog post |
| Information governance | Synthetic datasets, pseudonymisation, test-range NHS numbers and disclosure controls (see [`docs/data_protection.md`](docs/data_protection.md)) |

## Data quality: an example

![Data quality report](docs/images/dq_report.png)

The line-of-business extract is **synthetic**, with known issues planted at controlled rates. The checks find all of
them, including team-specific problems (ethnicity recording in one team, missing addresses in another) that a
county-wide average would hide.

## Run it yourself

Requires Python 3.11+.

```powershell
py -m pip install -r requirements.txt
py run_all.py            # first run downloads ~35 MB of public data, then everything runs in seconds
py -m pytest -q          # unit tests for the data quality rules and forecasting
```

Then open `outputs/dashboard.html` in a browser. Use `py run_all.py --refresh` to re-download the latest data.

## Project structure

```
src/
  config.py         geographies, source URLs, indicator definitions
  extract.py        API downloads (cached)
  transform.py      cleaning, joins, vulnerability index, SQLite star schema
  synthetic_lob.py  synthetic adult social care extract with planted data quality issues
  quality.py        published-data reconciliation and line-of-business data quality monitoring
  analysis.py       scorecard, benchmarking, correlations, forecasting, findings
  reports.py        briefing note and Excel scorecard pack
  dashboard.py      interactive HTML dashboard
  run_sql.py        runs sql/queries.sql
sql/                example analytical SQL
powerbi/            Power BI report (.pbix and Power BI Project source) and its generator
tests/              pytest unit tests
docs/               methodology, data protection, blog post
outputs/            all generated outputs
```

## Methods and limitations

See [`docs/methodology.md`](docs/methodology.md). In short:

- IMD is a relative measure.
- The linear trend is indicative. The ONS 2022-based projection is the central planning figure.
- Falls admissions are a proxy for potential service need, not a forecast of adult social care referrals.
- The vulnerability index is an exploratory tool for prioritising areas, not a validated predictor of individual need.
- Associations are not causal.
- The social care contact data is entirely synthetic.

## Data sources and licensing

- English Indices of Deprivation 2025, MHCLG
- Census 2021, ONS via Nomis
- Mid-year population estimates and 2022-based subnational population projections, ONS via Nomis
- OHID Fingertips, including Local Health MSOA outcomes
- ONS Open Geography Portal

All contain public sector information licensed under the
[Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
Boundaries contain OS data © Crown copyright and database right. The basemap is © OpenStreetMap contributors © CARTO.
