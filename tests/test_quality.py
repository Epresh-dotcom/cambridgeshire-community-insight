"""Unit tests for data quality rules and helper functions. Run with:  py -m pytest -q"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from analysis import ONS, TREND, _linear_forecast, falls_scenarios, rolling_backtest  # noqa: E402
from quality import lob_rules, period_end_year, rag, valid_nhs  # noqa: E402
from synthetic_lob import make_nhs_number, nhs_check_digit, pseudonymise  # noqa: E402


def test_nhs_check_digit_known_example():
    # 943 476 5919 is the NHS Digital documentation example of a valid number
    assert nhs_check_digit("943476591") == 9
    assert valid_nhs("9434765919")
    assert not valid_nhs("9434765918")
    assert not valid_nhs("94347659")
    assert not valid_nhs(None)


def test_generated_nhs_numbers_are_valid_test_range():
    rng = np.random.default_rng(0)
    for _ in range(200):
        n = make_nhs_number(rng)
        assert n.startswith("999") and valid_nhs(n)


def test_pseudonymise_is_stable_and_hides_the_identifier():
    a, b = pseudonymise("9990000018"), pseudonymise("9990000018")
    assert a == b and a.startswith("P") and len(a) == 11 and "9990000018" not in a
    assert pseudonymise("9990000026") != a


def test_rag_thresholds():
    assert rag(99.0) == "Green" and rag(98.0) == "Green"
    assert rag(96.0) == "Amber" and rag(94.9) == "Red"


def test_period_end_year():
    assert period_end_year("2024/25") == 2025
    assert period_end_year("2022 - 24") == 2024
    assert period_end_year("2026") == 2026


def test_lob_rules_flag_each_issue():
    valid_lsoas = {"E01000001": "E07000008"}
    base = dict(contact_id="C1", person_id="P1", nhs_number="9434765919", date_of_birth="1940-01-01",
                gender="Female", ethnicity="White British", lsoa_code="E01000001", team="Cambridge Locality Team",
                contact_date="2024-06-01", recorded_date="2024-06-02", contact_source="GP",
                primary_support_reason="Physical support", outcome="Long-term support")
    rows = [base,
            {**base, "contact_id": "C2", "ethnicity": None},
            {**base, "contact_id": "C3", "nhs_number": "9434765918"},
            {**base, "contact_id": "C4", "team": "Fenland Locality Team"},
            {**base, "contact_id": "C5", "recorded_date": "2024-08-01"},
            {**base, "contact_id": "C6", "outcome": "TBC"},
            {**base, "contact_id": "C7", "date_of_birth": "1900-01-01"},
            {**base, "contact_id": "C8", "lsoa_code": "E1000001"}]
    df = pd.DataFrame(rows + [rows[0]])  # last row is an exact duplicate
    fails = lob_rules(df, valid_lsoas)
    flagged = {rule: df.loc[fails.xs(rule, level="rule", axis=1).iloc[:, 0], "contact_id"].tolist()
               for rule in fails.columns.get_level_values("rule")}
    assert flagged["Ethnicity recorded"] == ["C2"]
    assert flagged["NHS number passes Modulus 11 check"] == ["C3"]
    assert flagged["Team matches district of home LSOA"] == ["C4"]
    assert flagged["Recorded within 30 days of contact"] == ["C5"]
    assert flagged["Outcome is from the approved list"] == ["C6"]
    assert flagged["Age at contact between 18 and 110"] == ["C7"]
    assert flagged["LSOA code is a valid Cambridgeshire LSOA"] == ["C8"]
    assert flagged["No duplicate contact records"] == ["C1"]


def test_linear_forecast_recovers_trend():
    years = list(range(2015, 2026))
    values = [1000 + 50 * (y - 2015) for y in years]
    yf, lo, hi = _linear_forecast(years, values, [2030])
    assert round(yf[0]) == 1750 and lo[0] <= yf[0] <= hi[0]


def test_rolling_backtest_scores_horizons_against_no_change():
    years = range(2011, 2026)
    pop = pd.DataFrame({"area_code": "E10000003", "area_name": "Test", "age_group": "Aged 65+", "year": list(years),
                        "population": [1000 + 50 * (y - 2011) for y in years]})
    out = rolling_backtest(pop)
    assert sorted(out["horizon"]) == [1, 2, 3, 4, 5]
    assert out["origins"].tolist() == [10, 9, 8, 7, 6]
    assert (out["mape_trend"] < 1e-6).all()
    assert (out["mape_no_change"] > 0).all()


def test_falls_scenarios_phase_in_rate_reduction():
    bm = pd.DataFrame({"indicator_id": [22401], "area_role": ["Cambridgeshire"], "period_sort": [2024],
                       "count": [2000.0], "denominator": [100000.0]})
    years = range(2025, 2033)
    scen = pd.DataFrame([{"area_name": "Cambridgeshire", "age_group": "Aged 65+", "year": y, "scenario": basis,
                          "population": 100000} for y in years for basis in (TREND, ONS)])
    out = falls_scenarios(bm, scen)
    end = out[out["period"] == "2032/33"].set_index(["population_basis", "scenario"])
    assert end.loc[(ONS, "No change in rate"), "falls_admissions"] == 2000
    assert end.loc[(ONS, "10% lower rate"), "falls_admissions"] == 1800
    assert end.loc[(ONS, "10% lower rate"), "avoided_vs_no_change"] == 200
