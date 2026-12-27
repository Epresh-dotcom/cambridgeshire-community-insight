"""Extract raw data from public APIs. Downloads are cached in data/raw; pass --refresh to re-download."""
import io
import json
import sys
import time

import pandas as pd
import requests

import config as C

SESSION = requests.Session()
SESSION.headers["User-Agent"] = "cambs-community-insight-portfolio/1.0"


def _get(url, params=None, retries=3, timeout=120):
    for attempt in range(1, retries + 1):
        try:
            r = SESSION.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            return r
        except requests.RequestException as exc:
            if attempt == retries:
                raise
            print(f"  retry {attempt} after error: {exc}")
            time.sleep(2 * attempt)


def _cached(path, refresh):
    if path.exists() and not refresh:
        print(f"  cached: {path.name}")
        return True
    return False


def extract_iod(refresh=False):
    out = C.RAW / "iod2025_file7.csv"
    if _cached(out, refresh):
        return
    out.write_bytes(_get(C.IOD2025_FILE7).content)
    print(f"  saved {out.name}")


def _nomis_dimension(dataset):
    meta = _get(f"{C.NOMIS_API}/{dataset}.def.sdmx.json").json()
    dims = meta["structure"]["keyfamilies"]["keyfamily"][0]["components"]["dimension"]
    return next(d["conceptref"] for d in dims if d["conceptref"] not in {"GEOGRAPHY", "MEASURES", "FREQ"})


def extract_census(refresh=False):
    lsoa_geogs = ",".join(f"{d['nomis_id']}TYPE151" for d in C.DISTRICTS.values())
    for dataset, name in C.CENSUS_TABLES.items():
        out = C.RAW / f"census_{name}.csv"
        if _cached(out, refresh):
            continue
        dim = _nomis_dimension(dataset).lower()
        params = {
            "geography": lsoa_geogs,
            "measures": 20100,
            "select": f"geography_code,geography_name,{dim}_name,obs_value",
        }
        df = pd.read_csv(io.StringIO(_get(f"{C.NOMIS_API}/{dataset}.data.csv", params).text))
        df = df.rename(columns={f"{dim.upper()}_NAME": "CATEGORY"})
        df.to_csv(out, index=False)
        print(f"  saved {out.name} ({len(df):,} rows)")


def extract_population(refresh=False):
    out = C.RAW / "ons_mid_year_estimates.csv"
    if _cached(out, refresh):
        return
    params = {
        "geography": ",".join([*C.DISTRICTS, C.COUNTY_CODE, "E92000001"]),
        "date": ",".join(map(str, C.POP_YEARS)),
        "gender": 0,
        "c_age": ",".join(map(str, C.POP_AGE_CODES)),
        "measures": 20100,
        "select": "date_name,geography_code,geography_name,c_age_name,obs_value",
    }
    df = pd.read_csv(io.StringIO(_get(f"{C.NOMIS_API}/{C.POP_ESTIMATES_DATASET}.data.csv", params).text))
    df.to_csv(out, index=False)
    print(f"  saved {out.name} ({len(df):,} rows)")


def extract_projections(refresh=False):
    out = C.RAW / "ons_snpp_2022.csv"
    if _cached(out, refresh):
        return
    params = {
        "geography": ",".join([*C.DISTRICTS, C.COUNTY_CODE]),
        "gender": 0,
        "c_age": ",".join(map(str, C.POP_AGE_CODES)),
        "measures": 20100,
        "select": "projected_year_name,geography_code,geography_name,c_age_name,obs_value",
    }
    df = pd.read_csv(io.StringIO(_get(f"{C.NOMIS_API}/{C.SNPP_DATASET}.data.csv", params).text))
    df.to_csv(out, index=False)
    print(f"  saved {out.name} ({len(df):,} rows)")


def extract_msoa_validation(refresh=False):
    lookup_out = C.RAW / "lsoa21_msoa21_lookup.csv"
    if not _cached(lookup_out, refresh):
        params = {
            "where": "LAD22CD IN ({})".format(",".join(f"'{c}'" for c in C.DISTRICTS)),
            "outFields": "LSOA21CD,MSOA21CD,MSOA21NM",
            "returnDistinctValues": "true",
            "returnGeometry": "false",
            "f": "json",
        }
        rows = [f["attributes"] for f in _get(C.LSOA_MSOA_LOOKUP, params).json()["features"]]
        pd.DataFrame(rows).to_csv(lookup_out, index=False)
        print(f"  saved {lookup_out.name} ({len(rows)} LSOAs)")

    out = C.RAW / "fingertips_msoa_outcomes.csv"
    if not _cached(out, refresh):
        params = {
            "indicator_ids": ",".join(map(str, C.FT_VALIDATION_INDICATORS)),
            "child_area_type_id": C.FT_MSOA_AREA_TYPE,
            "parent_area_type_id": C.FT_MSOA_PARENT,
        }
        df = pd.read_csv(io.StringIO(_get(f"{C.FINGERTIPS_API}/all_data/csv/by_indicator_id", params, timeout=300).text),
                         low_memory=False)
        df = df[(df["Area Type"] == "MSOA") & df["Parent Code"].isin(list(C.DISTRICTS))]
        df.to_csv(out, index=False)
        print(f"  saved {out.name} ({len(df):,} rows)")


def extract_boundaries(refresh=False):
    out = C.RAW / "lsoa2021_boundaries_cambs.geojson"
    if _cached(out, refresh):
        return
    where = " OR ".join(f"LSOA21NM LIKE '{d['name']} %'" for d in C.DISTRICTS.values())
    params = {
        "where": where,
        "outFields": "LSOA21CD,LSOA21NM,RUC21CD,RUC21NM,Urban_rura,LAT,LONG,Shape__Area",
        "outSR": 4326,
        "f": "geojson",
    }
    gj = _get(C.LSOA_BOUNDARIES, params).json()
    out.write_text(json.dumps(gj))
    print(f"  saved {out.name} ({len(gj['features'])} features)")


def extract_fingertips(refresh=False):
    out = C.RAW / "fingertips_indicators.csv"
    if not _cached(out, refresh):
        params = {
            "indicator_ids": ",".join(map(str, C.FT_INDICATORS)),
            "child_area_type_id": C.FT_AREA_TYPE,
            "parent_area_type_id": C.FT_PARENT_ENGLAND,
        }
        r = _get(f"{C.FINGERTIPS_API}/all_data/csv/by_indicator_id", params, timeout=300)
        out.write_bytes(r.content)
        print(f"  saved {out.name}")

    peers_out = C.RAW / "asc_peer_group.csv"
    if not _cached(peers_out, refresh):
        params = {"parent_area_code": f"nn-{C.FT_PEER_GROUP_TYPE}-{C.COUNTY_CODE}", "area_type_id": C.FT_AREA_TYPE}
        peers = pd.DataFrame(_get(f"{C.FINGERTIPS_API}/areas/by_parent_area_code", params).json())
        peers[["Code", "Name"]].to_csv(peers_out, index=False)
        print(f"  saved {peers_out.name} ({len(peers)} peers)")


def main(refresh=False):
    print("Extracting raw data")
    for step in (extract_iod, extract_census, extract_population, extract_projections, extract_boundaries,
                 extract_fingertips, extract_msoa_validation):
        print(f"- {step.__name__}")
        step(refresh)


if __name__ == "__main__":
    main(refresh="--refresh" in sys.argv)
