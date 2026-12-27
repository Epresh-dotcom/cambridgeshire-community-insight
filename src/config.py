"""Central configuration: geographies, source URLs and indicator definitions."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
OUTPUTS = ROOT / "outputs"
DB_PATH = PROCESSED / "cambs_insight.sqlite"

for _p in (RAW, PROCESSED, OUTPUTS):
    _p.mkdir(parents=True, exist_ok=True)

COUNTY_CODE = "E10000003"
COUNTY_NAME = "Cambridgeshire"

# Cambridgeshire County Council area = five district councils (Peterborough is a separate unitary).
DISTRICTS = {
    "E07000008": {"name": "Cambridge", "nomis_id": 645922960},
    "E07000009": {"name": "East Cambridgeshire", "nomis_id": 645922961},
    "E07000010": {"name": "Fenland", "nomis_id": 645922962},
    "E07000011": {"name": "Huntingdonshire", "nomis_id": 645922963},
    "E07000012": {"name": "South Cambridgeshire", "nomis_id": 645922964},
}

# --- Source URLs -------------------------------------------------------------
IOD2025_FILE7 = (
    "https://assets.publishing.service.gov.uk/media/691ded56d140bbbaa59a2a7d/"
    "File_7_IoD2025_All_Ranks_Scores_Deciles_Population_Denominators.csv"
)
NOMIS_API = "https://www.nomisweb.co.uk/api/v01/dataset"
LSOA_BOUNDARIES = (
    "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
    "LSOA_2021_EW_BSC_V4_RUC/FeatureServer/0/query"
)
FINGERTIPS_API = "https://fingertips.phe.org.uk/api"

# Census 2021 topic summaries (Nomis dataset id -> short name)
CENSUS_TABLES = {
    "NM_2020_1": "ts007a_age",
    "NM_2023_1": "ts003_household_composition",
    "NM_2041_1": "ts021_ethnicity",
    "NM_2055_1": "ts037_general_health",
    "NM_2056_1": "ts038_disability",
    "NM_2063_1": "ts045_car_availability",
    "NM_2072_1": "ts054_tenure",
}

# ONS mid-year population estimates (Nomis NM_2002_1): all ages, 65+, 85+
POP_ESTIMATES_DATASET = "NM_2002_1"
POP_AGE_CODES = {200: "All ages", 209: "Aged 65+", 210: "Aged 85+"}
POP_YEARS = list(range(2011, 2026))

# ONS 2022-based subnational population projections (Nomis NM_2006_1), the official comparator for the forecasts
SNPP_DATASET = "NM_2006_1"
SNPP_BASE_YEAR = 2022

# LSOA 2021 -> MSOA 2021 lookup, used to validate the vulnerability index against MSOA-level health outcomes
LSOA_MSOA_LOOKUP = (
    "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
    "OA21_LAD22_LSOA21_MSOA21_LEP22_EN_LU_V2/FeatureServer/0/query"
)

# --- Benchmarking (OHID Fingertips) -----------------------------------------
FT_AREA_TYPE = 502          # Upper tier local authorities (post April 2023)
FT_PARENT_ENGLAND = 15
FT_PEER_GROUP_TYPE = 15     # NHS England adult social care LA peer groups

# polarity: +1 = higher is better, -1 = lower is better
FT_INDICATORS = {
    22401: {"short": "Falls admissions 65+ (per 100k)", "sex": "Persons", "age": "65+ yrs", "polarity": -1},
    41401: {"short": "Hip fractures 65+ (per 100k)", "sex": "Persons", "age": "65+ yrs", "polarity": -1},
    90280: {"short": "ASC users with as much social contact as they like (%)", "sex": "Persons", "age": "18+ yrs", "polarity": 1},
    90638: {"short": "Carers with as much social contact as they like (%)", "sex": "Persons", "age": "18+ yrs", "polarity": 1},
    92949: {"short": "Dementia diagnosis rate 65+ (%)", "sex": "Persons", "age": "65+ yrs", "polarity": 1},
    93759: {"short": "Households in fuel poverty (%)", "sex": "Not applicable", "age": "Not applicable", "polarity": -1},
    93701: {"short": "Children in absolute low income families (%)", "sex": "Persons", "age": "<16 yrs", "polarity": -1},
    90366: {"short": "Life expectancy at birth - female (yrs)", "sex": "Female", "age": "All ages", "polarity": 1, "range": "3y"},
    90362: {"short": "Healthy life expectancy - female (yrs)", "sex": "Female", "age": "All ages", "polarity": 1},
}

# Independent outcomes for validating the vulnerability index (Fingertips Local Health profile, MSOA 2011 = area type 3).
# None of these are index components. Ratios are indirectly standardised, so 100 = the England level for the age mix.
FT_MSOA_AREA_TYPE = 3
FT_MSOA_PARENT = 501        # Districts & UAs (from April 2023)
FT_VALIDATION_INDICATORS = {
    93241: "Hip fracture admissions 65+ (SAR)",
    93227: "Emergency admissions, all causes (SAR)",
    93250: "Deaths, all causes (SMR)",
}

FORECAST_TO = 2032
# Falls prevention scenarios: reduction in the 65+ admission rate, phased in evenly by FORECAST_TO
FALLS_PREVENTION_SCENARIOS = {"No change in rate": 0.0, "5% lower rate": 0.05, "10% lower rate": 0.10,
                              "15% lower rate": 0.15}
RANDOM_SEED = 2026
