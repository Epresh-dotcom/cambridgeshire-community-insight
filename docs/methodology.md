# Methodology

## Geography

The analysis covers the Cambridgeshire County Council area, which is made up of five district councils: Cambridge,
East Cambridgeshire, Fenland, Huntingdonshire and South Cambridgeshire. Peterborough is a separate unitary authority
and is excluded. The building block is the **2021 Lower layer Super Output Area (LSOA)**. There are 395 LSOAs, each
with roughly 1,000-3,000 residents. All core sources are joined on LSOA 2021 codes. The only best-fit lookup (LSOA to
MSOA) is used for the external validation of the vulnerability index.

## Data sources

| Source | Content | Access |
|---|---|---|
| English Indices of Deprivation 2025 (MHCLG) | IMD and all domain and sub-domain scores, ranks and deciles; IDACI; IDAOPI; mid-2022 population denominators | File 7 CSV from GOV.UK |
| Census 2021 (ONS) | TS003 household composition, TS007A age, TS021 ethnicity, TS037 general health, TS038 disability, TS045 car availability, TS054 tenure | Nomis API |
| Mid-year population estimates (ONS) | All ages, 65+ and 85+, for 2011-2025, by district and county | Nomis API (NM_2002_1) |
| Subnational population projections, 2022-based (ONS) | All ages, 65+ and 85+, to 2047, by district and county | Nomis API (NM_2006_1) |
| OHID Local Health | MSOA-level hip fracture admissions 65+, emergency admissions and deaths (used only to validate the index) | Fingertips API |
| LSOA 2021 to MSOA 2021 lookup (ONS) | Best-fit aggregation of neighbourhoods to MSOAs | ArcGIS REST API |
| OHID Fingertips | Falls, hip fractures, social care user and carer isolation, dementia diagnosis, fuel poverty, child poverty, life expectancy and healthy life expectancy | Fingertips API |
| NHS England adult social care peer groups | Cambridgeshire's 15 comparator councils | Fingertips API |
| ONS Open Geography Portal | LSOA 2021 super-generalised boundaries with the 2021 Rural-Urban Classification | ArcGIS REST API |

## Derived measures

- **Percentages** are calculated from Census counts, using the relevant total (residents or households) as the
  denominator.
- **District and county figures** are aggregated from LSOA counts. Ratios such as the IMD score are
  population-weighted. Averaging LSOA scores without weights would be misleading.
- **Most deprived 20%** means national IMD deciles 1-2, so it is relative to all 33,755 LSOAs in England.

## Older People Vulnerability Index (OPVI)

Seven indicators, each oriented so that a higher value means more vulnerable:

| Component | Source | Rationale |
|---|---|---|
| % households with one person aged 66+ | Census TS003 | Living alone is linked to isolation and to delayed help after a fall |
| Income Deprivation Affecting Older People rate | IoD 2025 | Financial resilience |
| % in bad or very bad health | Census TS037 | Health need |
| % disabled, day-to-day activities limited a lot | Census TS038 | Care and support need |
| % households with no car or van | Census TS045 | Access to services, particularly in rural areas |
| Geographical Barriers sub-domain score | IoD 2025 | Road distance to GP, food shop, post office and school |
| % residents aged 85+ | Census TS007A | Frailty proxy |

Each component is converted to a z-score across the 395 LSOAs. The index is the mean of the z-scores (equal weights),
rescaled to 0-100. Quintile 1 is the most vulnerable 20% of LSOAs in the county.

**Sensitivity test:** the index is recalculated seven times, dropping one component each time. Rank correlation with
the full index stays between 0.96 and 0.99, and 85-94% of the top-quintile LSOAs stay the same. The priority list
therefore doesn't depend heavily on any single measure.

**External validation:** sensitivity testing shows the index is stable, not that it measures need. To test that, the
LSOA scores are averaged to MSOAs (weighted by residents aged 65+) and compared with OHID Local Health outcomes that are
not index inputs. IMD alone is used as a benchmark. Spearman correlations, with approximate 95% confidence intervals
from the Fisher transformation:

| Outcome (MSOA, indirectly standardised) | Period | Areas | Index rho (95% CI) | IMD-only rho |
|---|---|---|---|---|
| Hip fracture admissions 65+ | 2016/17-2020/21 | 73 | 0.36 (0.12 to 0.55) | 0.26 |
| Emergency admissions, all causes | 2016/17-2020/21 | 73 | 0.61 (0.43 to 0.74) | 0.67 |
| Deaths, all causes | 2019-23 | 76 | 0.58 (0.39 to 0.72) | 0.60 |

The index is moderately associated with the one older-people-specific outcome, slightly more than IMD (the difference
is within the margin of uncertainty), and performs about as well as IMD on all-age outcomes. Three of the 76 MSOAs have
2021 codes with no 2011 equivalent and are excluded from the admissions comparisons. The outcomes predate the Census and
cover larger areas, and none measures social care demand directly. The index should therefore be treated as an
**exploratory prioritisation tool for areas**, not a validated predictor of individual care needs. A stronger test would
use real adult social care contacts or Attendance Allowance claims by LSOA.

## Benchmarking

- **Comparators** are Cambridgeshire, its 15 NHS England adult social care peer councils, and England.
- **Significance:** Cambridgeshire is "Better" or "Worse" than England only when its 95% confidence interval excludes
  the England value, as in the Fingertips convention. Indicators without confidence intervals are labelled
  "not tested".
- **Rank and quartile** are calculated among the 16 councils, taking polarity into account. For example, for falls a
  lower rate is better.
- **Recent trend** is the sign of a linear slope fitted to the last five data points. Changes smaller than 0.5% of the
  mean count as "Stable".
- **Period handling:** life expectancy is published as both 1-year and 3-year figures. The 3-year figures are used, and
  an automated check confirms that no indicator mixes period types.

## Forecasting

- **Method:** ordinary least-squares linear trend fitted to ONS mid-year estimates for 2015-2025, projected to 2032,
  with 95% prediction intervals using the t-distribution.
- **Single back-test:** fit on 2011-2020, predict 2021-2025. For the county's 65+ population, MAPE was 1.1%.
- **Rolling back-test:** one good back-test proves little, so the trend is re-fitted at every start year from 2015 to
  2024, using all data up to that year, and scored 1-5 years ahead against a no-change baseline. For the county's 65+
  population, mean error was 1.2% one year ahead and 3.9% five years ahead (worst 7.0%), against 8.4% for no change.
- **Comparison with official projections:** the ONS 2022-based subnational projections are about 4.6% higher than the
  trend for people aged 65+ in 2032, and 21% higher for people aged 85+. The ONS cohort-component model ages each
  birth cohort forward, so it captures the post-war baby boom reaching 85 from about 2031. The linear trend does not,
  and it is fitted to years that include pandemic excess deaths. ONS's projection for 2025 was within 0.24% of the 2025
  estimate. **The ONS projection is therefore treated as the central planning figure and the trend as a conservative
  lower estimate.**
- **Growth scenarios:** two further scenarios compound the slowest and fastest five-year growth rates seen since 2011,
  giving four lines in all. They are labelled descriptively rather than low, central and high, because the ordering
  differs by age group.
- **Falls scenarios:** the latest crude admission rate (2024/25 admissions divided by the 65+ population) is applied to
  both the trend and ONS populations. Prevention scenarios lower the rate by 5%, 10% or 15%, phased in evenly by 2032.
- **Falls admissions are a proxy for potential service need**, not a forecast of adult social care referrals. Only a
  share of people admitted after a fall go on to need social care, and many people who need care have never been
  admitted.
- **Limitations:** the single 65+ rate ignores the shift towards the oldest ages, where falls are most common, so growth
  is probably understated. An age-specific model (65-79 and 80+) would be the next refinement.

## Quality assurance

1. **Published-data reconciliation** (`quality.py`, part A) runs 20 automated checks:
   - LSOA coverage across all sources
   - duplicate codes
   - missing values after joins
   - category totals
   - household totals across Census tables (affected by ONS cell-key perturbation)
   - IoD 2022 denominators against Census 2021 population (flags fast-growing new-build areas)
   - value ranges
   - districts summing to the county
   - data timeliness
   - peer-group completeness
2. **Line-of-business data quality** (`quality.py`, part B) checks 12 rules across the five standard data quality
   dimensions, with RAG thresholds of 98% (green) and 95% (amber).
3. **Unit tests** (`tests/`) cover NHS number Modulus 11 validation, each data quality rule, period parsing and the
   forecasting function.
4. **Reproducibility:** one command rebuilds every output from source. All figures in the briefing note are filled in
   from the data rather than typed by hand.

## Known limitations

- IMD 2025 and IMD 2019 use different LSOA geographies and methods, so changes in rank between them should be
  interpreted with care. That comparison is not attempted here.
- Census 2021 took place during the COVID-19 pandemic, which may affect the health and travel-to-work measures.
- Ecological fallacy: neighbourhood associations don't necessarily apply to individuals.
- The adult social care contact data is synthetic. Contact rates by vulnerability quintile show the method, not a
  real finding.
