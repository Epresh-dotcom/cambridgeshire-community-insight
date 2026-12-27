"""Descriptive analysis, benchmarking, trend-based forecasting and key findings."""
import json

import numpy as np
import pandas as pd

import config as C
from transform import OPVI_COMPONENTS

TABLES = C.OUTPUTS / "tables"
TABLES.mkdir(exist_ok=True)

# Scorecard metrics: (column, label, polarity) where polarity -1 = higher is worse
SCORECARD_METRICS = [
    ("population_2021", "Population (Census 2021)", 0),
    ("pct_65_plus", "% aged 65+", 0),
    ("pct_85_plus", "% aged 85+", 0),
    ("imd_score_popweighted", "IMD 2025 score (pop-weighted)", -1),
    ("pct_pop_nat_most_deprived_20pct", "% pop in England's most deprived 20%", -1),
    ("idaopi_rate_popweighted", "% older people income deprived (IDAOPI)", -1),
    ("idaci_rate_popweighted", "% children income deprived (IDACI)", -1),
    ("pct_hh_one_person_66_plus", "% households: person 66+ living alone", -1),
    ("pct_no_car", "% households with no car/van", -1),
    ("pct_bad_health", "% bad/very bad health", -1),
    ("pct_disabled", "% disabled (Equality Act)", -1),
    ("pct_pop_rural", "% population in rural areas", 0),
    ("lsoas_opvi_top_quintile", "LSOAs in county's most vulnerable 20% (OPVI)", -1),
]
TREND = "Linear trend (this analysis)"
ONS = "ONS 2022-based projection"
SLOWEST = "Slowest 5-year growth rate since 2011 continues"
FASTEST = "Fastest 5-year growth rate since 2011 continues"
T_CRIT = {7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228, 11: 2.201, 12: 2.179, 13: 2.160, 14: 2.145}


# --- District scorecard ------------------------------------------------------
def district_scorecard(districts):
    county = districts.set_index("area_code").loc[C.COUNTY_CODE]
    rows = []
    for col, label, polarity in SCORECARD_METRICS:
        for _, d in districts.iterrows():
            rel = (d[col] - county[col]) / county[col] if county[col] else 0
            if d["area_code"] == C.COUNTY_CODE or polarity == 0 or col == "lsoas_opvi_top_quintile":
                status = "Context"
            elif abs(rel) <= 0.10:
                status = "Similar"
            else:
                status = "Worse" if rel * polarity < 0 else "Better"
            rows.append({"metric": label, "area_name": d["area_name"], "value": d[col], "vs_county": status})
    long = pd.DataFrame(rows)
    wide = long.pivot(index="metric", columns="area_name", values="value").reindex([m[1] for m in SCORECARD_METRICS])
    status = long.pivot(index="metric", columns="area_name", values="vs_county").reindex(wide.index)
    order = [d["name"] for d in C.DISTRICTS.values()] + [C.COUNTY_NAME]
    return wide[order], status[order]


def imd_decile_distribution(lsoa):
    tab = pd.crosstab(lsoa["lad_name"], lsoa["imd_decile"]).reindex(columns=range(1, 11), fill_value=0)
    tab.columns = [f"Decile {c}" for c in tab.columns]
    return tab


def correlations(lsoa):
    cols = {"imd_score": "IMD score", "idaopi_rate": "Older people income deprivation", "pct_bad_health": "Bad health %",
            "pct_disabled": "Disabled %", "pct_no_car": "No car %", "pct_hh_one_person_66_plus": "66+ living alone %",
            "pct_65_plus": "Aged 65+ %", "geog_barriers_score": "Geographical barriers"}
    return lsoa[list(cols)].rename(columns=cols).corr(method="spearman").round(2)


def priority_lsoas(lsoa, n=20):
    z = pd.DataFrame({c: (lsoa[c] - lsoa[c].mean()) / lsoa[c].std(ddof=0) for c in OPVI_COMPONENTS})
    drivers = z.apply(lambda r: ", ".join(OPVI_COMPONENTS[c] for c in r.nlargest(2).index), axis=1)
    out = lsoa.assign(main_drivers=drivers).nsmallest(n, "opvi_rank")
    return out[["opvi_rank", "lsoa_code", "lsoa_name", "lad_name", "urban_rural", "opvi_score", "imd_decile",
                "pop_65_plus", "pct_hh_one_person_66_plus", "pct_no_car", "pct_bad_health", "main_drivers"]]


def opvi_sensitivity(lsoa):
    """Leave-one-component-out: how stable is the index and its top quintile?"""
    z = pd.DataFrame({c: (lsoa[c] - lsoa[c].mean()) / lsoa[c].std(ddof=0) for c in OPVI_COMPONENTS})
    full = z.mean(axis=1)
    top = set(full.nlargest(len(full) // 5).index)
    rows = []
    for c in OPVI_COMPONENTS:
        alt = z.drop(columns=c).mean(axis=1)
        alt_top = set(alt.nlargest(len(alt) // 5).index)
        rows.append({"component_removed": OPVI_COMPONENTS[c],
                     "rank_correlation_with_full_index": round(full.rank().corr(alt.rank()), 3),
                     "top_quintile_overlap_pct": round(100 * len(top & alt_top) / len(top), 1)})
    return pd.DataFrame(rows)


def urban_rural(lsoa):
    cols = ["imd_score", "pct_65_plus", "pct_hh_one_person_66_plus", "pct_no_car", "pct_bad_health",
            "geog_barriers_score", "opvi_score"]
    return lsoa.groupby("urban_rural")[cols].median().round(1).T


# --- Benchmarking ------------------------------------------------------------
def benchmark_latest(bm):
    rows = []
    for ind, g in bm.groupby("indicator_id"):
        latest_sort = g.loc[g["area_role"] == "Cambridgeshire", "period_sort"].max()
        cur = g[g["period_sort"] == latest_sort]
        cambs = cur[cur["area_role"] == "Cambridgeshire"].iloc[0]
        eng = cur[cur["area_role"] == "England"]
        eng_val = eng["value"].iloc[0] if len(eng) else np.nan
        group = cur[cur["area_role"] != "England"].dropna(subset=["value"])
        pol = cambs["polarity"]
        ranked = group.assign(score=group["value"] * pol).sort_values("score", ascending=False)
        rank = int(ranked.reset_index(drop=True).index[ranked["area_code"].to_numpy() == C.COUNTY_CODE][0]) + 1
        quartile = int(np.ceil(4 * rank / len(ranked)))
        if pd.notna(cambs["lci95"]) and pd.notna(eng_val):
            if cambs["lci95"] > eng_val:
                vs_eng = "Better" if pol > 0 else "Worse"
            elif cambs["uci95"] < eng_val:
                vs_eng = "Worse" if pol > 0 else "Better"
            else:
                vs_eng = "Similar"
        else:
            vs_eng = ("Higher" if cambs["value"] > eng_val else "Lower") + " (not tested)"
        hist = g[g["area_role"] == "Cambridgeshire"].sort_values("period_sort").tail(5)
        slope = np.polyfit(range(len(hist)), hist["value"], 1)[0] if len(hist) >= 3 else 0
        trend = "Stable" if abs(slope) < 0.005 * abs(hist["value"].mean()) else (
            "Improving" if slope * pol > 0 else "Worsening")
        rows.append({
            "indicator_id": ind, "indicator": cambs["indicator_short"], "polarity": int(pol), "period": cambs["period"],
            "cambridgeshire": round(cambs["value"], 1), "england": round(eng_val, 1),
            "peer_median": round(group.loc[group["area_role"] == "Peer", "value"].median(), 1),
            "peer_best": round(ranked["value"].iloc[0], 1), "rank_in_peer_group": f"{rank} of {len(ranked)}",
            "rank": rank, "group_size": len(ranked), "quartile": quartile,
            "vs_england": vs_eng, "recent_trend": trend,
        })
    return pd.DataFrame(rows)


# --- Forecasting -------------------------------------------------------------
def _linear_forecast(years, values, horizon):
    x, y = np.asarray(years, float), np.asarray(values, float)
    b, a = np.polyfit(x, y, 1)
    resid = y - (a + b * x)
    n = len(x)
    se = np.sqrt((resid ** 2).sum() / (n - 2))
    t = T_CRIT.get(n - 2, 2.0)
    xf = np.asarray(horizon, float)
    yf = a + b * xf
    pi = t * se * np.sqrt(1 + 1 / n + (xf - x.mean()) ** 2 / ((x - x.mean()) ** 2).sum())
    return yf, yf - pi, yf + pi


def population_forecast(pop, fit_from=2015):
    out, backtests = [], []
    last = pop["year"].max()
    horizon = list(range(last + 1, C.FORECAST_TO + 1))
    for (code, name, age), g in pop[pop["area_code"] != "E92000001"].groupby(["area_code", "area_name", "age_group"]):
        g = g.sort_values("year")
        fit = g[g["year"] >= fit_from]
        yf, lo, hi = _linear_forecast(fit["year"], fit["population"], horizon)
        for _, r in g.iterrows():
            out.append({"area_code": code, "area_name": name, "age_group": age, "year": r["year"],
                        "population": r["population"], "type": "Actual", "lower_95": None, "upper_95": None})
        for yr, v, l, h in zip(horizon, yf, lo, hi):
            out.append({"area_code": code, "area_name": name, "age_group": age, "year": yr,
                        "population": round(v), "type": "Forecast", "lower_95": round(l), "upper_95": round(h)})
        train = g[(g["year"] >= fit_from - 4) & (g["year"] <= last - 5)]
        test = g[g["year"] > last - 5]
        pred, _, _ = _linear_forecast(train["year"], train["population"], test["year"])
        mape = float(np.mean(np.abs(pred - test["population"].to_numpy()) / test["population"].to_numpy()) * 100)
        backtests.append({"area_name": name, "age_group": age, "train_years": f"{train['year'].min()}-{train['year'].max()}",
                          "test_years": f"{test['year'].min()}-{test['year'].max()}", "mape_pct": round(mape, 2)})
    return pd.DataFrame(out), pd.DataFrame(backtests)


def rolling_backtest(pop, first_origin=2015, max_horizon=5):
    """Fit the trend on data up to each origin year and score forecasts 1-5 years ahead, against a no-change baseline."""
    rows = []
    last = pop["year"].max()
    for (name, age), g in pop[pop["area_code"] != "E92000001"].groupby(["area_name", "age_group"]):
        if age == "All ages":
            continue
        s = g.set_index("year")["population"].sort_index()
        for origin in range(first_origin, last):
            train = s.loc[:origin]
            test = s.loc[origin + 1:origin + max_horizon]
            pred, _, _ = _linear_forecast(train.index, train.values, test.index)
            for (yr, actual), p in zip(test.items(), pred):
                rows.append({"area_name": name, "age_group": age, "origin": origin, "horizon": yr - origin,
                             "ape_trend": abs(p - actual) / actual * 100,
                             "ape_no_change": abs(train.iloc[-1] - actual) / actual * 100})
    detail = pd.DataFrame(rows)
    summary = (detail.groupby(["area_name", "age_group", "horizon"])
               .agg(origins=("origin", "size"), mape_trend=("ape_trend", "mean"), mape_no_change=("ape_no_change", "mean"),
                    worst_ape_trend=("ape_trend", "max"))
               .round(2).reset_index())
    return summary


def growth_scenarios(pop, forecast, snpp):
    """Trend forecast alongside low and high growth scenarios and the official ONS 2022-based projection."""
    last = int(pop["year"].max())
    years = list(range(last, C.FORECAST_TO + 1))
    rows, rates = [], {}
    for (code, name, age), g in pop[pop["area_code"] != "E92000001"].groupby(["area_code", "area_name", "age_group"]):
        if age == "All ages":
            continue
        s = g.set_index("year")["population"].sort_index()
        cagr5 = [(s[y] / s[y - 5]) ** (1 / 5) - 1 for y in range(s.index.min() + 5, last + 1)]
        rates[(name, age)] = (round(100 * min(cagr5), 2), round(100 * max(cagr5), 2))
        base = s[last]
        trend = forecast[(forecast["area_code"] == code) & (forecast["age_group"] == age)].set_index("year")["population"]
        ons = snpp[(snpp["area_code"] == code) & (snpp["age_group"] == age)].set_index("year")["population"]
        for y in years:
            values = {TREND: trend[y], ONS: ons[y], SLOWEST: base * (1 + min(cagr5)) ** (y - last),
                      FASTEST: base * (1 + max(cagr5)) ** (y - last)}
            rows += [{"area_name": name, "age_group": age, "year": y, "scenario": k, "population": round(v)}
                     for k, v in values.items()]
    return pd.DataFrame(rows), rates


def ons_comparison(pop, forecast, snpp):
    """How the trend forecast compares with ONS projections, and how ONS's projection tracked the latest estimate."""
    last = int(pop["year"].max())
    rows = []
    for (code, name, age), g in snpp.groupby(["area_code", "area_name", "age_group"]):
        if age == "All ages":
            continue
        ons = g.set_index("year")["population"]
        f = forecast[(forecast["area_code"] == code) & (forecast["age_group"] == age)].set_index("year")
        actual_last = pop[(pop["area_code"] == code) & (pop["age_group"] == age) & (pop["year"] == last)]["population"].iloc[0]
        rows.append({"area_name": name, "age_group": age,
                     f"ons_projection_{last}": int(ons[last]), f"ons_estimate_{last}": int(actual_last),
                     f"ons_projection_error_{last}_pct": round(100 * (ons[last] - actual_last) / actual_last, 2),
                     f"trend_forecast_{C.FORECAST_TO}": int(f.loc[C.FORECAST_TO, "population"]),
                     f"trend_95pct_interval_{C.FORECAST_TO}": f"{int(f.loc[C.FORECAST_TO, 'lower_95']):,} to {int(f.loc[C.FORECAST_TO, 'upper_95']):,}",
                     f"ons_projection_{C.FORECAST_TO}": int(ons[C.FORECAST_TO]),
                     "trend_vs_ons_pct": round(100 * (f.loc[C.FORECAST_TO, "population"] - ons[C.FORECAST_TO]) / ons[C.FORECAST_TO], 1)})
    return pd.DataFrame(rows)


def opvi_validation(lsoa, lookup, outcomes):
    """Compare the index with independent MSOA-level health outcomes, using IMD alone as a benchmark."""
    df = lsoa.merge(lookup[["LSOA21CD", "MSOA21CD"]], left_on="lsoa_code", right_on="LSOA21CD")
    msoa = df.groupby("MSOA21CD").apply(lambda g: pd.Series({
        "opvi": np.average(g["opvi_score"], weights=g["pop_65_plus"]),
        "imd": np.average(g["imd_score"], weights=g["census_pop_2021"]),
        "pop_65_plus": g["pop_65_plus"].sum()}), include_groups=False)
    msoa["opvi_quintile"] = pd.qcut(msoa["opvi"].rank(method="first", ascending=False), 5, labels=[1, 2, 3, 4, 5])
    rows = []
    for ind, label in C.FT_VALIDATION_INDICATORS.items():
        o = outcomes[outcomes["Indicator ID"] == ind].set_index("Area Code")
        m = msoa.join(o[["Value", "Time period"]], how="inner").dropna(subset=["Value"])
        n = len(m)

        def rho_ci(col):
            r = m[col].rank().corr(m["Value"].rank())
            z, se = np.arctanh(r), 1.06 / np.sqrt(n - 3)
            return round(r, 2), round(np.tanh(z - 1.96 * se), 2), round(np.tanh(z + 1.96 * se), 2)

        r, lo, hi = rho_ci("opvi")
        r_imd, _, _ = rho_ci("imd")
        q = m.groupby("opvi_quintile", observed=True)["Value"].mean()
        rows.append({"outcome": label, "period": m["Time period"].iloc[0], "msoas": n,
                     "spearman_rho_opvi": r, "rho_95ci": f"{lo} to {hi}", "spearman_rho_imd_only": r_imd,
                     "mean_most_vulnerable_quintile": round(q.loc[1], 1), "mean_least_vulnerable_quintile": round(q.loc[5], 1)})
    return pd.DataFrame(rows)


def falls_scenarios(bm, scenarios):
    """Falls admissions 65+ on two population bases, with prevention scenarios that lower the admission rate."""
    falls = bm[(bm["indicator_id"] == 22401) & (bm["area_role"] == "Cambridgeshire")].dropna(subset=["count", "denominator"])
    latest = falls.sort_values("period_sort").iloc[-1]
    rate0 = latest["count"] / latest["denominator"]
    county = scenarios[(scenarios["area_name"] == C.COUNTY_NAME) & (scenarios["age_group"] == "Aged 65+")]
    first = int(county["year"].min())
    rows = []
    for basis in (TREND, ONS):
        pop = county[county["scenario"] == basis]
        for scen, cut in C.FALLS_PREVENTION_SCENARIOS.items():
            for y, p in zip(pop["year"], pop["population"]):
                rate = rate0 * (1 - cut * (y - first) / (C.FORECAST_TO - first))
                rows.append({"period": f"{y}/{str(y + 1)[2:]}", "population_basis": basis, "scenario": scen,
                             "population_65_plus": int(p), "rate_per_100k": round(rate * 1e5, 1),
                             "falls_admissions": round(p * rate)})
    out = pd.DataFrame(rows)
    base = out[out["scenario"] == "No change in rate"].set_index(["population_basis", "period"])["falls_admissions"]
    out["avoided_vs_no_change"] = [base[(b, p)] - v for b, p, v in zip(out["population_basis"], out["period"], out["falls_admissions"])]
    return out


def falls_demand(bm, forecast):
    falls = bm[(bm["indicator_id"] == 22401) & (bm["area_role"] == "Cambridgeshire")].dropna(subset=["count", "denominator"])
    falls = falls.sort_values("period_sort")
    latest = falls.iloc[-1]
    crude_rate = latest["count"] / latest["denominator"]
    actual = pd.DataFrame({"period": falls["period"], "type": "Actual (OHID)", "population_65_plus": falls["denominator"],
                           "falls_admissions": falls["count"].round()})
    f = forecast[(forecast["area_code"] == C.COUNTY_CODE) & (forecast["age_group"] == "Aged 65+")
                 & (forecast["type"] == "Forecast")]
    projected = pd.DataFrame({"period": [f"{y}/{str(y + 1)[2:]}" for y in f["year"]], "type": "Projected",
                              "population_65_plus": f["population"].to_numpy(),
                              "falls_admissions": (f["population"] * crude_rate).round().to_numpy()})
    return pd.concat([actual, projected], ignore_index=True), latest["period"], int(latest["count"]), crude_rate


# --- Line-of-business (synthetic) analysis -----------------------------------
def contact_rates(clean, lsoa):
    dob = pd.to_datetime(clean["date_of_birth"])
    cd = pd.to_datetime(clean["contact_date"])
    older = clean[((cd - dob).dt.days / 365.25) >= 65]
    geo = older.dropna(subset=["lsoa_code"]).merge(lsoa[["lsoa_code", "lad_name", "opvi_quintile"]], on="lsoa_code")
    by_district = geo.groupby("lad_name").size().rename("contacts_65_plus").to_frame()
    by_district["pop_65_plus"] = lsoa.groupby("lad_name")["pop_65_plus"].sum()
    by_district["rate_per_1000_65_plus"] = (1000 * by_district["contacts_65_plus"] / by_district["pop_65_plus"]).round(1)
    by_q = geo.groupby("opvi_quintile").size().rename("contacts_65_plus").to_frame()
    by_q["pop_65_plus"] = lsoa.groupby("opvi_quintile")["pop_65_plus"].sum()
    by_q["rate_per_1000_65_plus"] = (1000 * by_q["contacts_65_plus"] / by_q["pop_65_plus"]).round(1)
    by_q.index = [f"Q{i}{' (most vulnerable)' if i == 1 else ' (least vulnerable)' if i == 5 else ''}" for i in by_q.index]
    return by_district.reset_index(), by_q.reset_index(names="opvi_quintile")


# --- Orchestration -----------------------------------------------------------
def main():
    print("Running analysis")
    lsoa = pd.read_csv(C.PROCESSED / "lsoa_profile.csv")
    districts = pd.read_csv(C.PROCESSED / "district_summary.csv")
    pop = pd.read_csv(C.PROCESSED / "population_estimates.csv")
    bm = pd.read_csv(C.PROCESSED / "benchmarks.csv")
    clean = pd.read_csv(C.PROCESSED / "asc_contacts_clean.csv", dtype=str)
    snpp = pd.read_csv(C.PROCESSED / "ons_projections.csv")
    lookup = pd.read_csv(C.RAW / "lsoa21_msoa21_lookup.csv")
    outcomes = pd.read_csv(C.RAW / "fingertips_msoa_outcomes.csv", low_memory=False)

    scorecard, scorecard_status = district_scorecard(districts)
    deciles = imd_decile_distribution(lsoa)
    corr = correlations(lsoa)
    priority = priority_lsoas(lsoa)
    sensitivity = opvi_sensitivity(lsoa)
    ur = urban_rural(lsoa)
    bench = benchmark_latest(bm)
    forecast, backtest = population_forecast(pop)
    falls, falls_period, falls_count, falls_rate = falls_demand(bm, forecast)
    rate_district, rate_quintile = contact_rates(clean, lsoa)
    rolling = rolling_backtest(pop)
    scenarios, cagr = growth_scenarios(pop, forecast, snpp)
    vs_ons = ons_comparison(pop, forecast, snpp)
    validation = opvi_validation(lsoa, lookup, outcomes)
    falls_scen = falls_scenarios(bm, scenarios)

    for name, df, idx in [("district_scorecard", scorecard, True), ("district_scorecard_status", scorecard_status, True),
                          ("imd_decile_distribution", deciles, True), ("correlations", corr, True),
                          ("priority_lsoas", priority, False), ("opvi_sensitivity", sensitivity, False),
                          ("urban_rural", ur, True), ("benchmark_latest", bench, False),
                          ("population_forecast", forecast, False), ("forecast_backtest", backtest, False),
                          ("falls_demand_projection", falls, False), ("asc_contact_rate_district", rate_district, False),
                          ("asc_contact_rate_opvi", rate_quintile, False), ("forecast_rolling_backtest", rolling, False),
                          ("population_scenarios", scenarios, False), ("forecast_vs_ons_projection", vs_ons, False),
                          ("opvi_validation", validation, False), ("falls_prevention_scenarios", falls_scen, False)]:
        df.to_csv(TABLES / f"{name}.csv", index=idx)

    county = districts.set_index("area_code").loc[C.COUNTY_CODE]
    fen = districts.set_index("area_name").loc["Fenland"]
    fc = forecast[(forecast["area_code"] == C.COUNTY_CODE)]
    p65_now = int(fc[(fc["age_group"] == "Aged 65+") & (fc["type"] == "Actual")].iloc[-1]["population"])
    p65_end = int(fc[(fc["age_group"] == "Aged 65+") & (fc["year"] == C.FORECAST_TO)]["population"].iloc[0])
    p85_now = int(fc[(fc["age_group"] == "Aged 85+") & (fc["type"] == "Actual")].iloc[-1]["population"])
    p85_end = int(fc[(fc["age_group"] == "Aged 85+") & (fc["year"] == C.FORECAST_TO)]["population"].iloc[0])
    last_year = int(pop["year"].max())
    worse = bench[bench["vs_england"] == "Worse"]["indicator"].tolist()
    better = bench[bench["vs_england"] == "Better"]["indicator"].tolist()
    bottom_q = bench[bench["quartile"] == 4]["indicator"].tolist()
    falls_end = int(falls["falls_admissions"].iloc[-1])
    falls_now = falls_count
    rural_top = int((lsoa[lsoa["opvi_quintile"] == 1]["urban_rural"] == "Rural").sum())

    findings = {
        "population_2021": int(county["population_2021"]),
        "lsoas": int(county["lsoas"]),
        "lsoas_nat_most_deprived_20pct": int(county["lsoas_nat_most_deprived_20pct"]),
        "fenland_lsoas_nat_most_deprived_20pct": int(fen["lsoas_nat_most_deprived_20pct"]),
        "fenland_imd_score": float(fen["imd_score_popweighted"]),
        "county_imd_score": float(county["imd_score_popweighted"]),
        "fenland_idaci": float(fen["idaci_rate_popweighted"]),
        "county_idaci": float(county["idaci_rate_popweighted"]),
        "fenland_bad_health": float(fen["pct_bad_health"]),
        "county_bad_health": float(county["pct_bad_health"]),
        "fenland_opvi_top_quintile": int(fen["lsoas_opvi_top_quintile"]),
        "opvi_top_quintile_total": int(county["lsoas_opvi_top_quintile"]),
        "opvi_top_quintile_rural": rural_top,
        "cambridge_no_car": float(districts.set_index("area_name").loc["Cambridge", "pct_no_car"]),
        "county_pct_65_plus": float(county["pct_65_plus"]),
        "last_estimate_year": last_year,
        "forecast_to": C.FORECAST_TO,
        "pop65_now": p65_now, "pop65_end": p65_end,
        "pop65_growth_pct": round(100 * (p65_end - p65_now) / p65_now, 1),
        "pop85_now": p85_now, "pop85_end": p85_end,
        "pop85_growth_pct": round(100 * (p85_end - p85_now) / p85_now, 1),
        "forecast_mape_65": float(backtest[(backtest["area_name"] == C.COUNTY_NAME) & (backtest["age_group"] == "Aged 65+")]["mape_pct"].iloc[0]),
        "falls_period": falls_period, "falls_count": falls_count,
        "falls_now": falls_now, "falls_end": falls_end,
        "bench_worse_than_england": worse, "bench_better_than_england": better,
        "bench_bottom_quartile": bottom_q, "peer_group_size": int(bench["group_size"].max()),
        "corr_imd_bad_health": float(corr.loc["IMD score", "Bad health %"]),
        "corr_imd_no_car": float(corr.loc["IMD score", "No car %"]),
        "opvi_min_overlap": float(sensitivity["top_quintile_overlap_pct"].min()),
        "contact_rate_q1": float(rate_quintile["rate_per_1000_65_plus"].iloc[0]),
        "contact_rate_q5": float(rate_quintile["rate_per_1000_65_plus"].iloc[-1]),
    }

    cty = scenarios[(scenarios["area_name"] == C.COUNTY_NAME) & (scenarios["year"] == C.FORECAST_TO)]
    s65 = cty[cty["age_group"] == "Aged 65+"].set_index("scenario")["population"]
    s85 = cty[cty["age_group"] == "Aged 85+"].set_index("scenario")["population"]
    rb = rolling[(rolling["area_name"] == C.COUNTY_NAME) & (rolling["age_group"] == "Aged 65+")].set_index("horizon")
    ons_row = vs_ons[(vs_ons["area_name"] == C.COUNTY_NAME) & (vs_ons["age_group"] == "Aged 65+")].iloc[0]
    val = validation.set_index("outcome")
    fs = falls_scen[falls_scen["period"].str.startswith(str(C.FORECAST_TO))].set_index(["population_basis", "scenario"])
    findings.update({
        "ons_pop65_end": int(s65[ONS]), "ons_pop65_growth_pct": round(100 * (s65[ONS] - p65_now) / p65_now, 1),
        "ons_pop85_end": int(s85[ONS]), "ons_pop85_growth_pct": round(100 * (s85[ONS] - p85_now) / p85_now, 1),
        "trend_vs_ons_65_pct": float(ons_row["trend_vs_ons_pct"]),
        "trend_vs_ons_85_pct": float(vs_ons[(vs_ons["area_name"] == C.COUNTY_NAME) & (vs_ons["age_group"] == "Aged 85+")]["trend_vs_ons_pct"].iloc[0]),
        "ons_projection_error_last_pct": float(ons_row[f"ons_projection_error_{last_year}_pct"]),
        "pop65_scenario_min": int(s65.min()), "pop65_scenario_max": int(s65.max()),
        "pop85_scenario_min": int(s85.min()), "pop85_scenario_max": int(s85.max()),
        "rolling_mape_65_h1": float(rb.loc[1, "mape_trend"]), "rolling_mape_65_h5": float(rb.loc[5, "mape_trend"]),
        "rolling_worst_65_h5": float(rb.loc[5, "worst_ape_trend"]), "rolling_naive_65_h5": float(rb.loc[5, "mape_no_change"]),
        "rolling_origins": int(rb.loc[1, "origins"]),
        "validation_msoas": int(val["msoas"].min()),
        "val_rho_hip": float(val.loc["Hip fracture admissions 65+ (SAR)", "spearman_rho_opvi"]),
        "val_rho_hip_ci": val.loc["Hip fracture admissions 65+ (SAR)", "rho_95ci"],
        "val_rho_hip_imd": float(val.loc["Hip fracture admissions 65+ (SAR)", "spearman_rho_imd_only"]),
        "val_hip_q1": float(val.loc["Hip fracture admissions 65+ (SAR)", "mean_most_vulnerable_quintile"]),
        "val_hip_q5": float(val.loc["Hip fracture admissions 65+ (SAR)", "mean_least_vulnerable_quintile"]),
        "val_rho_emerg": float(val.loc["Emergency admissions, all causes (SAR)", "spearman_rho_opvi"]),
        "val_rho_emerg_imd": float(val.loc["Emergency admissions, all causes (SAR)", "spearman_rho_imd_only"]),
        "val_rho_deaths": float(val.loc["Deaths, all causes (SMR)", "spearman_rho_opvi"]),
        "falls_end_ons": int(fs.loc[(ONS, "No change in rate"), "falls_admissions"]),
        "falls_end_trend_10pct": int(fs.loc[(TREND, "10% lower rate"), "falls_admissions"]),
        "falls_end_ons_10pct": int(fs.loc[(ONS, "10% lower rate"), "falls_admissions"]),
        "falls_avoided_ons_10pct": int(fs.loc[(ONS, "10% lower rate"), "avoided_vs_no_change"]),
    })
    (C.OUTPUTS / "findings.json").write_text(json.dumps(findings, indent=2))
    print(f"  {len(bench)} benchmark indicators, forecast to {C.FORECAST_TO}, findings -> findings.json")
    return findings


if __name__ == "__main__":
    main()
