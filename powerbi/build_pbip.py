"""Generate a Power BI Project (PBIP: TMDL semantic model + PBIR report) from the pipeline outputs.

Open powerbi/CambridgeshireInsight.pbip in Power BI Desktop, click Refresh to load the data, then File > Save as
to produce a .pbix. Re-run this script after `py run_all.py` if tables or columns change.
"""
import json
import shutil
import sys
import uuid
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import config as C  # noqa: E402

NAME = "CambridgeshireInsight"
HERE = Path(__file__).resolve().parent
SM = HERE / f"{NAME}.SemanticModel"
RPT = HERE / f"{NAME}.Report"
SCHEMA = "https://developer.microsoft.com/json-schemas/fabric"
VISUAL_V, PAGE_V, REPORT_V = "2.4.0", "2.0.0", "3.0.0"
NAVY, BLUE, TEAL = "#003B5C", "#005A8C", "#00857C"


def guid(*parts):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "cambs-insight/" + "/".join(map(str, parts))))


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(path, obj):
    write(path, json.dumps(obj, indent=2))


# --- Semantic model -------------------------------------------------------------------------------------------------
# name: (relative CSV path, text columns, extra M steps applied after typing)
TABLES = {
    "dim_district": ("data/processed/powerbi/dim_district.csv", {"lad_code", "lad_name"},
                     ['Typed = Table.SelectRows(Typed0, each [lad_code] <> "E10000003")']),
    "dim_lsoa": ("data/processed/powerbi/dim_lsoa.csv", {"lsoa_code", "lsoa_name", "lad_code", "ruc_code", "ruc_name", "urban_rural"}, []),
    "fact_lsoa_profile": ("data/processed/powerbi/fact_lsoa_profile.csv", {"lsoa_code"},
                          ['Typed = Table.AddColumn(Typed0, "opvi_band", each "Q" & Text.From([opvi_quintile]) & '
                           '(if [opvi_quintile] = 1 then " (most vulnerable)" else if [opvi_quintile] = 5 then " (least vulnerable)" else ""), type text)']),
    "dim_indicator": ("data/processed/powerbi/dim_indicator.csv", {"indicator_short", "indicator_name"}, []),
    "fact_benchmark": ("data/processed/powerbi/fact_benchmark.csv", {"area_code", "area_name", "area_role", "period", "value_note"}, []),
    "population_scenarios": ("outputs/tables/population_scenarios.csv", {"area_name", "age_group", "scenario"}, []),
    "falls_scenarios": ("outputs/tables/falls_prevention_scenarios.csv", {"period", "population_basis", "scenario"}, []),
    "falls_history": ("outputs/tables/falls_demand_projection.csv", {"period", "type"},
                      ['Typed = Table.SelectRows(Typed0, each [type] = "Actual (OHID)")']),
    "dq_rules": ("outputs/dq_lob_scorecard.csv", {"dimension", "field", "rule", "rag"}, []),
    "dq_by_team": ("outputs/dq_lob_by_team.csv", {"dimension", "field", "rule"},
                   ['Typed = Table.UnpivotOtherColumns(Typed0, {"dimension", "field", "rule"}, "team", "pct_passing")']),
    "index_validation": ("outputs/tables/opvi_validation.csv", {"outcome", "period", "rho_95ci"}, []),
}
UNPIVOTED = {"dq_by_team": {"team": "string", "pct_passing": "double"}}
DERIVED = {"fact_lsoa_profile": {"opvi_band": "string"}}
INT_COLUMNS = {"indicator_id", "polarity", "period_sort", "year", "imd_decile", "opvi_quintile", "opvi_rank",
               "nat_most_deprived_20pct", "msoas", "records_checked", "records_failing"}
SORT_BY = {("fact_benchmark", "period"): "period_sort"}

MEASURES = {
    "fact_lsoa_profile": [
        ("Population", "SUM ( fact_lsoa_profile[census_pop_2021] )", "#,0"),
        ("Pop 65+", "SUM ( fact_lsoa_profile[pop_65_plus] )", "#,0"),
        ("Pop 85+", "SUM ( fact_lsoa_profile[pop_85_plus] )", "#,0"),
        ("% Aged 65+", "DIVIDE ( [Pop 65+], [Population] )", "0.0%"),
        ("LSOAs", "COUNTROWS ( fact_lsoa_profile )", "#,0"),
        ("LSOAs in Most Deprived 20%", "CALCULATE ( [LSOAs], fact_lsoa_profile[nat_most_deprived_20pct] = 1 )", "#,0"),
        ("LSOAs in OPVI Top Quintile", "CALCULATE ( [LSOAs], fact_lsoa_profile[opvi_quintile] = 1 )", "#,0"),
        ("IMD Score (pop-weighted)",
         "DIVIDE (\n    SUMX ( fact_lsoa_profile, fact_lsoa_profile[imd_score] * fact_lsoa_profile[census_pop_2021] ),\n    [Population]\n)", "0.0"),
        ("Avg OPVI Score", "AVERAGE ( fact_lsoa_profile[opvi_score] )", "0"),
        ("Longitude", "AVERAGEX ( fact_lsoa_profile, RELATED ( dim_lsoa[lon] ) )", "0.000"),
        ("Latitude", "AVERAGEX ( fact_lsoa_profile, RELATED ( dim_lsoa[lat] ) )", "0.000"),
    ],
    "fact_benchmark": [
        ("Latest Period",
         "CALCULATE (\n    MAX ( fact_benchmark[period_sort] ),\n"
         "    REMOVEFILTERS ( fact_benchmark[area_name], fact_benchmark[area_code], fact_benchmark[period], fact_benchmark[period_sort] ),\n"
         '    fact_benchmark[area_role] = "Cambridgeshire"\n)', "0"),
        ("Latest Value",
         "VAR P = [Latest Period]\nRETURN\n    IF ( HASONEVALUE ( dim_indicator[indicator_id] ),\n"
         "        CALCULATE ( AVERAGE ( fact_benchmark[value] ), fact_benchmark[period_sort] = P ) )", "#,0.0"),
        ("Cambs Value", 'CALCULATE ( AVERAGE ( fact_benchmark[value] ), fact_benchmark[area_role] = "Cambridgeshire" )', "#,0.0"),
        ("England Value", 'CALCULATE ( AVERAGE ( fact_benchmark[value] ), fact_benchmark[area_role] = "England" )', "#,0.0"),
        ("Peer Median Value", 'CALCULATE ( MEDIAN ( fact_benchmark[value] ), fact_benchmark[area_role] = "Peer" )', "#,0.0"),
        ("Cambs Latest Value", 'VAR P = [Latest Period]\nRETURN CALCULATE ( [Cambs Value], fact_benchmark[period_sort] = P )', "#,0.0"),
        ("England Latest Value", 'VAR P = [Latest Period]\nRETURN CALCULATE ( [England Value], fact_benchmark[period_sort] = P )', "#,0.0"),
        ("Peer Median Latest", 'VAR P = [Latest Period]\nRETURN CALCULATE ( [Peer Median Value], fact_benchmark[period_sort] = P )', "#,0.0"),
        ("Latest Period Label",
         'VAR P = [Latest Period]\nRETURN CALCULATE ( MAX ( fact_benchmark[period] ), fact_benchmark[period_sort] = P )', None),
        ("Cambs vs England",
         "VAR P = [Latest Period]\n"
         'VAR Lci = CALCULATE ( AVERAGE ( fact_benchmark[lci95] ), fact_benchmark[area_role] = "Cambridgeshire", fact_benchmark[period_sort] = P )\n'
         'VAR Uci = CALCULATE ( AVERAGE ( fact_benchmark[uci95] ), fact_benchmark[area_role] = "Cambridgeshire", fact_benchmark[period_sort] = P )\n'
         "VAR Eng = [England Latest Value]\nVAR Pol = SELECTEDVALUE ( dim_indicator[polarity] )\nRETURN\n"
         'SWITCH ( TRUE (),\n    ISBLANK ( Lci ) || ISBLANK ( Eng ), "Not tested",\n    Lci > Eng, IF ( Pol = 1, "Better", "Worse" ),\n'
         '    Uci < Eng, IF ( Pol = 1, "Worse", "Better" ),\n    "Similar"\n)', None),
        ("Rank in Peer Group",
         "VAR P = [Latest Period]\nVAR Pol = SELECTEDVALUE ( dim_indicator[polarity] )\nVAR Mine = [Cambs Latest Value]\n"
         'VAR Areas = CALCULATETABLE ( VALUES ( fact_benchmark[area_code] ), fact_benchmark[area_role] <> "England", fact_benchmark[period_sort] = P )\n'
         "VAR Better = COUNTROWS ( FILTER ( Areas,\n"
         "    CALCULATE ( AVERAGE ( fact_benchmark[value] ), fact_benchmark[period_sort] = P ) * Pol > Mine * Pol ) )\n"
         'RETURN IF ( NOT ISBLANK ( Mine ), FORMAT ( Better + 1, "0" ) & " of " & FORMAT ( COUNTROWS ( Areas ), "0" ) )', None),
    ],
    "population_scenarios": [("Scenario Population", "SUM ( population_scenarios[population] )", "#,0")],
    "falls_scenarios": [
        ("Projected Falls Admissions", "SUM ( falls_scenarios[falls_admissions] )", "#,0"),
        ("Admissions Avoided", "SUM ( falls_scenarios[avoided_vs_no_change] )", "#,0"),
    ],
    "falls_history": [("Falls Admissions", "SUM ( falls_history[falls_admissions] )", "#,0")],
    "dq_rules": [("Rule % Passing", "AVERAGE ( dq_rules[pct_passing] )", "0.0"),
                 ("Records Checked", "MAX ( dq_rules[records_checked] )", "#,0")],
    "dq_by_team": [("Team % Passing", "AVERAGE ( dq_by_team[pct_passing] )", "0.0")],
}
RELATIONSHIPS = [("dim_lsoa", "lad_code", "dim_district", "lad_code"),
                 ("fact_lsoa_profile", "lsoa_code", "dim_lsoa", "lsoa_code"),
                 ("fact_benchmark", "indicator_id", "dim_indicator", "indicator_id")]


def column_types(table, rel_path, text_cols):
    df = pd.read_csv(C.ROOT / rel_path, nrows=500)
    types = {}
    for col, dtype in df.dtypes.items():
        if col in text_cols or dtype == object or str(dtype).startswith("str"):
            types[col] = "string"
        elif col in INT_COLUMNS or pd.api.types.is_integer_dtype(dtype):
            types[col] = "int64"
        else:
            types[col] = "double"
    if table in UNPIVOTED:
        types = {c: t for c, t in types.items() if c in {"dimension", "field", "rule"}} | UNPIVOTED[table]
    return types | DERIVED.get(table, {})


def quote(name):
    return name if name.replace("_", "").isalnum() else "'" + name.replace("'", "''") + "'"


def m_query(table, rel_path, raw_types, steps):
    m_type = {"string": "type text", "int64": "Int64.Type", "double": "type number"}
    typed = ", ".join(f'{{"{c}", {m_type[t]}}}' for c, t in raw_types.items())
    lines = [
        "let",
        f'    Source = Csv.Document(File.Contents(ProjectFolder & "{rel_path.replace("/", chr(92))}"), '
        '[Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),',
        "    Promoted = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),",
        f'    {"Typed0" if steps else "Typed"} = Table.TransformColumnTypes(Promoted, {{{typed}}}, "en-GB"){"," if steps else ""}',
    ]
    lines += [f"    {s}," for s in steps[:-1]] + ([f"    {steps[-1]}"] if steps else [])
    lines += ["in", "    Typed"]
    return lines


def table_tmdl(table, rel_path, text_cols, steps):
    types = column_types(table, rel_path, text_cols)
    raw = pd.read_csv(C.ROOT / rel_path, nrows=500)
    raw_types = {c: ("string" if c in text_cols or types.get(c) == "string" else types.get(c, "double"))
                 for c in raw.columns}
    out = [f"table {table}", f"\tlineageTag: {guid(table)}", ""]
    for name, expr, fmt in MEASURES.get(table, []):
        expr_lines = expr.split("\n")
        if len(expr_lines) == 1:
            out.append(f"\tmeasure {quote(name)} = {expr}")
        else:
            out.append(f"\tmeasure {quote(name)} =")
            out += [f"\t\t\t{line}" for line in expr_lines]
        if fmt:
            out.append(f"\t\tformatString: {fmt}")
        out += [f"\t\tlineageTag: {guid(table, 'measure', name)}", ""]
    for col, dtype in types.items():
        summarize = "sum" if dtype != "string" and col not in INT_COLUMNS and not col.endswith(("_code", "_rank", "_decile")) else "none"
        if col in {"lat", "lon", "opvi_score", "imd_score", "value", "lci95", "uci95", "pct_passing", "rate_per_100k"} or col.startswith(("pct_", "spearman", "mean_")):
            summarize = "none"
        out += [f"\tcolumn {quote(col)}", f"\t\tdataType: {dtype}"]
        if dtype == "double":
            out.append("\t\tformatString: 0.0")
        elif dtype == "int64":
            out.append("\t\tformatString: 0")
        if col == "lat":
            out.append("\t\tdataCategory: Latitude")
        if col == "lon":
            out.append("\t\tdataCategory: Longitude")
        out += [f"\t\tlineageTag: {guid(table, col)}", f"\t\tsummarizeBy: {summarize}", f"\t\tsourceColumn: {col}"]
        if (table, col) in SORT_BY:
            out.append(f"\t\tsortByColumn: {SORT_BY[(table, col)]}")
        out += ["", "\t\tannotation SummarizationSetBy = Automatic", ""]
    out += [f"\tpartition {table} = m", "\t\tmode: import", "\t\tsource ="]
    out += [f"\t\t\t\t{line}" for line in m_query(table, rel_path, raw_types, steps)]
    out += ["", "\tannotation PBI_ResultType = Table", ""]
    return "\n".join(out)


def build_semantic_model():
    defn = SM / "definition"
    write(defn / "database.tmdl", "database\n\tcompatibilityLevel: 1567\n")
    order = json.dumps(["ProjectFolder", *TABLES])
    write(defn / "model.tmdl", "\n".join([
        "model Model", "\tculture: en-GB", "\tdefaultPowerBIDataSourceVersion: powerBI_V3", "\tsourceQueryCulture: en-GB",
        "\tdataAccessOptions", "\t\tlegacyRedirects", "\t\treturnErrorValuesAsNull", "",
        f"annotation PBI_QueryOrder = {order}", "", "annotation __PBI_TimeIntelligenceEnabled = 0", "",
        *[f"ref table {t}" for t in TABLES], ""]))
    folder = str(C.ROOT).rstrip("\\") + "\\"
    write(defn / "expressions.tmdl", "\n".join([
        f'expression ProjectFolder = "{folder}" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]',
        f"\tlineageTag: {guid('ProjectFolder')}", "", "\tannotation PBI_ResultType = Text", ""]))
    rels = []
    for ft, fc, tt, tc in RELATIONSHIPS:
        rels += [f"relationship {guid('rel', ft, fc)}", f"\tfromColumn: {ft}.{fc}", f"\ttoColumn: {tt}.{tc}", ""]
    write(defn / "relationships.tmdl", "\n".join(rels))
    for table, (rel_path, text_cols, steps) in TABLES.items():
        write(defn / "tables" / f"{table}.tmdl", table_tmdl(table, rel_path, text_cols, steps))
    write_json(SM / "definition.pbism", {"$schema": f"{SCHEMA}/item/semanticModel/definitionProperties/1.0.0/schema.json",
                                         "version": "4.0", "settings": {}})
    write_json(SM / ".platform", {"$schema": f"{SCHEMA}/gitIntegration/platformProperties/2.0.0/schema.json",
                                  "metadata": {"type": "SemanticModel", "displayName": NAME},
                                  "config": {"version": "2.0", "logicalId": guid("semanticmodel")}})


# --- Report helpers -------------------------------------------------------------------------------------------------
def lit(v):
    if isinstance(v, bool):
        return {"expr": {"Literal": {"Value": "true" if v else "false"}}}
    if isinstance(v, (int, float)):
        return {"expr": {"Literal": {"Value": f"{v}D"}}}
    return {"expr": {"Literal": {"Value": "'" + str(v).replace("'", "''") + "'"}}}


def col(entity, prop):
    return {"Column": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def meas(entity, prop):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": entity}}, "Property": prop}}


def named(field, display):
    return {**field, "displayName": display}


def proj(field):
    field = dict(field)
    display = field.pop("displayName", None)
    kind = "Column" if "Column" in field else "Measure"
    entity, prop = field[kind]["Expression"]["SourceRef"]["Entity"], field[kind]["Property"]
    out = {"field": field, "queryRef": f"{entity}.{prop}", "nativeQueryRef": prop}
    if display:
        out["displayName"] = display
    return out


def series_colours(field, colours):
    return [{"properties": {"fill": {"solid": {"color": lit(c)}}},
             "selector": {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": field,
                                                               "Right": {"Literal": {"Value": "'" + v + "'"}}}}}]}}
            for v, c in colours.items()]


NO_TOTALS = {"total": [{"properties": {"totals": lit(False)}}]}
HIDDEN_AXES = {ax: [{"properties": {"show": lit(False), "showAxisTitle": lit(False)}}] for ax in ("valueAxis", "categoryAxis")}


def in_filter(entity, prop, values):
    return {"Version": 2, "From": [{"Name": "t", "Entity": entity, "Type": 0}],
            "Where": [{"Condition": {"In": {
                "Expressions": [{"Column": {"Expression": {"SourceRef": {"Source": "t"}}, "Property": prop}}],
                "Values": [[{"Literal": {"Value": "'" + v + "'"}}] for v in values]}}}]}


def title(text):
    return {"title": [{"properties": {"show": lit(True), "text": lit(text), "fontColor": {"solid": {"color": lit(NAVY)}},
                                      "fontSize": lit(12)}}]}


class Page:
    def __init__(self, name, display):
        self.name, self.display, self.visuals, self.filters = name, display, [], []

    def add(self, x, y, w, h, visual_type, roles=None, ttl=None, objects=None, sort=None, extra=None):
        vname = guid(self.name, len(self.visuals))[:20].replace("-", "")
        visual = {"visualType": visual_type}
        if roles:
            visual["query"] = {"queryState": {role: {"projections": [proj(f) for f in fields]} for role, fields in roles.items()}}
            if sort:
                field, direction = sort
                visual["query"]["sortDefinition"] = {"sort": [{"field": field, "direction": direction}], "isDefaultSort": False}
        if objects:
            visual["objects"] = objects
        if ttl:
            visual["visualContainerObjects"] = title(ttl)
        visual["drillFilterOtherVisuals"] = True
        if extra:
            visual.update(extra)
        self.visuals.append((vname, {
            "$schema": f"{SCHEMA}/item/report/definition/visualContainer/{VISUAL_V}/schema.json",
            "name": vname, "position": {"x": x, "y": y, "z": len(self.visuals) * 1000, "height": h, "width": w,
                                        "tabOrder": len(self.visuals) * 1000},
            "visual": visual}))
        return vname

    def text(self, x, y, w, h, runs):
        paragraphs = [{"textRuns": [{"value": t, "textStyle": style}]} for t, style in runs]
        return self.add(x, y, w, h, "textbox", objects={"general": [{"properties": {"paragraphs": paragraphs}}]})

    def card(self, x, y, w, h, field, label):
        return self.add(x, y, w, h, "card", {"Values": [field]}, ttl=label,
                        objects={"labels": [{"properties": {"color": {"solid": {"color": lit(NAVY)}}, "fontSize": lit(26)}}],
                                 "categoryLabels": [{"properties": {"show": lit(False)}}]})

    def slicer(self, x, y, w, h, field, label, default=None, single=False):
        objects = {"data": [{"properties": {"mode": lit("Dropdown")}}],
                   "header": [{"properties": {"show": lit(False)}}]}
        if single:
            objects["selection"] = [{"properties": {"singleSelect": lit(True)}}]
        if default:
            entity, prop = field["Column"]["Expression"]["SourceRef"]["Entity"], field["Column"]["Property"]
            objects["general"] = [{"properties": {"filter": {"filter": in_filter(entity, prop, [default])}}}]
        return self.add(x, y, w, h, "slicer", {"Values": [field]}, ttl=label, objects=objects)

    def header(self, heading, sub):
        self.text(20, 4, 1240, 74, [(heading, {"fontWeight": "bold", "fontSize": "18pt", "color": NAVY}),
                                    (sub, {"fontSize": "10pt", "color": "#4B5563"})])


def build_pages():
    D, L, F, B, I = "dim_district", "dim_lsoa", "fact_lsoa_profile", "fact_benchmark", "dim_indicator"
    pages = []

    p = Page("overview", "Overview")
    p.header("Cambridgeshire Community Insight",
             "Deprivation, ageing and vulnerability across 395 neighbourhoods (LSOAs). Independent analysis of open data.")
    for i, (m, label) in enumerate([("Population", "Residents (Census 2021)"), ("% Aged 65+", "Aged 65+"),
                                    ("LSOAs in Most Deprived 20%", "LSOAs in England's most deprived 20%"),
                                    ("LSOAs in OPVI Top Quintile", "LSOAs in most vulnerable 20% (older people)")]):
        p.card(20 + i * 250, 86, 236, 110, meas(F, m), label)
    p.slicer(1030, 86, 230, 110, col(D, "lad_name"), "District")
    p.add(20, 214, 610, 486, "clusteredBarChart", {"Category": [col(D, "lad_name")], "Y": [meas(F, "IMD Score (pop-weighted)")]},
          "IMD 2025 score by district (population-weighted, higher = more deprived)",
          sort=(meas(F, "IMD Score (pop-weighted)"), "Descending"))
    p.add(650, 214, 610, 486, "clusteredColumnChart", {"Category": [col(D, "lad_name")], "Y": [meas(F, "LSOAs in OPVI Top Quintile")]},
          "Neighbourhoods in the county's most vulnerable 20% for older people",
          sort=(meas(F, "LSOAs in OPVI Top Quintile"), "Descending"))
    pages.append(p)

    p = Page("neighbourhoods", "Neighbourhoods")
    p.header("Where are older residents most vulnerable?",
             "Older People Vulnerability Index (OPVI): an exploratory tool for prioritising areas, not a predictor of individual need.")
    p.slicer(20, 80, 300, 70, col(D, "lad_name"), "District")
    p.slicer(330, 80, 300, 70, col(L, "urban_rural"), "Urban or rural")
    p.add(20, 160, 610, 545, "scatterChart",
          {"Category": [col(L, "lsoa_name")], "Series": [named(col(F, "opvi_band"), "Vulnerability quintile")],
           "X": [meas(F, "Longitude")], "Y": [meas(F, "Latitude")]},
          "Neighbourhood map: each dot is an LSOA, coloured by vulnerability quintile",
          objects={**HIDDEN_AXES, "legend": [{"properties": {"show": lit(True), "position": lit("Bottom")}}],
                   "dataPoint": series_colours(col(F, "opvi_band"), {
                       "Q1 (most vulnerable)": "#B91C1C", "Q2": "#F97316", "Q3": "#FACC15",
                       "Q4": "#60A5FA", "Q5 (least vulnerable)": "#1E3A8A"})})
    p.add(650, 80, 610, 390, "tableEx",
          {"Values": [named(col(L, "lsoa_name"), "Neighbourhood (LSOA)"), named(col(L, "urban_rural"), "Urban/rural"),
                      named(col(F, "opvi_score"), "OPVI score"), named(col(F, "imd_decile"), "IMD decile"),
                      named(col(F, "pop_65_plus"), "Residents 65+")]},
          "Priority neighbourhoods (highest vulnerability first)", sort=(col(F, "opvi_score"), "Descending"),
          objects=NO_TOTALS)
    p.add(650, 485, 610, 220, "tableEx",
          {"Values": [named(col("index_validation", c), n) for c, n in (
              ("outcome", "Independent outcome"), ("spearman_rho_opvi", "Correlation with OPVI"),
              ("rho_95ci", "95% CI"), ("spearman_rho_imd_only", "Correlation with IMD alone"))]},
          "Validation: correlation with outcomes the index does not use (MSOA level)", objects=NO_TOTALS)
    pages.append(p)

    p = Page("benchmarking", "Benchmarking")
    p.header("How does Cambridgeshire compare?",
             "OHID Fingertips indicators against England and the NHS England adult social care peer group (16 councils).")
    p.slicer(20, 80, 400, 70, col(I, "indicator_short"), "Indicator", default="Falls admissions 65+ (per 100k)", single=True)
    p.add(20, 160, 500, 545, "clusteredBarChart", {"Category": [col(B, "area_name")], "Y": [meas(B, "Latest Value")]},
          "Latest value by council (Cambridgeshire, peers and England)", sort=(meas(B, "Latest Value"), "Descending"))
    p.add(540, 80, 720, 300, "lineChart",
          {"Category": [col(B, "period")], "Y": [named(meas(B, "Cambs Value"), "Cambridgeshire"),
                                                 named(meas(B, "England Value"), "England"),
                                                 named(meas(B, "Peer Median Value"), "Peer median")]},
          "Trend: Cambridgeshire, England and peer median")
    summary = p.add(540, 395, 720, 310, "tableEx",
                    {"Values": [named(col(I, "indicator_short"), "Indicator"), named(meas(B, "Latest Period Label"), "Period"),
                                named(meas(B, "Cambs Latest Value"), "Cambs"), named(meas(B, "England Latest Value"), "England"),
                                named(meas(B, "Peer Median Latest"), "Peer median"), named(meas(B, "Rank in Peer Group"), "Peer rank"),
                                named(meas(B, "Cambs vs England"), "vs England")]},
                    "All indicators: latest position (significance from 95% confidence intervals)", objects=NO_TOTALS)
    p.interactions = [(p.visuals[1][0], summary)]
    pages.append(p)

    p = Page("forecast", "Forecast and demand")
    p.header("An ageing county: population scenarios and falls demand",
             "Plan on the ONS 2022-based projection; the linear trend is a conservative lower estimate. "
             "Falls admissions are a proxy for potential need, not a forecast of social care referrals.")
    p.slicer(20, 80, 300, 70, col("population_scenarios", "area_name"), "Area", default="Cambridgeshire", single=True)
    p.slicer(330, 80, 300, 70, col("population_scenarios", "age_group"), "Age group", default="Aged 65+", single=True)
    p.add(20, 160, 610, 545, "lineChart",
          {"Category": [col("population_scenarios", "year")], "Y": [meas("population_scenarios", "Scenario Population")],
           "Series": [col("population_scenarios", "scenario")]},
          f"Population scenarios to {C.FORECAST_TO}")
    p.slicer(650, 80, 610, 70, col("falls_scenarios", "population_basis"), "Population basis for falls projection",
             default="ONS 2022-based projection", single=True)
    p.add(650, 160, 610, 260, "clusteredColumnChart",
          {"Category": [col("falls_history", "period")], "Y": [meas("falls_history", "Falls Admissions")]},
          "Emergency admissions for falls, aged 65+ (actual, OHID)")
    p.add(650, 435, 610, 270, "lineChart",
          {"Category": [col("falls_scenarios", "period")], "Y": [meas("falls_scenarios", "Projected Falls Admissions")],
           "Series": [col("falls_scenarios", "scenario")]},
          "Projected falls admissions under prevention scenarios")
    pages.append(p)

    p = Page("dataquality", "Data quality")
    p.header("Line-of-business data quality (synthetic extract)",
             "12 rules across completeness, validity, consistency, timeliness and uniqueness. RAG: green 98%+, amber 95%+.")
    p.card(20, 80, 300, 100, meas("dq_rules", "Records Checked"), "Records checked")
    p.add(20, 195, 610, 510, "clusteredBarChart", {"Category": [col("dq_rules", "rule")], "Y": [meas("dq_rules", "Rule % Passing")]},
          "% of records passing each rule (axis starts at 90%)", sort=(meas("dq_rules", "Rule % Passing"), "Ascending"),
          objects={"valueAxis": [{"properties": {"start": lit(90)}}]})
    p.add(650, 80, 610, 625, "pivotTable",
          {"Rows": [col("dq_by_team", "rule")], "Columns": [col("dq_by_team", "team")], "Values": [meas("dq_by_team", "Team % Passing")]},
          "% passing by team: problems hidden by the county average")
    pages.append(p)
    return pages


def build_report(pages):
    defn = RPT / "definition"
    theme = {"name": "Cambridgeshire Insight", "dataColors": [BLUE, TEAL, "#C2410C", "#7C3AED", "#B45309", "#65A30D", "#DC2626", "#6B7280"],
             "background": "#FFFFFF", "foreground": "#1F2937", "tableAccent": TEAL}
    write_json(RPT / "StaticResources" / "RegisteredResources" / "CambsTheme.json", theme)
    write_json(defn / "version.json", {"$schema": f"{SCHEMA}/item/report/definition/versionMetadata/1.0.0/schema.json", "version": "2.0.0"})
    write_json(defn / "report.json", {
        "$schema": f"{SCHEMA}/item/report/definition/report/{REPORT_V}/schema.json",
        "themeCollection": {"customTheme": {"name": "CambsTheme.json", "type": "RegisteredResources",
                                            "reportVersionAtImport": {"visual": VISUAL_V, "page": PAGE_V, "report": REPORT_V}}},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": "CambsTheme.json", "path": "CambsTheme.json", "type": "CustomTheme"}]}],
    })
    write_json(defn / "pages" / "pages.json", {"$schema": f"{SCHEMA}/item/report/definition/pagesMetadata/1.0.0/schema.json",
                                               "pageOrder": [p.name for p in pages], "activePageName": pages[0].name})
    for p in pages:
        page = {"$schema": f"{SCHEMA}/item/report/definition/page/{PAGE_V}/schema.json", "name": p.name,
                "displayName": p.display, "displayOption": "FitToPage", "height": 720, "width": 1280}
        if getattr(p, "interactions", None):
            page["visualInteractions"] = [{"source": s, "target": t, "type": "NoFilter"} for s, t in p.interactions]
        write_json(defn / "pages" / p.name / "page.json", page)
        for vname, visual in p.visuals:
            write_json(defn / "pages" / p.name / "visuals" / vname / "visual.json", visual)
    write_json(RPT / "definition.pbir", {"$schema": f"{SCHEMA}/item/report/definitionProperties/2.0.0/schema.json",
                                         "version": "4.0", "datasetReference": {"byPath": {"path": f"../{NAME}.SemanticModel"}}})
    write_json(RPT / ".platform", {"$schema": f"{SCHEMA}/gitIntegration/platformProperties/2.0.0/schema.json",
                                   "metadata": {"type": "Report", "displayName": NAME},
                                   "config": {"version": "2.0", "logicalId": guid("report")}})
    write_json(HERE / f"{NAME}.pbip", {"$schema": f"{SCHEMA}/pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
                                       "artifacts": [{"report": {"path": f"{NAME}.Report"}}],
                                       "settings": {"enableAutoRecovery": True}})


def main():
    for d in (SM, RPT):
        if d.exists():
            shutil.rmtree(d)
    build_semantic_model()
    pages = build_pages()
    build_report(pages)
    write(HERE / "measures.dax", "// Generated by build_pbip.py from the semantic model definition.\n\n" + "\n".join(
        f"// ===== {table} =====\n" + "\n\n".join(f"{name} =\n{expr}" for name, expr, _ in measures) + "\n"
        for table, measures in MEASURES.items()))
    print(f"Power BI project -> {HERE / (NAME + '.pbip')} ({len(TABLES)} tables, "
          f"{sum(len(v) for v in MEASURES.values())} measures, {len(pages)} pages, {sum(len(p.visuals) for p in pages)} visuals)")


if __name__ == "__main__":
    main()
