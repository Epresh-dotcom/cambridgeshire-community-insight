"""Generate a SYNTHETIC adult social care contacts extract that mimics a line-of-business system.

No real personal data is used. NHS numbers are drawn from the 999 range reserved for testing, and
person identifiers are pseudonymised with a salted hash. Known data quality issues are injected at
controlled rates so the data quality checks in quality.py can be demonstrated and verified.
"""
import hashlib
from datetime import date, timedelta

import numpy as np
import pandas as pd

import config as C

PERIOD_START = date(2024, 4, 1)
PERIOD_END = date(2025, 3, 31)
EXTRACT_DATE = date(2025, 4, 30)
N_PEOPLE = 5200
SALT = "portfolio-demo-salt"

SOURCES = ["Self-referral", "Family/friend", "GP", "Hospital", "Community health", "Police", "Other LA department"]
SOURCE_P = [0.22, 0.20, 0.14, 0.24, 0.10, 0.03, 0.07]
REASONS = ["Physical support", "Sensory support", "Memory and cognition", "Learning disability support",
           "Mental health support", "Social support"]
OUTCOMES = ["Long-term support", "Short-term support to maximise independence", "Universal services/signposting",
            "Ongoing low-level support", "No services provided"]
OUTCOME_P = [0.12, 0.18, 0.38, 0.12, 0.20]
ETHNICITY = ["White British", "White other", "Asian or Asian British", "Black or Black British", "Mixed",
             "Other ethnic group", "Not stated"]


def nhs_check_digit(first9):
    total = sum(int(d) * w for d, w in zip(first9, range(10, 1, -1)))
    check = 11 - (total % 11)
    return 0 if check == 11 else check  # 10 means the number is unusable


def make_nhs_number(rng):
    while True:
        first9 = "999" + "".join(str(d) for d in rng.integers(0, 10, 6))
        check = nhs_check_digit(first9)
        if check != 10:
            return first9 + str(check)


def pseudonymise(value):
    return "P" + hashlib.sha256((SALT + value).encode()).hexdigest()[:10].upper()


def generate(lsoa):
    rng = np.random.default_rng(C.RANDOM_SEED)
    weights = lsoa["pop_65_plus"] * (0.6 + 1.2 * lsoa["opvi_score"] / 100)
    weights = weights / weights.sum()

    # --- people -------------------------------------------------------------
    people = pd.DataFrame({"nhs_number": [make_nhs_number(rng) for _ in range(N_PEOPLE)]}).drop_duplicates()
    n = len(people)
    idx = rng.choice(len(lsoa), size=n, p=weights.to_numpy())
    people["lsoa_code"] = lsoa["lsoa_code"].to_numpy()[idx]
    people["lad_code"] = lsoa["lad_code"].to_numpy()[idx]
    eth_minority = lsoa["pct_ethnic_minority"].to_numpy()[idx] / 100
    older = rng.random(n) < 0.78
    age = np.where(older, 65 + rng.gamma(2.2, 6.0, n), rng.integers(18, 65, n)).clip(18, 104).astype(int)
    people["age_at_start"] = age
    people["date_of_birth"] = [PERIOD_START - timedelta(days=int(a * 365.25 + rng.integers(0, 365))) for a in age]
    people["gender"] = rng.choice(["Female", "Male", "Other/not stated"], n, p=[0.58, 0.41, 0.01])
    is_minority = rng.random(n) < eth_minority * 0.7
    people["ethnicity"] = np.where(
        is_minority,
        rng.choice(ETHNICITY[1:6], n, p=[0.40, 0.25, 0.12, 0.13, 0.10]),
        "White British")
    people["person_id"] = people["nhs_number"].map(pseudonymise)

    # --- contacts (some people have repeat contacts) -------------------------
    repeats = rng.poisson(0.25, n) + 1
    contacts = people.loc[people.index.repeat(repeats)].reset_index(drop=True)
    m = len(contacts)
    days = (PERIOD_END - PERIOD_START).days
    contacts["contact_date"] = [PERIOD_START + timedelta(days=int(d)) for d in rng.integers(0, days + 1, m)]
    lag = rng.exponential(3, m).astype(int)
    late = rng.random(m) < 0.04
    lag[late] = rng.integers(31, 90, late.sum())
    contacts["recorded_date"] = [c + timedelta(days=int(l)) for c, l in zip(contacts["contact_date"], lag)]
    contacts["contact_source"] = rng.choice(SOURCES, m, p=SOURCE_P)
    reason_p = np.where(contacts["age_at_start"].to_numpy()[:, None] >= 65,
                        [0.55, 0.06, 0.20, 0.02, 0.07, 0.10], [0.25, 0.05, 0.03, 0.27, 0.30, 0.10])
    contacts["primary_support_reason"] = [REASONS[rng.choice(6, p=p)] for p in reason_p]
    contacts["outcome"] = rng.choice(OUTCOMES, m, p=OUTCOME_P)
    contacts["team"] = contacts["lad_code"].map(lambda c: f"{C.DISTRICTS[c]['name']} Locality Team")
    contacts.insert(0, "contact_id", [f"C{100000 + i}" for i in range(m)])

    # --- inject data quality issues -----------------------------------------
    def pick(rate, mask=None):
        base = np.ones(m, dtype=bool) if mask is None else mask
        return base & (rng.random(m) < rate)

    fenland = contacts["team"].str.startswith("Fenland").to_numpy()
    hunts = contacts["team"].str.startswith("Huntingdonshire").to_numpy()

    contacts["lsoa_code"] = contacts["lsoa_code"].astype(object)
    contacts.loc[pick(0.02) | pick(0.07, fenland), "lsoa_code"] = None
    bad_fmt = pick(0.005)
    contacts.loc[bad_fmt, "lsoa_code"] = contacts.loc[bad_fmt, "lsoa_code"].str.replace("E01", "E1", regex=False)
    contacts.loc[pick(0.05) | pick(0.12, hunts), "ethnicity"] = None
    contacts["nhs_number"] = contacts["nhs_number"].astype(object)
    bad_nhs = pick(0.01)
    contacts.loc[bad_nhs, "nhs_number"] = contacts.loc[bad_nhs, "nhs_number"].map(
        lambda s: s[:9] + str((int(s[9]) + 1) % 10))
    contacts.loc[pick(0.015), "nhs_number"] = None
    dob_after = pick(0.003)
    contacts.loc[dob_after, "date_of_birth"] = contacts.loc[dob_after, "contact_date"].map(lambda d: d + timedelta(days=400))
    too_old = pick(0.002)
    contacts.loc[too_old, "date_of_birth"] = date(1900, 1, 1)
    future = pick(0.003)
    contacts.loc[future, "contact_date"] = [EXTRACT_DATE + timedelta(days=int(d)) for d in rng.integers(5, 200, future.sum())]
    bad_outcome = pick(0.01)
    contacts.loc[bad_outcome, "outcome"] = rng.choice(["TBC", "?", "See notes"], bad_outcome.sum())
    mismatch = pick(0.015)
    contacts.loc[mismatch, "team"] = rng.choice([f"{d['name']} Locality Team" for d in C.DISTRICTS.values()], mismatch.sum())

    dupes = contacts.sample(frac=0.012, random_state=C.RANDOM_SEED)
    contacts = pd.concat([contacts, dupes], ignore_index=True).sample(frac=1, random_state=1).reset_index(drop=True)

    cols = ["contact_id", "person_id", "nhs_number", "date_of_birth", "gender", "ethnicity", "lsoa_code", "team",
            "contact_date", "recorded_date", "contact_source", "primary_support_reason", "outcome"]
    return contacts[cols]


def main(lsoa=None):
    if lsoa is None:
        lsoa = pd.read_csv(C.PROCESSED / "lsoa_profile.csv")
    df = generate(lsoa)
    out = C.RAW / "synthetic_asc_contacts_2024_25.csv"
    df.to_csv(out, index=False)
    print(f"  synthetic line-of-business extract: {len(df):,} contact records -> {out.name}")
    return df


if __name__ == "__main__":
    main()
