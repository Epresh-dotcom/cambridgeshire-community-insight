"""Data quality assurance.

Part A - reconciliation checks on the public datasets used in the analysis (run before publishing).
Part B - data quality monitoring of a line-of-business extract (synthetic adult social care contacts),
         producing a RAG-rated scorecard, a team breakdown and a record-level issues log for data owners.
"""
import json
import re
from datetime import date

import numpy as np
import pandas as pd

import config as C
from synthetic_lob import EXTRACT_DATE, OUTCOMES, PERIOD_START, nhs_check_digit

LSOA_PATTERN = re.compile(r"^E01\d{6}$")
RAG_GREEN, RAG_AMBER = 98.0, 95.0


def period_end_year(period):
    """'2024/25' -> 2025, '2022 - 24' -> 2024, '2026' -> 2026."""
    parts = re.findall(r"\d+", str(period))
    start = int(parts[0])
    if len(parts) == 1:
        return start
    end = parts[-1]
    return int(str(start)[: 4 - len(end)] + end)


def rag(pct):
    return "Green" if pct >= RAG_GREEN else "Amber" if pct >= RAG_AMBER else "Red"


# --- Part A: public data reconciliation -------------------------------------
def public_data_checks(lsoa, population, benchmarks):
    checks = []

    def add(dataset, check, passed, detail):
        checks.append({"dataset": dataset, "check": check, "status": "Pass" if passed else "Review", "detail": detail})

    iod = pd.read_csv(C.RAW / "iod2025_file7.csv", usecols=["LSOA code (2021)", "Local Authority District code (2024)"])
    iod_codes = set(iod.loc[iod["Local Authority District code (2024)"].isin(C.DISTRICTS), "LSOA code (2021)"])
    geo_codes = {f["properties"]["LSOA21CD"] for f in json.loads((C.RAW / "lsoa2021_boundaries_cambs.geojson").read_text())["features"]}
    add("IoD 2025 / Boundaries", "Same set of LSOAs in deprivation file and boundary file",
        iod_codes == geo_codes, f"IoD: {len(iod_codes)}, boundaries: {len(geo_codes)}, mismatched: {len(iod_codes ^ geo_codes)}")

    for name in C.CENSUS_TABLES.values():
        census = pd.read_csv(C.RAW / f"census_{name}.csv")
        codes = set(census["GEOGRAPHY_CODE"])
        add(f"Census {name.split('_')[0].upper()}", "LSOA coverage matches IoD 2025",
            codes == iod_codes, f"{len(codes)} LSOAs, {len(codes ^ iod_codes)} mismatched")

    add("LSOA profile", "No duplicate LSOA codes", lsoa["lsoa_code"].is_unique, f"{lsoa['lsoa_code'].duplicated().sum()} duplicates")
    nulls = int(lsoa.isna().sum().sum())
    add("LSOA profile", "No missing values after joins", nulls == 0, f"{nulls} missing cells")

    health = pd.read_csv(C.RAW / "census_ts037_general_health.csv").pivot_table(
        index="GEOGRAPHY_CODE", columns="CATEGORY", values="OBS_VALUE")
    parts = health.drop(columns="Total: All usual residents").sum(axis=1)
    diff = (parts - health["Total: All usual residents"]).abs()
    add("Census TS037", "Health categories sum to table total", (diff == 0).all(), f"max difference {int(diff.max())}")

    hh_tables = {n: pd.read_csv(C.RAW / f"census_{n}.csv").query("CATEGORY == 'Total: All households'")
                 .set_index("GEOGRAPHY_CODE")["OBS_VALUE"] for n in
                 ("ts003_household_composition", "ts045_car_availability", "ts054_tenure")}
    hh = pd.DataFrame(hh_tables)
    spread = hh.max(axis=1) - hh.min(axis=1)
    add("Census households", "Household totals consistent across TS003/TS045/TS054", spread.max() <= 5,
        f"{int((spread > 0).sum())} LSOAs differ (max {int(spread.max())}); expected small differences from ONS cell-key perturbation")

    pop_diff = 100 * (lsoa["iod_pop_mid2022"] - lsoa["census_pop_2021"]) / lsoa["census_pop_2021"]
    big = lsoa.loc[pop_diff.abs() > 10, "lsoa_name"].tolist()
    add("IoD vs Census", "Mid-2022 IoD denominators within 10% of Census 2021 population", len(big) <= 5,
        f"{len(big)} LSOAs differ by >10% (largest {pop_diff.abs().max():.0f}%): {', '.join(big[:6])}{'...' if len(big) > 6 else ''}")

    pct_cols = [c for c in lsoa.columns if c.startswith("pct_")]
    out_of_range = int(((lsoa[pct_cols] < 0) | (lsoa[pct_cols] > 100)).sum().sum())
    add("LSOA profile", "All percentages within 0-100", out_of_range == 0, f"{out_of_range} out-of-range values")
    deciles = lsoa.filter(like="_decile")
    add("LSOA profile", "All deciles within 1-10", deciles.isin(range(1, 11)).all().all(), f"{deciles.shape[1]} decile columns checked")

    p = population.pivot_table(index=["year", "age_group"], columns="area_code", values="population")
    recon = (p[list(C.DISTRICTS)].sum(axis=1) - p[C.COUNTY_CODE]).abs()
    add("ONS mid-year estimates", "Districts sum to county total (all years and age groups)", (recon == 0).all(),
        f"max difference {int(recon.max())}")

    cambs = benchmarks[benchmarks["area_role"] == "Cambridgeshire"]
    latest = cambs.loc[cambs.groupby("indicator_short")["period_sort"].idxmax()].set_index("indicator_short")["period"]
    missing = set(b["short"] for b in C.FT_INDICATORS.values()) - set(latest.index)
    add("Fingertips", "Cambridgeshire has a value for every benchmark indicator", not missing, f"missing: {sorted(missing) or 'none'}")
    stale = [k for k, v in latest.items() if period_end_year(v) < date.today().year - 3]
    add("Fingertips", "Latest data no more than 3 years old", not stale, f"stale indicators: {stale or 'none'}")

    raw = pd.read_csv(C.RAW / "fingertips_indicators.csv", low_memory=False,
                      usecols=["Indicator ID", "Area Code", "Time period range", "Category Type"])
    raw = raw[raw["Category Type"].isna() & (raw["Area Code"] == C.COUNTY_CODE)]
    mixed = raw.groupby("Indicator ID")["Time period range"].nunique()
    mixed = [C.FT_INDICATORS[i]["short"] for i in mixed[mixed > 1].index]
    handled = all("range" in C.FT_INDICATORS[i] for i, v in C.FT_INDICATORS.items() if v["short"] in mixed)
    add("Fingertips", "Indicators with mixed 1-year/3-year periods are filtered to one period type", handled,
        f"mixed-period indicators: {mixed or 'none'}")

    peers = pd.read_csv(C.RAW / "asc_peer_group.csv")
    found = set(benchmarks["area_code"])
    absent = peers.loc[~peers["Code"].isin(found), "Name"].tolist()
    add("Fingertips", "All peer-group authorities present in indicator data", not absent, f"absent: {absent or 'none'}")
    return pd.DataFrame(checks)


# --- Part B: line-of-business data quality monitoring -----------------------
def valid_nhs(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{10}", value):
        return False
    check = nhs_check_digit(value[:9])
    return check != 10 and check == int(value[9])


def lob_rules(df, valid_lsoas):
    """Return a boolean frame: True where a record FAILS a rule."""
    dob = pd.to_datetime(df["date_of_birth"], errors="coerce")
    contact = pd.to_datetime(df["contact_date"], errors="coerce")
    recorded = pd.to_datetime(df["recorded_date"], errors="coerce")
    age = (contact - dob).dt.days / 365.25
    lsoa_to_lad = valid_lsoas
    team_lad = {f"{d['name']} Locality Team": code for code, d in C.DISTRICTS.items()}
    expected_lad = df["lsoa_code"].map(lsoa_to_lad)

    rules = {
        ("Completeness", "nhs_number", "NHS number recorded"): df["nhs_number"].isna(),
        ("Completeness", "ethnicity", "Ethnicity recorded"): df["ethnicity"].isna(),
        ("Completeness", "lsoa_code", "Home LSOA recorded"): df["lsoa_code"].isna(),
        ("Validity", "nhs_number", "NHS number passes Modulus 11 check"): df["nhs_number"].notna() & ~df["nhs_number"].map(valid_nhs),
        ("Validity", "lsoa_code", "LSOA code is a valid Cambridgeshire LSOA"): df["lsoa_code"].notna() & expected_lad.isna(),
        ("Validity", "outcome", "Outcome is from the approved list"): ~df["outcome"].isin(OUTCOMES),
        ("Validity", "date_of_birth", "Age at contact between 18 and 110"): ~age.between(18, 110),
        ("Validity", "contact_date", "Contact date not after extract date"): contact > pd.Timestamp(EXTRACT_DATE),
        ("Validity", "contact_date", "Contact date within reporting year"): contact < pd.Timestamp(PERIOD_START),
        ("Consistency", "team", "Team matches district of home LSOA"): expected_lad.notna() & (df["team"].map(team_lad) != expected_lad),
        ("Timeliness", "recorded_date", "Recorded within 30 days of contact"): (recorded - contact).dt.days > 30,
        ("Uniqueness", "contact_id", "No duplicate contact records"): df.duplicated(keep="first"),
    }
    out = pd.DataFrame(rules)
    out.columns = pd.MultiIndex.from_tuples(out.columns, names=["dimension", "field", "rule"])
    return out


def lob_quality(lob, lsoa):
    valid_lsoas = lsoa.set_index("lsoa_code")["lad_code"].to_dict()
    fails = lob_rules(lob, valid_lsoas)
    n = len(lob)

    summary = pd.DataFrame({
        "records_failing": fails.sum(),
        "pct_passing": (100 * (1 - fails.mean())).round(2),
    }).reset_index()
    summary["rag"] = summary["pct_passing"].map(rag)
    summary["records_checked"] = n

    teams = lob["team"]
    by_team = (100 * (1 - fails.groupby(teams).mean())).round(1).T.reset_index()
    by_team.columns.name = None

    issues = []
    for (dimension, field, rule) in fails.columns:
        mask = fails[(dimension, field, rule)]
        sub = lob.loc[mask, ["contact_id", "person_id", "team"]].copy()
        sub["value_found"] = lob.loc[mask, field].fillna("").astype(str)
        if field == "nhs_number":
            sub["value_found"] = sub["value_found"].str.replace(r"\d(?=\d{3})", "*", regex=True)
        sub.insert(3, "dimension", dimension)
        sub.insert(4, "field", field)
        sub.insert(5, "rule", rule)
        issues.append(sub)
    issues = pd.concat(issues, ignore_index=True)
    issues["suggested_action"] = issues["rule"].map({
        "NHS number recorded": "Trace NHS number via PDS (Personal Demographics Service)",
        "Ethnicity recorded": "Ask person at next contact; record 'Not stated' if declined",
        "Home LSOA recorded": "Confirm address and re-run geocoding",
        "NHS number passes Modulus 11 check": "Re-verify NHS number - likely keying error",
        "LSOA code is a valid Cambridgeshire LSOA": "Check address/geocode; out-of-county or mistyped code",
        "Outcome is from the approved list": "Update outcome to an approved value",
        "Age at contact between 18 and 110": "Check date of birth against source record",
        "Contact date not after extract date": "Correct contact date (future-dated)",
        "Contact date within reporting year": "Correct contact date",
        "Team matches district of home LSOA": "Confirm allocated team or address",
        "Recorded within 30 days of contact": "Remind team of recording timescales",
        "No duplicate contact records": "Merge/delete duplicate record",
    })

    clean = lob[~fails[("Uniqueness", "contact_id", "No duplicate contact records")]].copy()
    date_fail = fails.xs("Validity", level="dimension", axis=1)
    bad_dates = date_fail.loc[:, date_fail.columns.get_level_values("field").isin(["contact_date", "date_of_birth"])].any(axis=1)
    clean = clean[~bad_dates.loc[clean.index]]
    clean = clean.assign(lsoa_code=clean["lsoa_code"].where(clean["lsoa_code"].isin(valid_lsoas)))
    return summary, by_team, issues, clean


# --- Report ------------------------------------------------------------------
RAG_COLOURS = {"Green": "#2e7d32", "Amber": "#ef8f00", "Red": "#c62828", "Pass": "#2e7d32", "Review": "#ef8f00"}


def _style_rag(val):
    return f"background-color:{RAG_COLOURS[val]};color:white;font-weight:600" if val in RAG_COLOURS else ""


def _team_colour(val):
    if not isinstance(val, (int, float, np.floating)):
        return ""
    return _style_rag(rag(val))


def write_report(public, summary, by_team, issues, lob):
    overall = summary["pct_passing"].mean()
    worst = summary.nsmallest(3, "pct_passing")
    def titled(df):
        return df.rename(columns=lambda c: c.replace("_", " ").replace("pct", "%").capitalize() if c.islower() else c)

    pub_html = titled(public).style.map(_style_rag, subset=["Status"]).hide(axis="index").to_html()
    sum_html = (titled(summary[["dimension", "field", "rule", "records_checked", "records_failing", "pct_passing", "rag"]])
                .style.map(_style_rag, subset=["Rag"]).format({"% passing": "{:.1f}%"}).hide(axis="index").to_html())
    sum_html = sum_html.replace(">Rag<", ">RAG<")
    team_cols = [c for c in by_team.columns if c.endswith("Team")]
    team_html = (titled(by_team).style.map(_team_colour, subset=team_cols).format({c: "{:.1f}%" for c in team_cols})
                 .hide(axis="index").to_html())
    bullets = "".join(f"<li><b>{r.rule}</b> - {r.pct_passing:.1f}% passing ({r.records_failing} records, {r.rag})</li>"
                      for r in worst.itertuples())
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Data Quality Report</title>
<style>body{{font-family:Segoe UI,Arial,sans-serif;max-width:1150px;margin:2rem auto;color:#1f2937;line-height:1.5}}
h1{{color:#003b5c}}h2{{color:#005a8c;border-bottom:2px solid #e5e7eb;padding-bottom:.3rem;margin-top:2rem}}
table{{border-collapse:collapse;width:100%;font-size:.88rem;margin:.6rem 0}}th,td{{border:1px solid #e5e7eb;padding:.35rem .5rem;text-align:left}}
th{{background:#f3f4f6}}.note{{background:#eef6fb;border-left:4px solid #005a8c;padding:.6rem 1rem}}</style></head><body>
<h1>Data Quality Report</h1>
<p class="note">Prepared for data owners and service managers. Part A covers the published datasets used in the
Cambridgeshire Community Insight analysis. Part B monitors a <b>synthetic</b> adult social care contacts extract
({len(lob):,} records, April 2024 - March 2025) that mimics a line-of-business system. It contains no real personal data.
RAG thresholds: Green &ge; {RAG_GREEN:.0f}% passing, Amber &ge; {RAG_AMBER:.0f}%, Red below.</p>
<h2>Part A - Published data reconciliation</h2>{pub_html}
<h2>Part B - Line-of-business data quality scorecard</h2>
<p>Average pass rate across {len(summary)} rules: <b>{overall:.1f}%</b>. Priority issues for the data owner:</p><ul>{bullets}</ul>
{sum_html}
<h2>Pass rate by team</h2><p>Highlights where issues are concentrated, so feedback can be targeted at specific teams.</p>{team_html}
<h2>Issues log</h2><p>{len(issues):,} record-level issues are listed in <code>dq_issues_log.csv</code>, with a suggested
action for each. Records are identified only by contact ID and pseudonymised person ID. NHS numbers are masked.</p>
</body></html>"""
    (C.OUTPUTS / "data_quality_report.html").write_text(html, encoding="utf-8")


def main(lsoa=None, population=None, benchmarks=None):
    print("Running data quality checks")
    lsoa = lsoa if lsoa is not None else pd.read_csv(C.PROCESSED / "lsoa_profile.csv")
    population = population if population is not None else pd.read_csv(C.PROCESSED / "population_estimates.csv")
    benchmarks = benchmarks if benchmarks is not None else pd.read_csv(C.PROCESSED / "benchmarks.csv")
    lob = pd.read_csv(C.RAW / "synthetic_asc_contacts_2024_25.csv", dtype=str)

    public = public_data_checks(lsoa, population, benchmarks)
    summary, by_team, issues, clean = lob_quality(lob, lsoa)

    public.to_csv(C.OUTPUTS / "dq_public_data_checks.csv", index=False)
    summary.to_csv(C.OUTPUTS / "dq_lob_scorecard.csv", index=False)
    by_team.to_csv(C.OUTPUTS / "dq_lob_by_team.csv", index=False)
    issues.to_csv(C.OUTPUTS / "dq_issues_log.csv", index=False)
    clean.to_csv(C.PROCESSED / "asc_contacts_clean.csv", index=False)
    write_report(public, summary, by_team, issues, lob)
    print(f"  public checks: {(public['status'] == 'Pass').sum()}/{len(public)} pass; "
          f"LOB rules: {(summary['rag'] == 'Green').sum()} green, {(summary['rag'] == 'Amber').sum()} amber, "
          f"{(summary['rag'] == 'Red').sum()} red; {len(issues):,} issues logged; {len(clean):,} clean records")
    return public, summary, by_team, issues, clean


if __name__ == "__main__":
    main()
