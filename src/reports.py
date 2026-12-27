"""Stakeholder outputs: a briefing note for decision makers (Markdown + HTML) and an Excel scorecard workbook."""
import html
import json
import re
from datetime import date

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import config as C

T = C.OUTPUTS / "tables"
FILLS = {"Better": "D1FAE5", "Similar": "FEF3C7", "Worse": "FEE2E2", "Context": "F3F4F6",
         "Green": "C8E6C9", "Amber": "FFE0B2", "Red": "FFCDD2", "Pass": "C8E6C9", "Review": "FFE0B2"}


# --- Briefing note -----------------------------------------------------------
def briefing_markdown(f, bench, prio):
    b = bench.set_index("indicator_id")
    falls, hip, dementia = b.loc[22401], b.loc[41401], b.loc[92949]
    prio_rows = "\n".join(f"| {r.opvi_rank} | {r.lsoa_name} | {r.urban_rural} | {r.pop_65_plus:,} | {r.main_drivers} |"
                          for r in prio.head(5).itertuples())
    key = bench[bench["vs_england"].isin(["Worse", "Better"])]
    bench_rows = "\n".join(f"| {r.indicator} | {r.period} | {r.cambridgeshire} | {r.england} | {r.rank_in_peer_group} | {r.vs_england} |"
                           for r in key.itertuples())
    fy = f"{f['forecast_to']}/{str(f['forecast_to'] + 1)[2:]}"
    return f"""# Briefing note: older people, deprivation and falls in Cambridgeshire

**Prepared by:** Ebuka Ogbonna, independent analytical portfolio project
**Date:** {date.today():%d %B %Y}
**Status:** Based on published data. Not produced for, or endorsed by, any organisation.

## 1. Purpose

An evidence summary for adult social care and public health planning: where older residents are most likely to need
support, how Cambridgeshire compares with similar councils, and how demand may change by {f['forecast_to']}.

## 2. Key messages

- **Falls are a priority.** Emergency admissions for falls among people aged 65+ ({falls['cambridgeshire']:,.0f} per 100,000) are significantly worse than England ({falls['england']:,.0f}). Cambridgeshire ranks **{falls['rank_in_peer_group']}** in its adult social care peer group, and hip fractures also rank {hip['rank_in_peer_group']}.
- **Demand will grow, most sharply among the oldest.** ONS projects the 65+ population to grow by {f['ons_pop65_growth_pct']}% and the 85+ population by **{f['ons_pop85_growth_pct']}%** by {f['forecast_to']}. A simple trend gives lower figures (+{f['pop65_growth_pct']}% and +{f['pop85_growth_pct']}%), but it cannot see the post-war baby boom reaching 85.
- **Prevention can offset part of the growth.** At today's rate, falls admissions would rise from {f['falls_now']:,} ({f['falls_period']}) to about {f['falls_end_ons']:,} a year by {fy}. A 10% lower admission rate would avoid about {f['falls_avoided_ons_10pct']:,} a year.
- **Deprivation is concentrated in Fenland**, which has {f['fenland_lsoas_nat_most_deprived_20pct']} of the county's {f['lsoas_nat_most_deprived_20pct']} neighbourhoods in England's most deprived 20%. But vulnerability among older people is not only urban: {f['opvi_top_quintile_rural']} of the {f['opvi_top_quintile_total']} highest-priority neighbourhoods are rural.
- **Dementia diagnosis lags.** The estimated rate ({dementia['cambridgeshire']}%) is below England ({dementia['england']}%) and the 66.7% national ambition.

## 3. Evidence

**Priority neighbourhoods.** An exploratory vulnerability index combines seven Census 2021 and IoD 2025 measures for
the county's {f['lsoas']} neighbourhoods (LSOAs). The five highest-scoring are:

| Rank | Neighbourhood | Type | Residents 65+ | Main drivers |
|---|---|---|---|---|
{prio_rows}

The list is stable when any one measure is dropped (at least {f['opvi_min_overlap']:.0f}% overlap). In areas with higher
scores, hip fracture admissions among people aged 65+ are also higher (rho = {f['val_rho_hip']}, an outcome the index does not use),
so the index is useful for prioritising areas. It does not predict individual need.

**Benchmarking.** Indicators where Cambridgeshire differs significantly from England (95% confidence intervals):

| Indicator | Period | Cambs | England | Peer rank | vs England |
|---|---|---|---|---|---|
{bench_rows}

## 4. Recommendations for consideration

1. **Target falls prevention** (strength and balance, home hazard checks, equipment) at the priority neighbourhoods,
   starting with Fenland and the rural areas in the top 20%, and set a measurable target for the admission rate.
2. **Plan on the ONS projection, not the trend**, especially for services used by people aged 85+.
3. **Review the dementia diagnosis pathway** with the Integrated Care Board.
4. **Monitor quarterly.** Add falls admissions and dementia diagnosis to the performance scorecard, benchmarked
   against the peer group, and refresh the neighbourhood list each year.

## 5. Caveats

- Falls admissions are a proxy for potential service need, not a forecast of adult social care referrals.
- The vulnerability index is exploratory and works at area level. IMD measures relative, not absolute, deprivation.
- Census 2021 took place during the COVID-19 pandemic, which may affect the health and travel measures.
"""


def md_to_html(md):
    """Minimal Markdown renderer for headings, lists, tables, bold and italic text."""
    def inline(s):
        s = html.escape(s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
        return re.sub(r"\*(.+?)\*", r"<i>\1</i>", s)

    out, lines, i = [], md.strip().splitlines(), 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            out.append(f"<h{level}>{inline(line[level:].strip())}</h{level}>")
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                if not re.fullmatch(r"\|[-| ]+\|", lines[i]):
                    rows.append([c.strip() for c in lines[i].strip("|").split("|")])
                i += 1
            head = "".join(f"<th>{inline(c)}</th>" for c in rows[0])
            body = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in rows[1:])
            out.append(f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>")
            continue
        elif re.match(r"^(- |\d+\. )", line):
            tag = "ul" if line.startswith("- ") else "ol"
            items = []
            while i < len(lines) and (re.match(r"^(- |\d+\. )", lines[i]) or lines[i].startswith("   ")):
                if lines[i].startswith("   "):
                    items[-1] += " " + lines[i].strip()
                else:
                    items.append(re.sub(r"^(- |\d+\. )", "", lines[i]))
                i += 1
            out.append(f"<{tag}>" + "".join(f"<li>{inline(it)}</li>" for it in items) + f"</{tag}>")
            continue
        elif line.strip():
            para = [line]
            while i + 1 < len(lines) and lines[i + 1].strip() and not re.match(r"^(#|\||- |\d+\. )", lines[i + 1]):
                i += 1
                para.append(lines[i])
            sep = "<br>" if para[0].startswith("**") and ":**" in para[0] else " "
            out.append(f"<p>{sep.join(inline(p) for p in para)}</p>")
        i += 1
    body = "\n".join(out)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Briefing note</title>
<style>body{{font-family:Segoe UI,Arial,sans-serif;max-width:860px;margin:2rem auto;color:#1f2937;line-height:1.55;padding:0 1rem}}
h1{{color:#003b5c;border-bottom:3px solid #00857c;padding-bottom:.4rem}}h2{{color:#005a8c;margin-top:1.6rem}}h3{{color:#00857c}}
table{{border-collapse:collapse;width:100%;font-size:.88rem;margin:.6rem 0}}th,td{{border:1px solid #d1d5db;padding:.35rem .5rem;text-align:left}}
th{{background:#f3f4f6}}li{{margin:.3rem 0}}
@media print{{@page{{size:A4;margin:13mm 15mm}}body{{margin:0;max-width:none;font-size:10pt;line-height:1.4;padding:0}}
h1{{font-size:17pt;margin:0 0 .4rem}}h2{{font-size:12pt;margin:.8rem 0 .3rem}}p,ul,ol{{margin:.3rem 0}}li{{margin:.15rem 0}}
table{{font-size:8.5pt;margin:.3rem 0}}th,td{{padding:.2rem .4rem}}tr,li{{break-inside:avoid}}}}</style></head><body>{body}</body></html>"""


# --- Excel workbook ----------------------------------------------------------
def _autosize(ws, max_width=60):
    for col in ws.columns:
        width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(10, width + 2), max_width)


def _header(ws):
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="003B5C")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.freeze_panes = "B2"


def excel_workbook(f):
    sc = pd.read_csv(T / "district_scorecard.csv", index_col=0)
    st = pd.read_csv(T / "district_scorecard_status.csv", index_col=0)
    bench = pd.read_csv(T / "benchmark_latest.csv").drop(columns=["indicator_id", "polarity", "rank", "group_size"])
    prio = pd.read_csv(T / "priority_lsoas.csv")
    fc = pd.read_csv(T / "population_forecast.csv")
    fc = fc[fc["age_group"] != "All ages"].pivot_table(index=["area_name", "age_group"], columns="year", values="population").reset_index()
    dq = pd.read_csv(C.OUTPUTS / "dq_lob_scorecard.csv")
    pub = pd.read_csv(C.OUTPUTS / "dq_public_data_checks.csv")
    about = pd.DataFrame({"Item": ["Title", "Prepared by", "Prepared", "Geography", "Sources", "Scorecard key", "Notes"],
                          "Detail": ["Cambridgeshire Community Insight - scorecard pack",
                                     "Ebuka Ogbonna, independent analytical portfolio project", f"{date.today():%d %B %Y}",
                                     f"Cambridgeshire County Council area: 5 districts, {f['lsoas']} LSOAs",
                                     "IoD 2025; Census 2021 (Nomis); ONS mid-year estimates and 2022-based projections; "
                                     "OHID Fingertips and Local Health; ONS Open Geography",
                                     "Green = more than 10% better than county; red = more than 10% worse; amber = within 10%",
                                     "Falls admissions are a proxy for potential service need, not a forecast of social care referrals. "
                                     "Data quality sheets for line-of-business data use a SYNTHETIC extract."]})

    out = C.OUTPUTS / "cambridgeshire_scorecard.xlsx"
    with pd.ExcelWriter(out, engine="openpyxl") as xw:
        about.to_excel(xw, sheet_name="About", index=False)
        sc.reset_index().to_excel(xw, sheet_name="District scorecard", index=False)
        bench.to_excel(xw, sheet_name="Benchmarking", index=False)
        prio.to_excel(xw, sheet_name="Priority LSOAs", index=False)
        fc.to_excel(xw, sheet_name="Population forecast", index=False)
        for sheet, table in [("Forecast vs ONS", "forecast_vs_ons_projection"), ("Population scenarios", "population_scenarios"),
                             ("Rolling back-test", "forecast_rolling_backtest"), ("Falls scenarios", "falls_prevention_scenarios"),
                             ("Index validation", "opvi_validation")]:
            pd.read_csv(T / f"{table}.csv").to_excel(xw, sheet_name=sheet, index=False)
        pub.to_excel(xw, sheet_name="DQ - published data", index=False)
        dq.to_excel(xw, sheet_name="DQ - LOB scorecard", index=False)

        wb = xw.book
        for ws in wb.worksheets:
            _header(ws)
            _autosize(ws)
        ws = wb["District scorecard"]
        for r, metric in enumerate(st.index, start=2):
            for c, col in enumerate(st.columns, start=2):
                ws.cell(r, c).fill = PatternFill("solid", fgColor=FILLS[st.loc[metric, col]])
                ws.cell(r, c).number_format = "#,##0.0" if not float(sc.loc[metric, col]).is_integer() else "#,##0"
        ws = wb["Benchmarking"]
        vs_col = list(bench.columns).index("vs_england") + 1
        for r in range(2, ws.max_row + 1):
            cell = ws.cell(r, vs_col)
            if cell.value in FILLS:
                cell.fill = PatternFill("solid", fgColor=FILLS[cell.value])
        for name, col in [("DQ - LOB scorecard", "rag"), ("DQ - published data", "status")]:
            ws = wb[name]
            df = dq if name.endswith("scorecard") else pub
            ci = list(df.columns).index(col) + 1
            for r in range(2, ws.max_row + 1):
                v = ws.cell(r, ci).value
                if v in FILLS:
                    ws.cell(r, ci).fill = PatternFill("solid", fgColor=FILLS[v])
        wb["About"].freeze_panes = None
    return out


def main():
    print("Building reports")
    f = json.loads((C.OUTPUTS / "findings.json").read_text())
    bench = pd.read_csv(T / "benchmark_latest.csv")
    prio = pd.read_csv(T / "priority_lsoas.csv")
    md = briefing_markdown(f, bench, prio)
    (C.OUTPUTS / "briefing_note.md").write_text(md, encoding="utf-8")
    (C.OUTPUTS / "briefing_note.html").write_text(md_to_html(md), encoding="utf-8")
    xlsx = excel_workbook(f)
    print(f"  briefing_note.md/.html and {xlsx.name}")


if __name__ == "__main__":
    main()
