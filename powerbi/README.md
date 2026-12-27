# Power BI dashboard

A native Power BI report built on the same processed data as the HTML dashboard. It's stored as a
[Power BI Project](https://learn.microsoft.com/power-bi/developer/projects/projects-overview) (PBIP): the semantic model
is in TMDL and the report is in PBIR, so every table, relationship, measure and visual is readable plain text that can
be reviewed and version-controlled. `build_pbip.py` generates the whole project from code.

| File | What it is |
|---|---|
| `CambridgeshireInsight.pbix` | Single-file report with the data embedded. Opens in Power BI Desktop with no setup |
| `CambridgeshireInsight.pbip` | Power BI Project. Open this to inspect or edit the model and report as source |
| `CambridgeshireInsight.SemanticModel/` | TMDL model: 11 tables, 3 relationships, 29 DAX measures, Power Query (M) for each table |
| `CambridgeshireInsight.Report/` | PBIR report: 5 pages, 30 visuals, custom theme |
| `measures.dax` | Every DAX measure in one file, generated from the model definition |
| `build_pbip.py` | Generator for the project above |

## Open it

- **Quickest:** open `CambridgeshireInsight.pbix` in [Power BI Desktop](https://aka.ms/pbidesktop) (free, Windows).
- **From source:** run `py run_all.py`, then `py powerbi/build_pbip.py`, which points the `ProjectFolder` parameter at
  your copy of the repository. Open `CambridgeshireInsight.pbip` and select **Refresh**.

## Report pages

| Page | What it shows |
|---|---|
| Overview | Residents, share aged 65+, LSOAs in England's most deprived 20%, LSOAs in the county's most vulnerable 20%; population-weighted IMD score and vulnerable neighbourhoods by district. District slicer |
| Neighbourhoods | LSOA centroid map coloured by vulnerability quintile; priority table of neighbourhoods ranked by the Older People Vulnerability Index (OPVI); validation of the index against independent outcomes. District and urban/rural slicers |
| Benchmarking | Indicator slicer driving a latest-value bar chart across Cambridgeshire, the 15 other councils in its adult social care peer group, and England, and a trend line chart against England and the peer median; summary table of every indicator with period, peer rank and significance against England |
| Forecast and demand | Population to 2032 under four scenarios (ONS 2022-based projection, linear trend, slowest and fastest 5-year growth since 2011); actual falls admissions 65+; projected admissions under 0%, 5%, 10% and 15% prevention scenarios on either population basis |
| Data quality | Records checked, % passing each of 12 rules, and a rule-by-team matrix that shows problems hidden by the county average |

## Model

```
dim_district (lad_code)      1 ──── * dim_lsoa (lad_code)
dim_lsoa (lsoa_code)         1 ──── 1 fact_lsoa_profile (lsoa_code)
dim_indicator (indicator_id) 1 ──── * fact_benchmark (indicator_id)
population_scenarios, falls_scenarios, falls_history, dq_rules, dq_by_team, index_validation (standalone)
```

Relationships filter one way, from dimension to fact. Power Query removes the county row from `dim_district`, adds a
readable `opvi_band` label, keeps only actual (not projected) falls history and unpivots the team-level data quality
table. `fact_benchmark[period]` sorts by `period_sort`, so financial years and rolling periods appear in time order.

## Key measures

The benchmarking measures find the latest period for each indicator, then compare Cambridgeshire with England and its
peers in that period:

```DAX
Latest Period =
CALCULATE (
    MAX ( fact_benchmark[period_sort] ),
    REMOVEFILTERS ( fact_benchmark[area_name], fact_benchmark[area_code], fact_benchmark[period], fact_benchmark[period_sort] ),
    fact_benchmark[area_role] = "Cambridgeshire"
)

Rank in Peer Group =
VAR P = [Latest Period]
VAR Pol = SELECTEDVALUE ( dim_indicator[polarity] )
VAR Mine = [Cambs Latest Value]
VAR Areas = CALCULATETABLE ( VALUES ( fact_benchmark[area_code] ), fact_benchmark[area_role] <> "England", fact_benchmark[period_sort] = P )
VAR Better = COUNTROWS ( FILTER ( Areas,
    CALCULATE ( AVERAGE ( fact_benchmark[value] ), fact_benchmark[period_sort] = P ) * Pol > Mine * Pol ) )
RETURN IF ( NOT ISBLANK ( Mine ), FORMAT ( Better + 1, "0" ) & " of " & FORMAT ( COUNTROWS ( Areas ), "0" ) )
```

`Latest Period` removes only the area and period filters. Clearing the whole table with `ALLEXCEPT` would also clear
the filter from `dim_indicator`, because the fact table's expanded table includes the dimension, and every indicator
would then pick up the most recent period of any indicator. `Pol` (polarity) flips the comparison so that rank 1 is
always the best performer, whether a high or a low value is better.

## Checks

- Every generated file validates against Microsoft's published PBIP JSON schemas.
- Measures were queried with DAX against the model in Power BI Desktop and match the Python pipeline: 678,845
  residents, 18.6% aged 65+, 10 LSOAs in England's most deprived 20%, 79 in the county's most vulnerable 20%,
  Fenland's population-weighted IMD score of 26.1, falls admissions 65+ ranked 14 of 16 and significantly worse than
  England, and 160,108 residents aged 65+ in 2032 under the ONS projection.

## Governance

- **Row-level security:** add a `user_district` table (`email`, `lad_code`) related to `dim_district`. Create a role
  `District Manager` with the table filter `user_district[email] = USERPRINCIPALNAME()`, so each manager only sees
  their own district's neighbourhoods.
- **Refresh:** schedule `py run_all.py --refresh` before the dataset refresh, through a gateway or a pipeline.
- **Disclosure control:** suppress any service count below 5 at LSOA level before publishing (see
  `docs/data_protection.md`).

## Limitations

- The neighbourhood map plots LSOA centroids on a scatter chart, so it works offline and without map visuals being
  enabled by an administrator. A filled map would need the boundaries in `data/raw/lsoa2021_boundaries_cambs.geojson`
  converted to TopoJSON for the Shape map visual, or Azure Maps.
- The data quality pages use a synthetic line-of-business extract, as described in the main README.
