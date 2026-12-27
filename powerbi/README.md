# Power BI build guide

The pipeline exports a star schema to `data/processed/powerbi/*.csv`, and the same tables are in
`data/processed/cambs_insight.sqlite`. This guide rebuilds the dashboard in Power BI Desktop.

## 1. Load the data

Choose **Get data, Text/CSV** and load every file in `data/processed/powerbi/` except `fact_lsoa_long.csv`, which is
only needed for unpivoted visuals. In Power Query:

- Set `lsoa_code`, `lad_code`, `area_code` and `indicator_id` to **Text**.
- Set `period_sort` to **Whole number**.
- Set `value`, `lci95`, `uci95` and all `pct_*` and `*_score` columns to **Decimal number**.

## 2. Model

```
dim_district (lad_code) 1 ──── * dim_lsoa (lad_code)
dim_lsoa (lsoa_code)    1 ──── 1 fact_lsoa_profile (lsoa_code)
dim_indicator (indicator_id) 1 ──── * fact_benchmark (indicator_id)
fact_population          (standalone: filter on area_code / age_group)
```

- Mark the relationships as single direction, from dimension to fact.
- Hide the key columns on the fact tables.
- Set `dim_lsoa[lat]` and `dim_lsoa[lon]` to the Latitude and Longitude data categories.

## 3. DAX measures

All measures are in [`measures.dax`](measures.dax). The most important ones:

```DAX
Population = SUM ( fact_lsoa_profile[census_pop_2021] )

Pop 65+ = SUM ( fact_lsoa_profile[pop_65_plus] )

% Aged 65+ = DIVIDE ( [Pop 65+], [Population] )

IMD Score (pop-weighted) =
DIVIDE (
    SUMX ( fact_lsoa_profile, fact_lsoa_profile[imd_score] * fact_lsoa_profile[census_pop_2021] ),
    [Population]
)

LSOAs in Most Deprived 20% =
CALCULATE ( COUNTROWS ( fact_lsoa_profile ), fact_lsoa_profile[nat_most_deprived_20pct] = 1 )

Cambs Latest Value =
VAR LatestPeriod =
    CALCULATE ( MAX ( fact_benchmark[period_sort] ), fact_benchmark[area_role] = "Cambridgeshire" )
RETURN
    CALCULATE (
        AVERAGE ( fact_benchmark[value] ),
        fact_benchmark[area_role] = "Cambridgeshire",
        fact_benchmark[period_sort] = LatestPeriod
    )

Rank in Peer Group =
VAR LatestPeriod = MAX ( fact_benchmark[period_sort] )
VAR Polarity = SELECTEDVALUE ( dim_indicator[polarity] )
RETURN
    RANKX (
        FILTER ( ALL ( fact_benchmark[area_name], fact_benchmark[area_role] ),
                 fact_benchmark[area_role] <> "England" ),
        CALCULATE ( AVERAGE ( fact_benchmark[value] ), fact_benchmark[period_sort] = LatestPeriod ) * Polarity,
        ,
        DESC
    )
```

## 4. Report pages

| Page | Visuals |
|---|---|
| Overview | KPI cards (Population, % Aged 65+, LSOAs in Most Deprived 20%, Falls rank), district slicer |
| Deprivation map | **Shape map** or **Azure Maps** filled map using the LSOA boundaries (convert `data/raw/lsoa2021_boundaries_cambs.geojson` to TopoJSON at [mapshaper.org](https://mapshaper.org)), coloured by `imd_decile` |
| Older people | Map coloured by `opvi_score`, plus a table of the top 20 LSOAs with conditional formatting |
| District scorecard | Matrix of district by measure, with background conditional formatting from a `vs county` measure |
| Benchmarking | Bar chart of `fact_benchmark` for the latest period, with an indicator slicer, Cambridgeshire highlighted, and an England constant line |
| Trends | Line chart of Cambridgeshire against England against the peer median, by `period` |
| Data quality | Import `outputs/dq_lob_scorecard.csv` and `outputs/dq_lob_by_team.csv` and show them as a matrix with RAG formatting |

## 5. Governance

- **Row-level security:** add a `user_district` table (`email`, `lad_code`) related to `dim_district`. Create a role
  `District Manager` with the table filter `user_district[email] = USERPRINCIPALNAME()`, so each manager only sees
  their own district's neighbourhoods.
- **Refresh:** schedule `py run_all.py --refresh` before the dataset refresh, through a gateway or a pipeline.
- **Disclosure control:** suppress any service count below 5 at LSOA level before publishing (see
  `docs/data_protection.md`).
