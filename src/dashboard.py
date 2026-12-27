"""Build a single-file interactive HTML dashboard (Plotly) from the processed data and analysis tables."""
import json
from datetime import date

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

import config as C
from analysis import FASTEST, ONS, SLOWEST, TREND

T = C.OUTPUTS / "tables"
NAVY, BLUE, TEAL, GREY = "#003b5c", "#005a8c", "#00857c", "#9ca3af"
DISTRICT_COLOURS = dict(zip([d["name"] for d in C.DISTRICTS.values()],
                            ["#1b6ca8", "#00857c", "#c2410c", "#7c3aed", "#b45309"]))
STATUS_COLOURS = {"Better": "#d1fae5", "Similar": "#fef3c7", "Worse": "#fee2e2", "Context": "#f3f4f6"}
MAP_CENTER = {"lat": 52.38, "lon": 0.02}
_first_fig = True


def to_div(fig, height=None):
    global _first_fig
    m = fig.layout.margin
    fig.update_layout(template="plotly_white", font_family="Segoe UI, Arial, sans-serif",
                      margin=dict(l=10, r=10, t=m.t or 50, b=m.b or 10), **({"height": height} if height else {}))
    html = fig.to_html(full_html=False, include_plotlyjs="cdn" if _first_fig else False,
                       config={"displaylogo": False, "responsive": True})
    _first_fig = False
    return html


def dropdown(fig, labels, traces_per_option):
    total = len(labels) * traces_per_option
    buttons = []
    for i, label in enumerate(labels):
        vis = [False] * total
        vis[i * traces_per_option:(i + 1) * traces_per_option] = [True] * traces_per_option
        buttons.append(dict(label=label, method="update", args=[{"visible": vis}, {"title.text": label}]))
    fig.update_layout(updatemenus=[dict(buttons=buttons, x=0, y=1.02, xanchor="left", yanchor="bottom",
                                        direction="down", bgcolor="#f3f4f6")],
                      title=dict(text=labels[0], y=0.98, yanchor="top", font_size=15))
    fig.update_layout(margin_t=120)
    for j, tr in enumerate(fig.data):
        tr.visible = j < traces_per_option


def static_map(lsoa, geo, column, title, cmap, discrete=False):
    """Matplotlib rendering of an LSOA map as a base64 PNG, shown in place of the interactive map when printing."""
    import base64
    import io

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection
    from matplotlib.colors import BoundaryNorm, ListedColormap, Normalize

    values = lsoa.set_index("lsoa_code")[column]
    polys, vals = [], []
    for f in geo["features"]:
        g = f["geometry"]
        parts = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        for part in parts:
            polys.append(part[0])
            vals.append(values[f["properties"]["LSOA21CD"]])
    if discrete:
        colours = px.colors.sample_colorscale("RdYlBu", [i / 9 for i in range(10)])
        cm = ListedColormap([tuple(int(c) / 255 for c in s[4:-1].split(",")) for s in colours])
        norm = BoundaryNorm(range(1, 12), cm.N)
    else:
        cm, norm = plt.get_cmap(cmap), Normalize(0, 100)
    fig, ax = plt.subplots(figsize=(7.5, 7.2), dpi=150)
    pc = PolyCollection(polys, array=vals, cmap=cm, norm=norm, edgecolors="white", linewidths=0.25)
    ax.add_collection(pc)
    ax.autoscale_view()
    ax.set_aspect(1 / 0.61)  # approximate equal-distance aspect at 52.4 degrees north
    ax.axis("off")
    ax.set_title(title, loc="left", fontsize=11, color="#1f2937")
    cb = fig.colorbar(pc, ax=ax, orientation="horizontal", fraction=0.04, pad=0.02,
                      ticks=[i + 0.5 for i in range(1, 11)] if discrete else None)
    if discrete:
        cb.set_ticklabels(range(1, 11))
        cb.set_label("National IMD decile (1 = most deprived)", fontsize=9)
    else:
        cb.set_label("Vulnerability score (higher = more vulnerable)", fontsize=9)
    for name, x, y in [("Cambridge", 0.12, 52.205), ("Wisbech", 0.16, 52.665), ("March", 0.09, 52.55),
                       ("Ely", 0.26, 52.40), ("Huntingdon", -0.19, 52.33), ("St Neots", -0.27, 52.23)]:
        ax.annotate(name, (x, y), fontsize=8, ha="center", color="#111827",
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.7))
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    return (f"<img class='print-only' alt='{html_escape(title)}' style='width:100%' "
            f"src='data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}'>")


def html_escape(s):
    return s.replace("&", "&amp;").replace("'", "&#39;").replace("<", "&lt;")


def load_geojson(precision=4):
    """Load LSOA boundaries keeping only the join key, rounding coordinates (~10 m) to keep the HTML small."""
    gj = json.loads((C.RAW / "lsoa2021_boundaries_cambs.geojson").read_text())

    def rnd(c):
        return [rnd(x) for x in c] if isinstance(c[0], list) else [round(v, precision) for v in c]

    for f in gj["features"]:
        f["properties"] = {"LSOA21CD": f["properties"]["LSOA21CD"]}
        f["geometry"]["coordinates"] = rnd(f["geometry"]["coordinates"])
    return gj


# --- Figures -----------------------------------------------------------------
def imd_map(lsoa, geo):
    df = lsoa.assign(decile=lsoa["imd_decile"].astype(str))
    order = [str(i) for i in range(1, 11)]
    colours = px.colors.sample_colorscale("RdYlBu", [i / 9 for i in range(10)])
    fig = px.choropleth_map(df, geojson=geo, locations="lsoa_code", featureidkey="properties.LSOA21CD",
                            color="decile", category_orders={"decile": order}, color_discrete_sequence=colours,
                            hover_name="lsoa_name", hover_data={"lsoa_code": False, "lad_name": True, "imd_score": ":.1f",
                                                                 "imd_rank": True, "decile": True},
                            map_style="carto-positron", center=MAP_CENTER, zoom=8.2, opacity=0.8,
                            labels={"decile": "National IMD decile (1 = most deprived)", "lad_name": "District",
                                    "imd_score": "IMD score", "imd_rank": "Rank in England"})
    fig.update_traces(marker_line_width=0.3)
    fig.update_layout(title="Index of Multiple Deprivation 2025 - national decile by neighbourhood (LSOA)",
                      legend=dict(orientation="h", y=-0.02, yanchor="top", x=0, title_side="top"))
    printed = static_map(lsoa, geo, "imd_decile", "IMD 2025 national decile by neighbourhood (LSOA)", None, discrete=True)
    return f"<div class='screen-only'>{to_div(fig, 620)}</div>{printed}"


def opvi_map(lsoa, geo):
    fig = px.choropleth_map(lsoa, geojson=geo, locations="lsoa_code", featureidkey="properties.LSOA21CD",
                            color="opvi_score", color_continuous_scale="Magma_r", range_color=(0, 100),
                            hover_name="lsoa_name",
                            hover_data={"lsoa_code": False, "lad_name": True, "opvi_score": ":.0f", "opvi_rank": True,
                                        "pct_hh_one_person_66_plus": ":.1f", "pct_no_car": ":.1f", "pop_65_plus": True},
                            map_style="carto-positron", center=MAP_CENTER, zoom=8.2, opacity=0.8,
                            labels={"opvi_score": "Vulnerability score", "opvi_rank": "Rank (1 = most vulnerable)",
                                    "lad_name": "District", "pct_hh_one_person_66_plus": "% households 66+ living alone",
                                    "pct_no_car": "% no car", "pop_65_plus": "Residents 65+"})
    fig.update_traces(marker_line_width=0.3)
    fig.update_layout(title="Older People Vulnerability Index (0-100, higher = more vulnerable)",
                      coloraxis_colorbar=dict(orientation="h", y=-0.02, yanchor="top", thickness=12, len=0.6,
                                              title_side="top"))
    printed = static_map(lsoa, geo, "opvi_score", "Older People Vulnerability Index by neighbourhood (LSOA)", "magma_r")
    return f"<div class='screen-only'>{to_div(fig, 620)}</div>{printed}"


def decile_bars(lsoa):
    tab = lsoa.groupby(["lad_name", "imd_decile"]).size().reset_index(name="lsoas")
    colours = px.colors.sample_colorscale("RdYlBu", [i / 9 for i in range(10)])
    fig = px.bar(tab, y="lad_name", x="lsoas", color=tab["imd_decile"].astype(str), orientation="h",
                 category_orders={"color": [str(i) for i in range(1, 11)]}, color_discrete_sequence=colours,
                 labels={"lad_name": "", "lsoas": "Number of neighbourhoods (LSOAs)", "color": "IMD decile"},
                 title="Neighbourhoods by national deprivation decile")
    fig.update_layout(legend_traceorder="normal", yaxis={"categoryorder": "total ascending"})
    return to_div(fig, 380)


def benchmark_chart(bm, latest):
    labels, figs = [], go.Figure()
    for _, row in latest.iterrows():
        g = bm[(bm["indicator_id"] == row["indicator_id"]) & (bm["period"] == row["period"]) & (bm["area_role"] != "England")]
        g = g.dropna(subset=["value"]).sort_values("value", ascending=row["polarity"] < 0)
        colours = [NAVY if r == "Cambridgeshire" else "#bcd4e6" for r in g["area_role"]]
        figs.add_trace(go.Bar(y=g["area_name"], x=g["value"], orientation="h", marker_color=colours,
                              hovertemplate="%{y}: %{x:.1f}<extra></extra>", name=""))
        figs.add_trace(go.Scatter(x=[row["england"]] * 2, y=[g["area_name"].iloc[0], g["area_name"].iloc[-1]],
                                  mode="lines", line=dict(color="#dc2626", dash="dash"), name="England",
                                  hovertemplate=f"England: {row['england']}<extra></extra>"))
        labels.append(f"{row['indicator']} - {row['period']}")
    dropdown(figs, labels, 2)
    figs.update_layout(showlegend=False, yaxis=dict(autorange="reversed"), margin_b=50,
                       annotations=[dict(text="Best performer at top. Dark bar = Cambridgeshire. Red dashed line = England.",
                                         x=0, y=-0.1, xref="paper", yref="paper", showarrow=False, font_size=11)])
    return to_div(figs, 560)


def trend_chart(bm, latest):
    fig, labels = go.Figure(), []
    for _, row in latest.iterrows():
        g = bm[bm["indicator_id"] == row["indicator_id"]]
        periods = g.drop_duplicates("period_sort").sort_values("period_sort")[["period_sort", "period"]]
        peer = g[g["area_role"] == "Peer"].groupby("period_sort")["value"].median()
        for role, colour, width in [("Cambridgeshire", NAVY, 3), ("England", "#dc2626", 2)]:
            s = g[g["area_role"] == role].sort_values("period_sort")
            fig.add_trace(go.Scatter(x=s["period"], y=s["value"], name=role, mode="lines+markers",
                                     line=dict(color=colour, width=width)))
        fig.add_trace(go.Scatter(x=periods.set_index("period_sort").loc[peer.index, "period"], y=peer.values,
                                 name="Peer group median", mode="lines", line=dict(color=GREY, dash="dot")))
        labels.append(row["indicator"])
    dropdown(fig, labels, 3)
    fig.update_layout(legend=dict(orientation="h", y=-0.15), hovermode="x unified")
    return to_div(fig, 460)


def forecast_chart(fc, scen):
    fig, labels = go.Figure(), []
    areas = [C.COUNTY_NAME] + [d["name"] for d in C.DISTRICTS.values()]
    for area in areas:
        for age, colour in [("Aged 65+", BLUE), ("Aged 85+", "#c2410c")]:
            g = fc[(fc["area_name"] == area) & (fc["age_group"] == age)]
            a, f = g[g["type"] == "Actual"], g[g["type"] == "Forecast"]
            bridge = pd.concat([a.tail(1), f])
            ons = scen[(scen["area_name"] == area) & (scen["age_group"] == age) & (scen["scenario"] == ONS)]
            fig.add_trace(go.Scatter(x=list(f["year"]) + list(f["year"][::-1]),
                                     y=list(f["upper_95"]) + list(f["lower_95"][::-1]), fill="toself",
                                     fillcolor=colour, opacity=0.15, line=dict(width=0), hoverinfo="skip",
                                     name=f"{age} 95% interval", showlegend=False))
            fig.add_trace(go.Scatter(x=a["year"], y=a["population"], name=f"{age} (ONS estimate)",
                                     line=dict(color=colour, width=3)))
            fig.add_trace(go.Scatter(x=bridge["year"], y=bridge["population"], name=f"{age} (linear trend)",
                                     line=dict(color=colour, width=3, dash="dash")))
            fig.add_trace(go.Scatter(x=ons["year"], y=ons["population"], name=f"{age} (ONS 2022-based projection)",
                                     line=dict(color=colour, width=2, dash="dot"), marker_symbol="diamond",
                                     mode="lines+markers"))
        labels.append(f"{area}: older population, ONS estimates, linear trend and ONS projection to {C.FORECAST_TO}")
    dropdown(fig, labels, 8)
    fig.update_layout(legend=dict(orientation="h", y=-0.15), yaxis_title="Residents", hovermode="x unified")
    return to_div(fig, 500)


def backtest_chart(rolling):
    g = rolling[rolling["area_name"] == C.COUNTY_NAME]
    fig = go.Figure()
    for age, colour in [("Aged 65+", BLUE), ("Aged 85+", "#c2410c")]:
        a = g[g["age_group"] == age]
        fig.add_trace(go.Scatter(x=a["horizon"], y=a["mape_trend"], name=f"{age}: linear trend", mode="lines+markers",
                                 line=dict(color=colour, width=3)))
        fig.add_trace(go.Scatter(x=a["horizon"], y=a["mape_no_change"], name=f"{age}: no-change baseline",
                                 mode="lines+markers", line=dict(color=colour, dash="dot")))
    fig.update_layout(title="Rolling back-test: average forecast error by years ahead (Cambridgeshire)",
                      xaxis=dict(title="Years ahead", dtick=1), yaxis_title="Mean absolute % error",
                      legend=dict(orientation="h", y=-0.2))
    return to_div(fig, 400)


def falls_chart(falls, scen):
    actual = falls[falls["type"] == "Actual (OHID)"]
    fig = go.Figure(go.Bar(x=actual["period"], y=actual["falls_admissions"], name="Actual (OHID)", marker_color=BLUE))
    colours = ["#111827", "#2563eb", "#0d9488", "#65a30d"]
    for basis, dash in [(ONS, "solid"), (TREND, "dot")]:
        for (name, g), colour in zip(scen[scen["population_basis"] == basis].groupby("scenario", sort=False), colours):
            fig.add_trace(go.Scatter(x=g["period"], y=g["falls_admissions"], mode="lines+markers",
                                     name=f"{name} ({'ONS projection' if basis == ONS else 'linear trend'})",
                                     line=dict(color=colour, dash=dash), visible=True if basis == ONS else "legendonly"))
    fig.update_layout(title="Emergency admissions for falls, aged 65+: actual, then projected under prevention scenarios",
                      yaxis_title="Admissions a year", legend=dict(orientation="h", y=-0.2), hovermode="x unified")
    return to_div(fig, 460)


def scatter_chart(lsoa):
    fig = px.scatter(lsoa, x="imd_score", y="pct_bad_health", color="lad_name", size="census_pop_2021",
                     color_discrete_map=DISTRICT_COLOURS, hover_name="lsoa_name", size_max=12, opacity=0.75,
                     labels={"imd_score": "IMD 2025 score (higher = more deprived)", "pct_bad_health": "% bad or very bad health",
                             "lad_name": "District", "census_pop_2021": "Population"},
                     title="Deprivation and health go together across Cambridgeshire's neighbourhoods")
    fig.update_layout(legend=dict(orientation="h", y=-0.2))
    return to_div(fig, 460)


def corr_chart(corr):
    fig = px.imshow(corr, text_auto=".2f", color_continuous_scale="RdBu_r", zmin=-1, zmax=1, aspect="auto",
                    title="Spearman rank correlations between neighbourhood indicators")
    return to_div(fig, 460)


def contact_chart(rates):
    fig = px.bar(rates, x="opvi_quintile", y="rate_per_1000_65_plus", color_discrete_sequence=[TEAL], text="rate_per_1000_65_plus",
                 labels={"opvi_quintile": "Older People Vulnerability Index quintile", "rate_per_1000_65_plus": "Contacts per 1,000 residents 65+"},
                 title="Adult social care contacts per 1,000 residents aged 65+ (SYNTHETIC DATA)")
    return to_div(fig, 380)


def dq_chart(summary):
    s = summary.sort_values("pct_passing")
    colours = s["rag"].map({"Green": "#2e7d32", "Amber": "#ef8f00", "Red": "#c62828"})
    fig = go.Figure(go.Bar(y=s["rule"], x=s["pct_passing"], orientation="h", marker_color=colours,
                           text=s["pct_passing"].map("{:.1f}%".format), textposition="outside"))
    for v, label, anchor in [(98, "Green 98%", "left"), (95, "Amber 95%", "right")]:
        fig.add_vline(x=v, line_dash="dot", line_color=GREY)
        fig.add_annotation(x=v, y=1.0, yref="paper", yanchor="bottom", xanchor=anchor, text=label,
                           showarrow=False, font=dict(size=11, color="#4b5563"))
    fig.update_traces(cliponaxis=False)
    fig.update_layout(title="Line-of-business data quality: % of records passing each rule (synthetic extract)",
                      xaxis=dict(range=[85, 103], title="% passing"), margin_r=40)
    return to_div(fig, 460)


# --- Tables ------------------------------------------------------------------
def scorecard_table(values, status):
    head = "".join(f"<th>{c}</th>" for c in values.columns)
    rows = []
    for metric in values.index:
        cells = []
        for col in values.columns:
            v = values.loc[metric, col]
            txt = f"{int(v):,}" if float(v).is_integer() else f"{v:,.1f}"
            cells.append(f'<td style="background:{STATUS_COLOURS[status.loc[metric, col]]}">{txt}</td>')
        rows.append(f"<tr><th class='rowh'>{metric}</th>{''.join(cells)}</tr>")
    return f"<table class='tbl'><thead><tr><th>Measure</th>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"


def bench_table(latest):
    colour = {"Better": "#d1fae5", "Worse": "#fee2e2", "Similar": "#fef3c7"}
    rows = "".join(
        f"<tr><td>{r.indicator}</td><td>{r.period}</td><td><b>{r.cambridgeshire}</b></td><td>{r.england}</td>"
        f"<td>{r.peer_median}</td><td>{r.rank_in_peer_group}</td>"
        f"<td style='background:{colour.get(r.vs_england, '#f3f4f6')}'>{r.vs_england}</td><td>{r.recent_trend}</td></tr>"
        for r in latest.itertuples())
    return ("<table class='tbl'><thead><tr><th>Indicator</th><th>Period</th><th>Cambs</th><th>England</th>"
            "<th>Peer median</th><th>Rank (1 = best)</th><th>vs England (95% CI)</th><th>Recent trend</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>")


def simple_table(df, fmt=None):
    fmt = fmt or {}
    head = "".join(f"<th>{c}</th>" for c in df.columns)
    rows = "".join("<tr>" + "".join(f"<td>{fmt[c](v) if c in fmt else v}</td>" for c, v in r.items()) + "</tr>"
                   for _, r in df.iterrows())
    return f"<table class='tbl'><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>"


def validation_table(v):
    t = v.rename(columns={"outcome": "Independent outcome (MSOA level)", "period": "Period", "msoas": "Areas",
                          "spearman_rho_opvi": "Correlation with index", "rho_95ci": "95% CI",
                          "spearman_rho_imd_only": "Correlation with IMD alone",
                          "mean_most_vulnerable_quintile": "Mean ratio, most vulnerable 20%",
                          "mean_least_vulnerable_quintile": "Mean ratio, least vulnerable 20%"})
    return simple_table(t)


def scenario_table(scen, last_year):
    s = scen[(scen["area_name"] == C.COUNTY_NAME) & (scen["year"].isin([last_year, C.FORECAST_TO]))]
    t = s.pivot_table(index="scenario", columns=["age_group", "year"], values="population").reindex([SLOWEST, TREND, ONS, FASTEST])
    t.columns = [f"{age}, {yr}" for age, yr in t.columns]
    return simple_table(t.reset_index().rename(columns={"scenario": "Scenario"}), {c: "{:,.0f}".format for c in t.columns})


def falls_scenario_table(fs):
    end = fs[fs["period"].str.startswith(str(C.FORECAST_TO))]
    t = end.pivot_table(index="scenario", columns="population_basis", values="falls_admissions", sort=False)[[TREND, ONS]]
    t.columns = ["Admissions (linear trend population)", "Admissions (ONS projection population)"]
    t["Avoided vs no change (ONS basis)"] = end[end["population_basis"] == ONS].set_index("scenario")["avoided_vs_no_change"]
    return simple_table(t.reset_index().rename(columns={"scenario": f"Prevention scenario ({C.FORECAST_TO}/{str(C.FORECAST_TO + 1)[2:]})"}),
                        {c: "{:,.0f}".format for c in t.columns})


def priority_table(p):
    rows = "".join(f"<tr><td>{r.opvi_rank}</td><td>{r.lsoa_name}</td><td>{r.urban_rural}</td><td>{r.opvi_score:.0f}</td>"
                   f"<td>{r.imd_decile}</td><td>{r.pop_65_plus:,}</td><td>{r.main_drivers}</td></tr>"
                   for r in p.head(15).itertuples())
    return ("<table class='tbl'><thead><tr><th>Rank</th><th>Neighbourhood</th><th>Type</th><th>Score</th>"
            "<th>IMD decile</th><th>Residents 65+</th><th>Main drivers</th></tr></thead>" f"<tbody>{rows}</tbody></table>")


MIME = {".pdf": "application/pdf", ".csv": "text/csv", ".sqlite": "application/vnd.sqlite3",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
DOWNLOAD_JS = """<script>
document.querySelectorAll('a.dl[data-src]').forEach(function (a) {
  a.addEventListener('click', function (e) {
    e.preventDefault();
    var bin = atob(document.getElementById(a.dataset.src).textContent.trim());
    var bytes = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    var url = URL.createObjectURL(new Blob([bytes], {type: a.dataset.mime}));
    var link = document.createElement('a');
    link.href = url; link.download = a.getAttribute('download');
    document.body.appendChild(link); link.click(); link.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 10000);
  });
});
</script>"""


def embedded_downloads(downloads):
    """Cards whose files are embedded as base64, so downloads work from a standalone copy of the HTML."""
    import base64

    cards, payloads = [], []
    for i, (href, label, desc) in enumerate(downloads):
        path = (C.OUTPUTS / href).resolve()
        name = path.name
        if path.exists():
            payloads.append(f"<script type='application/octet-stream' id='dl{i}'>"
                            f"{base64.b64encode(path.read_bytes()).decode()}</script>")
            attrs = f"data-src='dl{i}' data-mime='{MIME.get(path.suffix, 'application/octet-stream')}'"
            size = f" ({path.stat().st_size / 1e3:,.0f} KB)"
        else:
            attrs, size = "", ""
        cards.append(f"<a class='dl' href='{href}' download='{name}' {attrs}><b>{label}</b>"
                     f"<span>{desc}{size}</span></a>")
    return "".join(cards), "".join(payloads) + DOWNLOAD_JS


def kpi(value, label, sub=""):
    return f"<div class='kpi'><div class='v'>{value}</div><div class='l'>{label}</div><div class='s'>{sub}</div></div>"


# --- Page --------------------------------------------------------------------
def main():
    global _first_fig
    _first_fig = True
    print("Building dashboard")
    lsoa = pd.read_csv(C.PROCESSED / "lsoa_profile.csv")
    geo = load_geojson()
    bm = pd.read_csv(C.PROCESSED / "benchmarks.csv")
    latest = pd.read_csv(T / "benchmark_latest.csv")
    fc = pd.read_csv(T / "population_forecast.csv")
    falls = pd.read_csv(T / "falls_demand_projection.csv")
    falls_scen = pd.read_csv(T / "falls_prevention_scenarios.csv")
    scen = pd.read_csv(T / "population_scenarios.csv")
    rolling = pd.read_csv(T / "forecast_rolling_backtest.csv")
    validation = pd.read_csv(T / "opvi_validation.csv")
    corr = pd.read_csv(T / "correlations.csv", index_col=0)
    sc = pd.read_csv(T / "district_scorecard.csv", index_col=0)
    sc_status = pd.read_csv(T / "district_scorecard_status.csv", index_col=0)
    prio = pd.read_csv(T / "priority_lsoas.csv")
    rates = pd.read_csv(T / "asc_contact_rate_opvi.csv")
    dq = pd.read_csv(C.OUTPUTS / "dq_lob_scorecard.csv")
    pub = pd.read_csv(C.OUTPUTS / "dq_public_data_checks.csv")
    f = json.loads((C.OUTPUTS / "findings.json").read_text())
    falls_row = latest[latest["indicator_id"] == 22401].iloc[0]

    kpis = "".join([
        kpi(f"{f['population_2021']:,}", "Residents (Census 2021)", f"{f['lsoas']} neighbourhoods, 5 districts"),
        kpi(f"{f['county_pct_65_plus']}%", "Aged 65+",
            f"+{f['pop65_growth_pct']}% (trend) to +{f['ons_pop65_growth_pct']}% (ONS) by {f['forecast_to']}"),
        kpi(f"{f['fenland_lsoas_nat_most_deprived_20pct']} of {f['lsoas_nat_most_deprived_20pct']}",
            "Most-deprived-20% LSOAs in Fenland", "IMD 2025, national ranking"),
        kpi(f"{falls_row['rank_in_peer_group']}", "Falls admissions 65+ vs peers",
            f"{falls_row['cambridgeshire']:,.0f} vs England {falls_row['england']:,.0f} per 100k"),
        kpi(f"{(pub['status'] == 'Pass').sum()}/{len(pub)}", "Published-data QA checks passed", "Others explained in report"),
    ])

    sections = [
        ("overview", "1. Where is deprivation concentrated?",
         f"<p>Cambridgeshire is one of the less deprived counties in England, but deprivation is highly concentrated. "
         f"<b>{f['fenland_lsoas_nat_most_deprived_20pct']} of the county's {f['lsoas_nat_most_deprived_20pct']}</b> neighbourhoods "
         f"in England's most deprived 20% are in Fenland. Fenland's population-weighted IMD score is {f['fenland_imd_score']}, "
         f"against {f['county_imd_score']} for the county. Hover over the map for detail.</p>"
         f"{imd_map(lsoa, geo)}{decile_bars(lsoa)}"),
        ("vulnerability", "2. Where are older residents most vulnerable?",
         "<p>The <b>Older People Vulnerability Index</b> combines seven Census 2021 and IoD 2025 measures with equal weights: "
         "living alone at 66+, older people's income deprivation, bad health, day-to-day activities limited a lot, no car, "
         "geographical barriers to services, and the share of residents aged 85+. Each is standardised before averaging. "
         f"Of the {f['opvi_top_quintile_total']} most vulnerable neighbourhoods (top 20%), {f['fenland_opvi_top_quintile']} are in "
         f"Fenland and {f['opvi_top_quintile_rural']} are rural. A sensitivity test that drops each component in turn keeps at least "
         f"{f['opvi_min_overlap']:.0f}% of the same neighbourhoods in the top 20%.</p>"
         "<p>The index is an <b>exploratory prioritisation tool</b> for comparing areas. It is not a validated predictor of any "
         "individual's care needs.</p>"
         f"{opvi_map(lsoa, geo)}<h3>Top 15 priority neighbourhoods</h3>{priority_table(prio)}"
         "<h3>Does the index match real-world outcomes?</h3>"
         f"<p>To test it against data it was not built from, the index was averaged up to {f['validation_msoas']} middle-layer "
         "areas (MSOAs) and compared with OHID Local Health outcomes. None of these outcomes are inputs to the index. "
         f"Areas with higher scores have more <b>hip fracture admissions among people aged 65+</b> (Spearman's rho = "
         f"{f['val_rho_hip']}, 95% CI {f['val_rho_hip_ci']}). The most vulnerable fifth of areas average {f['val_hip_q1']:.0f}, "
         f"against {f['val_hip_q5']:.0f} for the least vulnerable fifth (100 = England, adjusted for age). The index tracks this "
         f"older-people outcome slightly more closely than deprivation alone (rho = {f['val_rho_hip_imd']}), although the "
         f"difference is within the margin of uncertainty. For all-age emergency admissions (rho = {f['val_rho_emerg']}) and deaths "
         f"(rho = {f['val_rho_deaths']}) it performs about as well as IMD. The outcomes cover earlier periods and larger areas than "
         "the index, so these are area-level associations, not proof that the index predicts need.</p>"
         f"{validation_table(validation)}"),
        ("scorecard", "3. District scorecard",
         "<p>Each district is compared with the Cambridgeshire average. Green means more than 10% better than the county, "
         "red more than 10% worse, and amber within 10%. Grey cells are context measures.</p>"
         f"{scorecard_table(sc, sc_status)}"),
        ("benchmarking", "4. How does Cambridgeshire compare?",
         f"<p>Cambridgeshire is benchmarked against its <b>NHS England adult social care peer group</b> "
         f"({f['peer_group_size'] - 1} similar councils) and England, using OHID Fingertips data. Cambridgeshire is <b>significantly "
         f"worse than England</b> on: {', '.join(f['bench_worse_than_england'])}. Use the drop-down to switch indicator.</p>"
         f"{bench_table(latest)}{benchmark_chart(bm, latest)}<h3>Trends over time</h3>{trend_chart(bm, latest)}"),
        ("forecast", "5. Forecast: an ageing county",
         f"<p>A linear trend fitted to ONS mid-year estimates for 2015-{f['last_estimate_year']} projects the 65+ population rising "
         f"from {f['pop65_now']:,} to <b>{f['pop65_end']:,}</b> (+{f['pop65_growth_pct']}%) by {f['forecast_to']}. The official "
         f"<b>ONS 2022-based projection</b> is higher, at <b>{f['ons_pop65_end']:,}</b> (+{f['ons_pop65_growth_pct']}%). The gap is "
         f"much wider for residents aged 85+: the trend gives {f['pop85_end']:,} and ONS gives {f['ons_pop85_end']:,} "
         f"(+{f['ons_pop85_growth_pct']}%). The trend is fitted to years that include pandemic excess deaths, and it cannot "
         "anticipate the post-war baby-boom generation reaching 85 from about 2031, which the ONS cohort model does. "
         f"ONS's projection for {f['last_estimate_year']} was within {abs(f['ons_projection_error_last_pct'])}% of the latest "
         "estimate. <b>The ONS projection should be the central planning figure, and the linear trend treated as a conservative "
         "lower estimate.</b></p>"
         f"{forecast_chart(fc, scen)}"
         f"<h3>Growth scenarios, Cambridgeshire</h3><p>Two further scenarios compound the slowest and fastest five-year growth "
         f"rates seen since 2011. Together the four give a planning range of {f['pop65_scenario_min']:,} to "
         f"{f['pop65_scenario_max']:,} residents aged 65+ in {f['forecast_to']}.</p>{scenario_table(scen, f['last_estimate_year'])}"
         f"<h3>How accurate is the trend method?</h3><p>A rolling back-test re-fitted the trend at each start year from 2015 to "
         f"{f['last_estimate_year'] - 1} and scored it against what actually happened. For the county's 65+ population the average "
         f"error was {f['rolling_mape_65_h1']}% one year ahead and {f['rolling_mape_65_h5']}% five years ahead (worst case "
         f"{f['rolling_worst_65_h5']}%), against {f['rolling_naive_65_h5']}% for a no-change baseline. Good past accuracy does not "
         "guarantee future accuracy, especially when the age structure is shifting.</p>"
         f"{backtest_chart(rolling)}"
         f"<h3>Falls admissions under prevention scenarios</h3><p>There were {f['falls_now']:,} emergency admissions for falls "
         f"among residents aged 65+ in {f['falls_period']}. At today's rate, population growth would take this to about "
         f"{f['falls_end']:,} a year by {f['forecast_to']}/{str(f['forecast_to'] + 1)[2:]} on the trend population, or "
         f"<b>{f['falls_end_ons']:,}</b> on the ONS projection. Prevention that cut the admission rate by 10% by then would avoid "
         f"about <b>{f['falls_avoided_ons_10pct']:,} admissions a year</b> on the ONS basis. Falls admissions are used here as a "
         "<b>proxy for potential service need</b>. They are not a forecast of adult social care referrals. The projection uses one "
         "rate for everyone aged 65+, so it is likely to understate growth if the 85+ group, who fall most often, grows fastest. "
         "Use the legend to show the trend-based lines.</p>"
         f"{falls_chart(falls, falls_scen)}{falls_scenario_table(falls_scen)}"),
        ("relationships", "6. Relationships in the data",
         f"<p>Neighbourhood deprivation is strongly associated with poor health (Spearman's rho = {f['corr_imd_bad_health']}). "
         "This is an association, not proof of cause, but it supports targeting prevention work, such as falls prevention, at "
         "the most deprived areas.</p>" f"{scatter_chart(lsoa)}{corr_chart(corr)}"),
        ("quality", "7. Data quality",
         f"<p>All published data was reconciled before analysis: {(pub['status'] == 'Pass').sum()} of {len(pub)} checks passed, "
         "and the rest are explained in the data quality report (see <a href='#downloads'>Downloads</a>). A <b>synthetic</b> adult "
         "social care contacts extract shows how line-of-business data is monitored: rules are RAG-rated, broken down by team, "
         "and listed record by record in an issues log for data owners.</p>"
         f"{dq_chart(dq)}{contact_chart(rates)}"),
    ]

    downloads = [
        ("dashboard.pdf", "Dashboard (PDF)", "Print-ready version of this page"),
        ("briefing_note.pdf", "Briefing note (PDF)", "Two-page summary for decision makers"),
        ("data_quality_report.pdf", "Data quality report (PDF)", "Published-data checks and the line-of-business scorecard"),
        ("cambridgeshire_scorecard.xlsx", "Scorecard pack (Excel)", "District RAG scorecard, benchmarking, priority areas, forecasts"),
        ("dq_issues_log.csv", "Data quality issues log (CSV)", "Record-level issues with suggested actions (synthetic data)"),
        ("../data/processed/lsoa_profile.csv", "Neighbourhood profile (CSV)", "All 395 LSOAs with every indicator and the vulnerability index"),
        ("../data/processed/cambs_insight.sqlite", "Database (SQLite)", "Star schema used for the SQL queries and Power BI"),
    ]
    cards, payloads = embedded_downloads(downloads)
    sections.append(("downloads", "8. Downloads",
                     "<p>Download the outputs behind this dashboard. The files are stored inside this page, so the "
                     "buttons work even if dashboard.html is opened on its own.</p>"
                     f"<div class='dls'>{cards}</div>{payloads}"))
    nav = "".join(f"<a href='#{sid}'>{title.split('. ', 1)[1]}</a>" for sid, title, _ in sections)
    body = "".join(f"<section id='{sid}'><h2>{title}</h2>{content}</section>" for sid, title, content in sections)
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cambridgeshire Community Insight Dashboard</title>
<style>
body{{font-family:Segoe UI,Arial,sans-serif;margin:0;color:#1f2937;background:#f8fafc;line-height:1.55}}
header{{background:linear-gradient(120deg,{NAVY},{BLUE});color:#fff;padding:1.6rem 2rem}}
header h1{{margin:0;font-size:1.7rem}}header p{{margin:.3rem 0 0;opacity:.9}}
nav{{position:sticky;top:0;background:#fff;border-bottom:1px solid #e5e7eb;padding:.5rem 2rem;z-index:10;display:flex;flex-wrap:wrap;gap:1rem}}
nav a{{color:{BLUE};text-decoration:none;font-weight:600;font-size:.9rem}}
main{{max-width:1200px;margin:0 auto;padding:1rem 2rem 3rem}}
section{{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:1.2rem 1.5rem;margin:1.2rem 0}}
h2{{color:{NAVY};margin-top:0}}h3{{color:{BLUE}}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:1rem;margin-top:1.2rem}}
.kpi{{background:#fff;border:1px solid #e5e7eb;border-top:4px solid {TEAL};border-radius:10px;padding:1rem}}
.kpi .v{{font-size:1.6rem;font-weight:700;color:{NAVY}}}.kpi .l{{font-weight:600}}.kpi .s{{font-size:.85rem;color:#6b7280}}
.tbl{{border-collapse:collapse;width:100%;font-size:.86rem;margin:.6rem 0 1rem;display:block;overflow-x:auto}}
.tbl th,.tbl td{{border:1px solid #e5e7eb;padding:.35rem .5rem;text-align:left}}.tbl thead th{{background:#f3f4f6}}
.rowh{{background:#fafafa;font-weight:600}}
footer{{font-size:.82rem;color:#4b5563}}
.dls{{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:.8rem}}
.dl{{display:block;border:1px solid #e5e7eb;border-left:4px solid {TEAL};border-radius:8px;padding:.7rem .9rem;
  text-decoration:none;color:#1f2937;background:#f9fafb}}
.dl:hover{{background:#eef6fb;border-left-color:{BLUE}}}
.dl b{{display:block;color:{NAVY}}}.dl b::before{{content:"\\2193  "}}.dl span{{font-size:.85rem;color:#6b7280}}
.print-note,.print-only{{display:none}}
@media print{{
  .screen-only{{display:none!important}}
  .print-only{{display:block;break-inside:avoid}}
  @page{{size:A4;margin:12mm}}
  body{{background:#fff;-webkit-print-color-adjust:exact;print-color-adjust:exact}}
  nav,.updatemenu-container,.modebar,#downloads{{display:none!important}}
  main{{padding:0;max-width:none}}
  section{{border:none;padding:0;margin:0 0 6mm}}
  section h2,section h3{{break-after:avoid}}
  .js-plotly-plot,.tbl,.kpi{{break-inside:avoid}}
  .tbl{{display:table;font-size:.75rem}}
  .print-note{{display:block;font-size:.8rem;color:#6b7280}}
}}
</style></head><body>
<header><h1>Cambridgeshire Community Insight</h1>
<p>Deprivation, ageing and adult social care demand across Cambridgeshire's 395 neighbourhoods. Built from IoD 2025, Census 2021,
ONS population estimates and projections, and OHID Fingertips. Generated {date.today():%d %B %Y}.</p></header>
<nav>{nav}</nav>

<main><p class="print-note">Printed version. Charts with a drop-down show the first option only; the interactive
dashboard.html lets you switch indicators and areas, and hover for detail.</p><div class="kpis">{kpis}</div>{body}
<section><h2>Sources, methods and caveats</h2><footer><ul>
<li><b>English Indices of Deprivation 2025</b> (MHCLG), File 7, LSOA 2021 level. IMD is a relative measure: it ranks areas and does not measure absolute change.</li>
<li><b>Census 2021</b> topic summaries TS003, TS007A, TS021, TS037, TS038, TS045 and TS054 via the Nomis API. ONS cell-key perturbation causes small differences between tables.</li>
<li><b>ONS mid-year population estimates</b> 2011-2025 (Nomis NM_2002_1). The linear trend forecasts are indicative only. The <b>ONS 2022-based subnational population projections</b> (Nomis NM_2006_1) are shown as the official comparator.</li>
<li><b>OHID Local Health</b> outcomes for MSOAs (hip fracture and emergency admissions, deaths), joined through the ONS LSOA 2021 to MSOA 2021 lookup. They are used only to test the vulnerability index.</li>
<li><b>OHID Fingertips</b> indicators for upper-tier authorities, with the NHS England adult social care peer group. Significance is judged with 95% confidence intervals where available.</li>
<li><b>ONS Open Geography Portal</b>: LSOA 2021 super-generalised boundaries with the 2021 Rural-Urban Classification.</li>
<li>Adult social care contact data is <b>entirely synthetic</b>. It was generated to demonstrate data quality monitoring and contains no personal data.</li>
<li>Contains public sector information licensed under the Open Government Licence v3.0. Contains OS data &copy; Crown copyright and database right.</li>
</ul></footer></section></main></body></html>"""
    out = C.OUTPUTS / "dashboard.html"
    out.write_text(html, encoding="utf-8")
    print(f"  dashboard -> {out.name} ({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
