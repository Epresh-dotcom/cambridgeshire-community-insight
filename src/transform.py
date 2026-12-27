"""Clean, reshape and join raw sources into analysis-ready tables and a SQLite star schema."""
import json
import re
import sqlite3

import numpy as np
import pandas as pd

import config as C

# Components of the Older People Vulnerability Index (all oriented so higher = more vulnerable)
OPVI_COMPONENTS = {
    "pct_hh_one_person_66_plus": "Older people living alone",
    "idaopi_rate": "Income deprivation affecting older people",
    "pct_bad_health": "Bad or very bad general health",
    "pct_disabled_limited_a_lot": "Day-to-day activities limited a lot",
    "pct_no_car": "Households with no car or van",
    "geog_barriers_score": "Geographical barriers to services",
    "pct_85_plus": "Residents aged 85+",
}


def _snake(text):
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


# --- IoD 2025 ---------------------------------------------------------------
def load_iod():
    raw = pd.read_csv(C.RAW / "iod2025_file7.csv")
    rename = {
        "LSOA code (2021)": "lsoa_code",
        "LSOA name (2021)": "lsoa_name",
        "Local Authority District code (2024)": "lad_code",
        "Local Authority District name (2024)": "lad_name",
        "Total population: mid 2022": "iod_pop_mid2022",
        "Dependent Children aged 0-15: mid 2022": "iod_pop_0_15_mid2022",
        "Older population aged 60 and over: mid 2022": "iod_pop_60_plus_mid2022",
    }
    short = {
        "Index of Multiple Deprivation (IMD)": "imd",
        "Income": "income",
        "Employment": "employment",
        "Education, Skills and Training": "education",
        "Health Deprivation and Disability": "health",
        "Crime": "crime",
        "Barriers to Housing and Services": "barriers",
        "Living Environment": "living_env",
        "Income Deprivation Affecting Children Index (IDACI)": "idaci",
        "Income Deprivation Affecting Older People (IDAOPI)": "idaopi",
        "Geographical Barriers Sub-domain": "geog_barriers",
    }
    for col in raw.columns:
        for prefix, key in short.items():
            if col.startswith(prefix + " "):
                rest = col[len(prefix) + 1:]
                if rest.startswith("Score (rate)"):
                    rename[col] = f"{key}_rate"
                elif rest.startswith("Score"):
                    rename[col] = f"{key}_score"
                elif rest.startswith("Rank"):
                    rename[col] = f"{key}_rank"
                elif rest.startswith("Decile"):
                    rename[col] = f"{key}_decile"
    df = raw[list(rename)].rename(columns=rename)
    df["lsoa_code"] = df["lsoa_code"].str.strip()
    return df


# --- Census 2021 ------------------------------------------------------------
def _census(name):
    df = pd.read_csv(C.RAW / f"census_{name}.csv")
    wide = df.pivot_table(index="GEOGRAPHY_CODE", columns="CATEGORY", values="OBS_VALUE", aggfunc="sum")
    wide.index.name = "lsoa_code"
    return wide


def _pct(num, den):
    return (100 * num / den.replace(0, np.nan)).round(2)


def load_census():
    age = _census("ts007a_age")
    hh = _census("ts003_household_composition")
    eth = _census("ts021_ethnicity")
    health = _census("ts037_general_health")
    dis = _census("ts038_disability")
    car = _census("ts045_car_availability")
    ten = _census("ts054_tenure")

    out = pd.DataFrame(index=age.index)
    out["census_pop_2021"] = age["Total"]
    bands_65 = ["Aged 65 to 69 years", "Aged 70 to 74 years", "Aged 75 to 79 years",
                "Aged 80 to 84 years", "Aged 85 years and over"]
    out["pop_65_plus"] = age[bands_65].sum(axis=1)
    out["pop_85_plus"] = age["Aged 85 years and over"]
    out["pop_0_14"] = age[["Aged 4 years and under", "Aged 5 to 9 years", "Aged 10 to 14 years"]].sum(axis=1)
    out["pct_65_plus"] = _pct(out["pop_65_plus"], out["census_pop_2021"])
    out["pct_85_plus"] = _pct(out["pop_85_plus"], out["census_pop_2021"])

    out["households"] = hh["Total: All households"]
    out["hh_one_person_66_plus"] = hh["One-person household: Aged 66 years and over"]
    out["pct_hh_one_person_66_plus"] = _pct(out["hh_one_person_66_plus"], out["households"])
    out["pct_hh_lone_parent_dep_children"] = _pct(
        hh["Single family household: Lone parent family: With dependent children"], out["households"])

    out["pct_ethnic_minority"] = _pct(
        eth["Total: All usual residents"] - eth["White: English, Welsh, Scottish, Northern Irish or British"],
        eth["Total: All usual residents"])

    out["pct_bad_health"] = _pct(health["Bad health"] + health["Very bad health"], health["Total: All usual residents"])
    out["pct_disabled"] = _pct(dis["Disabled under the Equality Act"], dis["Total: All usual residents"])
    out["pct_disabled_limited_a_lot"] = _pct(
        dis["Disabled under the Equality Act: Day-to-day activities limited a lot"], dis["Total: All usual residents"])

    out["hh_no_car"] = car["No cars or vans in household"]
    out["pct_no_car"] = _pct(out["hh_no_car"], car["Total: All households"])

    out["pct_owned"] = _pct(ten["Owned"], ten["Total: All households"])
    out["pct_social_rented"] = _pct(ten["Social rented"], ten["Total: All households"])
    out["pct_private_rented"] = _pct(ten["Private rented"], ten["Total: All households"])
    return out.reset_index()


# --- Boundaries --------------------------------------------------------------
def load_boundary_attributes():
    gj = json.loads((C.RAW / "lsoa2021_boundaries_cambs.geojson").read_text())
    rows = [f["properties"] for f in gj["features"]]
    df = pd.DataFrame(rows).rename(columns={
        "LSOA21CD": "lsoa_code", "RUC21CD": "ruc_code", "RUC21NM": "ruc_name",
        "Urban_rura": "urban_rural", "LAT": "lat", "LONG": "lon", "Shape__Area": "area_m2"})
    df["area_km2"] = (df["area_m2"] / 1e6).round(3)
    return df[["lsoa_code", "ruc_code", "ruc_name", "urban_rural", "lat", "lon", "area_km2"]]


# --- Derived index -----------------------------------------------------------
def add_opvi(df):
    z = pd.DataFrame({c: (df[c] - df[c].mean()) / df[c].std(ddof=0) for c in OPVI_COMPONENTS})
    raw = z.mean(axis=1)
    df["opvi_score"] = (100 * (raw - raw.min()) / (raw.max() - raw.min())).round(1)
    df["opvi_rank"] = df["opvi_score"].rank(ascending=False, method="min").astype(int)
    # Quintile 1 = most vulnerable 20% of Cambridgeshire LSOAs
    df["opvi_quintile"] = pd.qcut(df["opvi_score"].rank(method="first", ascending=False), 5, labels=[1, 2, 3, 4, 5]).astype(int)
    return df


def build_lsoa_profile():
    iod = load_iod()
    iod = iod[iod["lad_code"].isin(C.DISTRICTS)].copy()
    census = load_census()
    geo = load_boundary_attributes()
    df = iod.merge(census, on="lsoa_code", how="left", validate="1:1")
    df = df.merge(geo, on="lsoa_code", how="left", validate="1:1")
    df["pop_density_per_km2"] = (df["census_pop_2021"] / df["area_km2"]).round(0)
    df["nat_most_deprived_20pct"] = df["imd_decile"] <= 2
    return add_opvi(df)


# --- District summary --------------------------------------------------------
def _weighted(df, col, w="census_pop_2021"):
    return (df[col] * df[w]).sum() / df[w].sum()


def summarise(df, label_code, label_name):
    hh = df["households"].sum()
    pop = df["census_pop_2021"].sum()
    return {
        "area_code": label_code,
        "area_name": label_name,
        "lsoas": len(df),
        "population_2021": int(pop),
        "pop_65_plus": int(df["pop_65_plus"].sum()),
        "pct_65_plus": round(100 * df["pop_65_plus"].sum() / pop, 1),
        "pct_85_plus": round(100 * df["pop_85_plus"].sum() / pop, 1),
        "imd_score_popweighted": round(_weighted(df, "imd_score"), 1),
        "lsoas_nat_most_deprived_20pct": int(df["nat_most_deprived_20pct"].sum()),
        "pct_pop_nat_most_deprived_20pct": round(100 * df.loc[df["nat_most_deprived_20pct"], "census_pop_2021"].sum() / pop, 1),
        "idaopi_rate_popweighted": round(100 * _weighted(df, "idaopi_rate", "iod_pop_60_plus_mid2022"), 1),
        "idaci_rate_popweighted": round(100 * _weighted(df, "idaci_rate", "iod_pop_0_15_mid2022"), 1),
        "pct_hh_one_person_66_plus": round(100 * df["hh_one_person_66_plus"].sum() / hh, 1),
        "pct_no_car": round(100 * df["hh_no_car"].sum() / hh, 1),
        "pct_bad_health": round(_weighted(df, "pct_bad_health"), 1),
        "pct_disabled": round(_weighted(df, "pct_disabled"), 1),
        "pct_ethnic_minority": round(_weighted(df, "pct_ethnic_minority"), 1),
        "pct_pop_rural": round(100 * df.loc[df["urban_rural"] == "Rural", "census_pop_2021"].sum() / pop, 1),
        "lsoas_opvi_top_quintile": int((df["opvi_quintile"] == 1).sum()),
    }


def build_district_summary(lsoa):
    rows = [summarise(g, code, C.DISTRICTS[code]["name"]) for code, g in lsoa.groupby("lad_code")]
    rows.append(summarise(lsoa, C.COUNTY_CODE, C.COUNTY_NAME))
    return pd.DataFrame(rows)


# --- Population estimates ----------------------------------------------------
def build_population():
    df = pd.read_csv(C.RAW / "ons_mid_year_estimates.csv")
    df = df.rename(columns={"DATE_NAME": "year", "GEOGRAPHY_CODE": "area_code", "GEOGRAPHY_NAME": "area_name",
                            "C_AGE_NAME": "age_group", "OBS_VALUE": "population"})
    df["age_group"] = df["age_group"].replace({"All Ages": "All ages"})
    df["area_name"] = df["area_name"].replace({"Cambridgeshire": C.COUNTY_NAME})
    return df[["area_code", "area_name", "year", "age_group", "population"]].sort_values(["area_code", "age_group", "year"])


def build_projections():
    df = pd.read_csv(C.RAW / "ons_snpp_2022.csv")
    df = df.rename(columns={"PROJECTED_YEAR_NAME": "year", "GEOGRAPHY_CODE": "area_code", "GEOGRAPHY_NAME": "area_name",
                            "C_AGE_NAME": "age_group", "OBS_VALUE": "population"})
    df["age_group"] = df["age_group"].replace({"All Ages": "All ages"})
    return df[["area_code", "area_name", "year", "age_group", "population"]].sort_values(["area_code", "age_group", "year"])


# --- Fingertips benchmarking -------------------------------------------------
def build_benchmarks():
    raw = pd.read_csv(C.RAW / "fingertips_indicators.csv", low_memory=False)
    peers = pd.read_csv(C.RAW / "asc_peer_group.csv")
    keep_areas = set(peers["Code"]) | {C.COUNTY_CODE, "E92000001"}
    frames = []
    for ind_id, spec in C.FT_INDICATORS.items():
        sub = raw[(raw["Indicator ID"] == ind_id) & (raw["Sex"] == spec["sex"]) & (raw["Age"] == spec["age"])
                  & raw["Category Type"].isna() & raw["Area Code"].isin(keep_areas)].copy()
        if "range" in spec:
            sub = sub[sub["Time period range"] == spec["range"]]
        sub["indicator_short"] = spec["short"]
        sub["polarity"] = spec["polarity"]
        frames.append(sub)
    df = pd.concat(frames, ignore_index=True)
    df = df.rename(columns={"Indicator ID": "indicator_id", "Indicator Name": "indicator_name", "Area Code": "area_code",
                            "Area Name": "area_name", "Time period": "period", "Time period Sortable": "period_sort",
                            "Value": "value", "Lower CI 95.0 limit": "lci95", "Upper CI 95.0 limit": "uci95",
                            "Count": "count", "Denominator": "denominator", "Value note": "value_note"})
    df["area_role"] = np.where(df["area_code"] == C.COUNTY_CODE, "Cambridgeshire",
                               np.where(df["area_code"] == "E92000001", "England", "Peer"))
    cols = ["indicator_id", "indicator_short", "indicator_name", "polarity", "area_code", "area_name", "area_role",
            "period", "period_sort", "value", "lci95", "uci95", "count", "denominator", "value_note"]
    return df[cols].drop_duplicates().sort_values(["indicator_id", "area_code", "period_sort"])


# --- Persist -----------------------------------------------------------------
def write_sqlite(tables):
    with sqlite3.connect(C.DB_PATH) as con:
        for name, df in tables.items():
            df.to_sql(name, con, if_exists="replace", index=False)


def build_star_schema(lsoa, districts, population, benchmarks):
    dim_district = districts[["area_code", "area_name"]].rename(columns={"area_code": "lad_code", "area_name": "lad_name"})
    dim_lsoa = lsoa[["lsoa_code", "lsoa_name", "lad_code", "ruc_code", "ruc_name", "urban_rural", "lat", "lon", "area_km2"]]
    measure_cols = [c for c in lsoa.columns if c not in dim_lsoa.columns and c != "lad_name"]
    fact_lsoa = lsoa[["lsoa_code", *measure_cols]].copy()
    fact_lsoa["nat_most_deprived_20pct"] = fact_lsoa["nat_most_deprived_20pct"].astype(int)
    fact_lsoa_long = fact_lsoa.melt(id_vars="lsoa_code", var_name="measure", value_name="value")
    dim_indicator = benchmarks[["indicator_id", "indicator_short", "indicator_name", "polarity"]].drop_duplicates()
    fact_benchmark = benchmarks.drop(columns=["indicator_short", "indicator_name", "polarity"])
    return {
        "dim_district": dim_district,
        "dim_lsoa": dim_lsoa,
        "dim_indicator": dim_indicator,
        "fact_lsoa_profile": fact_lsoa,
        "fact_lsoa_long": fact_lsoa_long,
        "fact_population": population,
        "fact_benchmark": fact_benchmark,
        "district_summary": districts,
    }


def main():
    print("Transforming data")
    lsoa = build_lsoa_profile()
    districts = build_district_summary(lsoa)
    population = build_population()
    benchmarks = build_benchmarks()

    lsoa.to_csv(C.PROCESSED / "lsoa_profile.csv", index=False)
    districts.to_csv(C.PROCESSED / "district_summary.csv", index=False)
    population.to_csv(C.PROCESSED / "population_estimates.csv", index=False)
    build_projections().to_csv(C.PROCESSED / "ons_projections.csv", index=False)
    benchmarks.to_csv(C.PROCESSED / "benchmarks.csv", index=False)

    star = build_star_schema(lsoa, districts, population, benchmarks)
    powerbi_dir = C.PROCESSED / "powerbi"
    powerbi_dir.mkdir(exist_ok=True)
    for name, df in star.items():
        df.to_csv(powerbi_dir / f"{name}.csv", index=False)
    write_sqlite(star)
    print(f"  {len(lsoa)} LSOAs, {len(benchmarks):,} benchmark rows; SQLite -> {C.DB_PATH.name}")
    return lsoa, districts, population, benchmarks


if __name__ == "__main__":
    main()
