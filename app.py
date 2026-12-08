"""The Weakest Link: third-party risk in U.S. healthcare data breaches, 2020-2025.

FIN/CYBR/RMIS 4354 Final Project, Team 4 (Third-Party Risk)
Rami Smadi, Leith Smadi, Nauman Sadaqat
Data: HHS Office for Civil Rights Breach Portal (current + archive), exported Dec 1, 2026.
"""
from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# ---------------------------------------------------------------- setup
st.set_page_config(page_title="The Weakest Link | Healthcare Third-Party Risk",
                   page_icon="🔗", layout="wide")

VENDOR, INHOUSE = "Vendor involved", "In-house only"
C_VENDOR, C_INHOUSE, C_INK, C_MUTED = "#E4572E", "#3E5C76", "#1B263B", "#8A94A6"
COLORS = {VENDOR: C_VENDOR, INHOUSE: C_INHOUSE}
DATA_FILES = ["hhs_breaches.csv", "hhs_breaches.xlsx"]  # first one found in the repo is used
SIZE_BINS = [0, 9_999, 99_999, 999_999, float("inf")]
SIZE_LABELS = ["500–10K", "10K–100K", "100K–1M", "1M+"]

st.markdown(f"""
<style>
  .block-container {{padding-top: 2rem; max-width: 1250px;}}
  .eyebrow {{color:{C_VENDOR}; font-weight:700; letter-spacing:.14em; font-size:.8rem; text-transform:uppercase;}}
  .hero h1 {{color:{C_INK}; font-size:2.6rem; line-height:1.1; margin:.2rem 0 .4rem 0;}}
  .hero p {{color:#4A5568; font-size:1.05rem; max-width:60rem;}}
  .callout {{background:linear-gradient(90deg, #FFF1EC 0%, #F4F7FB 100%); border-left:6px solid {C_VENDOR};
            border-radius:10px; padding:1.1rem 1.4rem; margin:.6rem 0 1.2rem 0; font-size:1.25rem; color:{C_INK};}}
  .callout b.v {{color:{C_VENDOR};}}
  .kpi {{background:#FFFFFF; border:1px solid #E6EAF0; border-radius:12px; padding:1rem 1.1rem; height:100%;}}
  .kpi .lab {{color:{C_MUTED}; font-size:.78rem; text-transform:uppercase; letter-spacing:.08em;}}
  .kpi .val {{color:{C_INK}; font-size:1.6rem; font-weight:700; line-height:1.2;}}
  .kpi .sub {{color:#4A5568; font-size:.85rem;}}
  .section {{color:{C_INK}; font-size:1.35rem; font-weight:700; margin-top:1.6rem;}}
  .card {{background:#FFFFFF; border:1px solid #E6EAF0; border-top:5px solid {C_VENDOR}; border-radius:12px;
         padding:1rem 1.1rem; height:100%;}}
  .card h4 {{margin:.1rem 0 .4rem 0; color:{C_INK};}}
  .card .tag {{color:{C_VENDOR}; font-weight:700; font-size:.75rem; letter-spacing:.1em; text-transform:uppercase;}}
  .card p {{color:#4A5568; font-size:.92rem; margin:.25rem 0;}}
  @media (max-width: 700px) {{
    .block-container {{padding-top: 1rem;}}
    .hero h1 {{font-size: 1.9rem;}}
    .callout {{font-size: 1.05rem; padding: .8rem 1rem;}}
    .kpi {{margin-bottom: .5rem;}}
    .kpi .val {{font-size: 1.5rem;}}
  }}
  .legend-dot {{display:inline-block; width:.8rem; height:.8rem; border-radius:50%; margin:0 .35rem 0 .9rem; vertical-align:middle;}}
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------- data
def find_col(df, *names):
    norm = {"".join(str(c).lower().split()).replace("_", ""): c for c in df.columns}
    for n in names:
        k = "".join(n.lower().split()).replace("_", "")
        if k in norm:
            return norm[k]
    return None


@st.cache_data
def load(content: bytes, name: str) -> pd.DataFrame:
    raw = pd.read_csv(BytesIO(content)) if name.lower().endswith(".csv") else pd.read_excel(BytesIO(content))
    raw.columns = [str(c).strip() for c in raw.columns]
    cols = {
        "name": find_col(raw, "Name of Covered Entity"),
        "state": find_col(raw, "State"),
        "entity": find_col(raw, "Covered Entity Type"),
        "affected": find_col(raw, "Individuals Affected"),
        "date": find_col(raw, "Breach Submission Date"),
        "type": find_col(raw, "Type of Breach"),
        "location": find_col(raw, "Location of Breached Information"),
        "ba": find_col(raw, "Business Associate Present"),
    }
    missing = [k for k, v in cols.items() if v is None]
    if missing:
        raise ValueError(f"Missing expected columns: {', '.join(missing)}")
    df = raw.rename(columns={v: k for k, v in cols.items()})[list(cols)]
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["affected"] = pd.to_numeric(df["affected"].astype(str).str.replace(",", "", regex=False), errors="coerce")
    df = df.dropna(subset=["date", "affected"])
    df["year"] = df["date"].dt.year.astype(int)
    df["group"] = df["ba"].astype(str).str.strip().str.lower().map({"yes": VENDOR}).fillna(INHOUSE)
    df["size"] = pd.cut(df["affected"], SIZE_BINS, labels=SIZE_LABELS)
    # The 2024 Change Healthcare breach (~193M people). Matched by name AND size so the unrelated
    # 2022 "Change Healthcare" report (1,262 people) is never removed by the switch.
    df["is_ch"] = df["name"].astype(str).str.contains("change healthcare", case=False) & (df["affected"] >= 1e8)
    return df


@st.cache_data
def read_repo_file(name: str, mtime: float) -> bytes:
    """Cache the file read; `mtime` makes the cache refresh when the data refresh workflow commits new data."""
    return Path(name).read_bytes()


@st.cache_data
def snapshot_date() -> str:
    """First line of data_snapshot.txt, e.g. 'HHS OCR breach portal export: 2026-12-01 23:36 UTC'."""
    try:
        line = Path("data_snapshot.txt").read_text().splitlines()[0]
        return line.split(":", 1)[1].strip().split(" ")[0]
    except Exception:  # noqa: BLE001
        return "date unknown"


@st.cache_data
def median_gap(v: np.ndarray, i: np.ndarray, n_boot: int = 2000, seed: int = 7):
    """Median(vendor) - median(in-house) with a 95% bootstrap interval. None if either group is too small."""
    if len(v) < 5 or len(i) < 5:
        return None
    rng = np.random.default_rng(seed)
    diffs = (np.median(rng.choice(v, (n_boot, len(v))), axis=1)
             - np.median(rng.choice(i, (n_boot, len(i))), axis=1))
    return float(np.median(v) - np.median(i)), float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))


uploaded = st.sidebar.file_uploader("Optional: upload a different HHS file", type=["xlsx", "csv"])
found = next((f for f in DATA_FILES if Path(f).exists()), None)
if uploaded:
    content, source_name = uploaded.getvalue(), uploaded.name
elif found:
    content, source_name = read_repo_file(found, Path(found).stat().st_mtime), found
else:
    st.error("Add hhs_breaches.xlsx or hhs_breaches.csv to the repository next to app.py, or upload it in the sidebar.")
    st.stop()
try:
    data = load(content, source_name)
except Exception as exc:  # noqa: BLE001
    st.error(f"Could not read the data file: {exc}")
    st.stop()


def fmt(n: float) -> str:
    n = float(n)
    if abs(n) >= 1e9:
        return f"{n / 1e9:.1f}B"
    if abs(n) >= 1e6:
        return f"{n / 1e6:.1f}M"
    if abs(n) >= 1e3:
        return f"{n / 1e3:.1f}K"
    return f"{n:,.0f}"


def pct(a: float, b: float) -> float:
    return 100 * a / b if b else 0.0


# ---------------------------------------------------------------- sidebar: interactive features
st.sidebar.markdown("## Explore the data")
y_min, y_max = int(data["year"].min()), int(data["year"].max())
years = st.sidebar.slider("Years (breach submission date)", y_min, y_max, (y_min, y_max),
                          help="Interactive feature 1: narrow the period and every number and chart updates.")
drop_change = st.sidebar.toggle("Exclude Change Healthcare (193M people, 2024)", value=False,
                                help="Interactive feature 2: remove the single largest breach to test whether "
                                     "the vendor pattern holds without it.")
types = sorted(data["type"].dropna().unique())
chosen_types = st.sidebar.multiselect("Breach types", types, default=types)
st.sidebar.markdown(
    f"<span class='legend-dot' style='background:{C_VENDOR}'></span>{VENDOR}<br>"
    f"<span class='legend-dot' style='background:{C_INHOUSE}'></span>{INHOUSE}",
    unsafe_allow_html=True)
st.sidebar.caption("“Vendor involved” = HHS field *Business Associate Present* is Yes. "
                   "A business associate is an outside company that handles patient data for a provider "
                   "or health plan (billing, IT, claims, transcription).")

df = data[data["year"].between(*years) & data["type"].isin(chosen_types)]
if drop_change:
    df = df[~df["is_ch"]]

# ---------------------------------------------------------------- hero
period = f"{years[0]}–{years[1]}" if years[0] != years[1] else str(years[0])
st.markdown(f"""
<div class='hero'>
  <div class='eyebrow'>Team 4 · Third-party risk · HHS breach data {period}</div>
  <h1>The Weakest Link</h1>
  <p>How do healthcare breaches that involve an outside vendor differ from breaches that stay in-house?
  Every reported U.S. breach of 500+ patient records, compared side by side.</p>
</div>""", unsafe_allow_html=True)

if df.empty:
    st.warning("No breaches match these filters. Widen the years or add breach types.")
    st.stop()

g = df.groupby("group")["affected"].agg(["count", "sum", "median", "max"]).reindex([VENDOR, INHOUSE]).fillna(0)
n_all, p_all = g["count"].sum(), g["sum"].sum()
v_rep, v_ppl = pct(g.loc[VENDOR, "count"], n_all), pct(g.loc[VENDOR, "sum"], p_all)

st.markdown(f"<div class='callout'>Vendors were involved in <b class='v'>{v_rep:.0f}%</b> of breaches "
            f"but <b class='v'>{v_ppl:.0f}%</b> of the people affected.</div>", unsafe_allow_html=True)

k = st.columns(4)
kpis = [
    ("Breaches reported", f"{int(n_all):,}", f"{int(g.loc[VENDOR, 'count']):,} involved a vendor"),
    ("People affected*", fmt(p_all), f"{fmt(g.loc[VENDOR, 'sum'])} through vendors"),
    ("Typical breach size (median)", f"{fmt(g.loc[VENDOR, 'median'])} vs {fmt(g.loc[INHOUSE, 'median'])}",
     "vendor vs in-house — " + ("about the same" if 0.8 <= (g.loc[VENDOR, "median"] + 1) / (g.loc[INHOUSE, "median"] + 1) <= 1.25
                                else "vendor larger" if g.loc[VENDOR, "median"] > g.loc[INHOUSE, "median"] else "in-house larger")),
    ("Largest vendor breach", fmt(g.loc[VENDOR, "max"]),
     f"largest in-house: {fmt(g.loc[INHOUSE, 'max'])}"),
]
for col, (lab, val, sub) in zip(k, kpis):
    col.markdown(f"<div class='kpi'><div class='lab'>{lab}</div><div class='val'>{val}</div>"
                 f"<div class='sub'>{sub}</div></div>", unsafe_allow_html=True)
st.caption("*Summed across reports. One person hit by two breaches is counted twice.")
gap = median_gap(df.loc[df["group"] == VENDOR, "affected"].to_numpy(), df.loc[df["group"] == INHOUSE, "affected"].to_numpy())
if gap:
    d_, lo_, hi_ = gap
    verdict = ("The interval includes zero: no clear difference in typical size."
               if lo_ <= 0 <= hi_ else "The interval excludes zero: typical sizes differ.")
    st.caption(f"Median gap (vendor − in-house): {d_:+,.0f} people, 95% bootstrap interval {lo_:+,.0f} to {hi_:+,.0f}. {verdict}")

LAYOUT = dict(font=dict(family="Inter, Segoe UI, sans-serif", color=C_INK, size=14),
              plot_bgcolor="white", paper_bgcolor="white", margin=dict(l=10, r=10, t=60, b=10),
              legend=dict(orientation="h", y=1.12, x=0, title=None), hoverlabel=dict(font_size=13))

# ---------------------------------------------------------------- chart 1: concentration gap
st.markdown("<div class='section'>1 · The concentration gap</div>", unsafe_allow_html=True)
st.caption("Vendor breaches are a minority of incidents but carry most of the damage.")
fig1 = go.Figure()
for grp in [VENDOR, INHOUSE]:
    vals = [pct(g.loc[grp, "count"], n_all), pct(g.loc[grp, "sum"], p_all)]
    raw_vals = [f"{int(g.loc[grp, 'count']):,} breaches", f"{fmt(g.loc[grp, 'sum'])} people"]
    fig1.add_bar(y=["Share of breaches", "Share of people affected"], x=vals, name=grp, orientation="h",
                 marker_color=COLORS[grp], text=[f"{v:.0f}%" for v in vals], textposition="inside",
                 insidetextanchor="middle", textfont=dict(color="white", size=18),
                 customdata=raw_vals, hovertemplate="%{y}<br>" + grp + ": %{x:.1f}% (%{customdata})<extra></extra>")
fig1.update_layout(**LAYOUT, barmode="stack", height=260, xaxis=dict(range=[0, 100], ticksuffix="%", showgrid=False),
                   yaxis=dict(autorange="reversed"))
st.plotly_chart(fig1, width="stretch")

# ---------------------------------------------------------------- chart 2: trend by year
st.markdown("<div class='section'>2 · Year by year</div>", unsafe_allow_html=True)
metric = st.radio("Show", ["People affected", "Number of breaches", "Vendor share (%)"], horizontal=True,
                  help="Interactive feature 3: switch what the chart measures. 'Vendor share' shows the trend as a percentage.")
by_year = df.groupby(["year", "group"])["affected"].agg(["count", "sum"]).reset_index()
fig2 = go.Figure()
if metric == "Vendor share (%)":
    tot = by_year.groupby("year")[["count", "sum"]].sum()
    ven = by_year[by_year["group"] == VENDOR].set_index("year")[["count", "sum"]].reindex(tot.index).fillna(0)
    for label, key, color, dash in [("Share of people affected", "sum", C_VENDOR, "solid"),
                                    ("Share of breaches", "count", C_INHOUSE, "dot")]:
        share = 100 * ven[key] / tot[key]
        fig2.add_scatter(x=share.index, y=share.values, name=label, mode="lines+markers+text",
                         line=dict(color=color, width=3, dash=dash), marker=dict(size=9),
                         text=[f"{v:.0f}%" for v in share.values], textposition="top center",
                         hovertemplate="%{x} · " + label + ": %{y:.1f}%<extra></extra>")
    fig2.update_layout(**LAYOUT, height=420, xaxis=dict(dtick=1, title=None),
                       yaxis=dict(title="Vendor-involved share", range=[0, 100], ticksuffix="%", gridcolor="#EEF1F5"))
    cap2 = ("The share of breaches stays near a third every year. The share of people swings with a handful of giant "
            "breaches; switch off Change Healthcare to see 2024 without it.")
else:
    col = "sum" if metric == "People affected" else "count"
    for grp in [VENDOR, INHOUSE]:
        sub = by_year[by_year["group"] == grp]
        fig2.add_bar(x=sub["year"], y=sub[col], name=grp, marker_color=COLORS[grp],
                     text=[fmt(v) for v in sub[col]], textposition="outside",
                     hovertemplate="%{x} · " + grp + ": %{y:,.0f}<extra></extra>")
    fig2.update_layout(**LAYOUT, barmode="group", height=420, xaxis=dict(dtick=1, title=None),
                       yaxis=dict(title=metric, gridcolor="#EEF1F5"))
    cap2 = ("Breach counts are steady; vendor damage spikes in 2023–2024. "
            "Use the sidebar switch to see how much of 2024 is Change Healthcare alone.")
st.plotly_chart(fig2, width="stretch")
st.caption(cap2)

# ---------------------------------------------------------------- chart 3: size ladder
st.markdown("<div class='section'>3 · The bigger the breach, the more likely a vendor is behind it</div>",
            unsafe_allow_html=True)
left, right = st.columns([3, 2])
with left:
    ladder = (df.groupby("size", observed=False)["group"].apply(lambda s: pct((s == VENDOR).sum(), len(s)))
              .reindex(SIZE_LABELS).fillna(0))
    counts = df.groupby("size", observed=False).size().reindex(SIZE_LABELS).fillna(0)
    fig3 = go.Figure(go.Bar(x=SIZE_LABELS, y=ladder.values, marker_color=[C_INHOUSE] * 3 + [C_VENDOR],
                            text=[f"{v:.0f}%" for v in ladder.values], textposition="outside",
                            customdata=counts.values,
                            hovertemplate="%{x} people: %{y:.0f}% involved a vendor (of %{customdata:,} breaches)"
                                          "<extra></extra>"))
    fig3.add_hline(y=v_rep, line_dash="dot", line_color=C_MUTED,
                   annotation_text=f"overall vendor share {v_rep:.0f}%", annotation_position="top left")
    fig3.update_layout(**LAYOUT, height=400, showlegend=False,
                       xaxis=dict(title="People affected per breach"),
                       yaxis=dict(title="% of breaches involving a vendor", range=[0, 100], ticksuffix="%",
                                  gridcolor="#EEF1F5"))
    st.plotly_chart(fig3, width="stretch")
with right:
    st.markdown("**Set your own “large breach” line**")
    threshold = st.select_slider("A breach is “large” if it affected at least",
                                 options=[10_000, 50_000, 100_000, 250_000, 500_000, 1_000_000, 5_000_000],
                                 value=1_000_000, format_func=lambda v: f"{v:,} people",
                                 help="Interactive feature 4: move the line and see who is behind the big ones.")
    big = df[df["affected"] >= threshold]
    nb, vb = len(big), int((big["group"] == VENDOR).sum())
    st.metric("Large breaches", f"{nb:,}")
    st.metric("…involving a vendor", f"{pct(vb, nb):.0f}%", delta=f"{pct(vb, nb) - v_rep:+.0f} pts vs all breaches",
              delta_color="inverse")
    if nb:
        top = big.sort_values("affected", ascending=False).head(5)
        st.markdown("**Largest in this group**")
        for _, r in top.iterrows():
            dot = C_VENDOR if r["group"] == VENDOR else C_INHOUSE
            st.markdown(f"<span class='legend-dot' style='background:{dot};margin-left:0'></span>"
                        f"{r['name']} ({r['year']}) — {fmt(r['affected'])}", unsafe_allow_html=True)

# ---------------------------------------------------------------- chart 4: attack surface
st.markdown("<div class='section'>4 · Where vendor breaches happen</div>", unsafe_allow_html=True)
st.caption("Share of each group's breaches by where the data was stored. A breach can list more than one location.")
loc = df.assign(loc=df["location"].astype(str).str.split(r",\s*")).explode("loc")
loc_share = (loc.groupby(["group", "loc"]).size() / df.groupby("group").size()).mul(100).rename("pct").reset_index()
order = loc_share[loc_share["group"] == VENDOR].sort_values("pct")["loc"].tolist()
order += [x for x in loc_share["loc"].unique() if x not in order]
fig4 = go.Figure()
for grp in [INHOUSE, VENDOR]:
    sub = loc_share[loc_share["group"] == grp].set_index("loc").reindex(order).fillna(0)
    fig4.add_bar(y=order, x=sub["pct"], name=grp, orientation="h", marker_color=COLORS[grp],
                 text=[f"{v:.0f}%" for v in sub["pct"]], textposition="outside",
                 hovertemplate="%{y} · " + grp + ": %{x:.1f}% of breaches<extra></extra>")
fig4.update_layout(**{**LAYOUT, "legend": dict(orientation="h", y=1.08, x=0, traceorder="reversed", title=None)},
                   barmode="group", height=470, xaxis=dict(ticksuffix="%", gridcolor="#EEF1F5"))
st.plotly_chart(fig4, width="stretch")

# ---------------------------------------------------------------- chart 5: who is behind it
st.markdown("<div class='section'>5 · Which organizations drive the vendor totals</div>", unsafe_allow_html=True)
vend = df[df["group"] == VENDOR]
if len(vend):
    top = (vend.groupby("name").agg(reports=("affected", "size"), people=("affected", "sum"))
           .sort_values("people", ascending=False).head(10))
    top_share = pct(top["people"].sum(), vend["affected"].sum())
    top_reports = pct(top["reports"].sum(), len(vend))
    st.caption(f"The 10 largest vendor-involved reports below hold {top_share:.0f}% of all people affected through vendors, "
               f"but only {top_reports:.1f}% of vendor breaches. The name shown is whoever filed the report, which is "
               f"often the vendor itself (HHS does not name the vendor on provider-filed reports).")
    fig5 = go.Figure(go.Bar(
        y=[n if len(n) <= 36 else n[:35] + "…" for n in top.index][::-1], x=top["people"][::-1], orientation="h", marker_color=C_VENDOR,
        text=[fmt(v) for v in top["people"][::-1]], textposition="outside",
        customdata=np.stack([top["reports"][::-1], 100 * top["people"][::-1] / vend["affected"].sum()], axis=-1),
        hovertemplate="%{y}<br>%{x:,.0f} people in %{customdata[0]} report(s) "
                      "(%{customdata[1]:.1f}% of vendor total)<extra></extra>"))
    fig5.update_layout(**{**LAYOUT, "margin": dict(l=10, r=40, t=20, b=10)}, height=420, showlegend=False,
                       xaxis=dict(title="People affected", gridcolor="#EEF1F5", range=[0, top["people"].max() * 1.15]))
    st.plotly_chart(fig5, width="stretch")
else:
    st.info("No vendor-involved breaches match these filters.")

# ---------------------------------------------------------------- chart 6: who gets hit
st.markdown("<div class='section'>6 · Where vendors show up most</div>", unsafe_allow_html=True)
by = st.radio("Slice by", ["Who filed the report (entity type)", "State (10 busiest)"], horizontal=True,
              help="Interactive feature 5: see which kinds of organizations and which states have the most vendor involvement.")
if by.startswith("State"):
    key = "state"
    busy = df[key].value_counts().head(10).index
    sl = df[df[key].isin(busy)]
else:
    key, sl = "entity", df
rows = (sl.groupby(key).agg(n=("group", "size"), v=("group", lambda s: (s == VENDOR).sum())).query("n > 0"))
rows["share"] = 100 * rows["v"] / rows["n"]
rows = rows.sort_values("share")
fig6 = go.Figure(go.Bar(y=rows.index, x=rows["share"], orientation="h", marker_color=C_VENDOR,
                        text=[f"{s:.0f}%  (n={n:,})" for s, n in zip(rows["share"], rows["n"])], textposition="outside",
                        hovertemplate="%{y}: %{x:.1f}% of %{customdata:,} breaches involved a vendor<extra></extra>",
                        customdata=rows["n"]))
fig6.update_layout(**{**LAYOUT, "margin": dict(l=10, r=70, t=20, b=10)}, height=max(260, 55 * len(rows) + 90), showlegend=False,
                   xaxis=dict(range=[0, 115], ticksuffix="%", gridcolor="#EEF1F5", title="% of breaches involving a vendor"))
st.plotly_chart(fig6, width="stretch")
st.caption("Reports filed by a Business Associate itself are almost always vendor breaches by definition. "
           "Among providers and health plans, vendor involvement is lower." if key == "entity" else
           "State counts are reported breaches, not risk per organization; small states are left out.")

# ---------------------------------------------------------------- findings -> actions
def share_in(group, mask):
    sub = df[df["group"] == group]
    return pct(mask(sub).sum(), len(sub))


hack_v = share_in(VENDOR, lambda s: s["type"].astype(str).str.contains("Hacking"))
hack_i = share_in(INHOUSE, lambda s: s["type"].astype(str).str.contains("Hacking"))
srv_v = share_in(VENDOR, lambda s: s["location"].astype(str).str.contains("Network Server"))
srv_i = share_in(INHOUSE, lambda s: s["location"].astype(str).str.contains("Network Server"))
big_ref = df[df["affected"] >= threshold]
big_v = pct((big_ref["group"] == VENDOR).sum(), len(big_ref))

st.markdown("<div class='section'>From findings to action</div>", unsafe_allow_html=True)
st.caption("Numbers below update with the filters.")
cards = [
    ("Finding 1", "A minority of breaches, a majority of the harm",
     f"{v_rep:.0f}% of breaches involved a vendor, but they account for {v_ppl:.0f}% of people affected.",
     "Tier vendors by data exposure",
     "Inventory every business associate, rank them by how much patient data they hold, and give the top tier "
     "the deepest review (security audits such as SOC 2 or HITRUST, annual reassessment)."),
    ("Finding 2", "Rare but catastrophic",
     f"The typical (median) vendor breach hit {fmt(g.loc[VENDOR, 'median'])} people vs {fmt(g.loc[INHOUSE, 'median'])} "
     f"in-house, yet {big_v:.0f}% of breaches of {fmt(threshold)}+ people involved a vendor (follows the slider in section 3). One vendor serves many providers.",
     "Contract for security and plan for failure",
     "Write requirements into business associate agreements: encryption, multi-factor login, breach notice "
     "within 72 hours, audit rights, cyber insurance. Keep a backup plan for critical vendors."),
    ("Finding 3", "Servers get hacked, not inboxes",
     f"{hack_v:.0f}% of vendor breaches were hacking (in-house {hack_i:.0f}%), and {srv_v:.0f}% hit network "
     f"servers (in-house {srv_i:.0f}%).",
     "Lock down vendor access",
     "Give vendors only the data and systems they need, require multi-factor login for every vendor connection, "
     "separate vendor access from core networks, and monitor it continuously."),
]
cc = st.columns(3)
for c, (tag, head, body, act_head, act_body) in zip(cc, cards):
    c.markdown(f"<div class='card'><div class='tag'>{tag}</div><h4>{head}</h4><p>{body}</p>"
               f"<hr style='margin:.6rem 0;border:none;border-top:1px solid #E6EAF0'>"
               f"<div class='tag' style='color:{C_INHOUSE}'>Recommended control</div><h4>{act_head}</h4>"
               f"<p>{act_body}</p></div>", unsafe_allow_html=True)

# ---------------------------------------------------------------- records
st.markdown("<div class='section'>Explore the records</div>", unsafe_allow_html=True)
q = st.text_input("Search by organization name", placeholder="e.g., Change Healthcare, Kaiser, HCA")
table = df if not q else df[df["name"].astype(str).str.contains(q, case=False, regex=False)]
show = (table.sort_values("affected", ascending=False)
        [["name", "group", "entity", "state", "year", "affected", "type", "location"]]
        .rename(columns={"name": "Organization", "group": "Vendor involvement", "entity": "Entity type",
                         "state": "State", "year": "Year", "affected": "People affected",
                         "type": "Breach type", "location": "Where the data was"}))
st.dataframe(show, width="stretch", hide_index=True, height=360,
             column_config={"People affected": st.column_config.NumberColumn(format="%d"),
                            "Year": st.column_config.NumberColumn(format="%d")})
st.download_button("Download these records (CSV)", show.to_csv(index=False).encode("utf-8"),
                   file_name="third_party_breaches_filtered.csv", mime="text/csv")

# ---------------------------------------------------------------- limitations
with st.expander("What this data cannot tell us", expanded=False):
    st.markdown("""
- **Only breaches of 500+ people.** Smaller incidents never reach this portal.
- **No probabilities.** Report counts show what was reported, not how likely any one organization is to be breached.
- **People are double-counted.** “People affected” is summed across reports; the same patient can appear in several.
- **Self-reported, often early estimates.** Organizations file the numbers, and they are revised over time.
- **Yes/no vendor flag only.** *Business Associate Present* does not say what the vendor did, whether it caused
  the breach, or which vendor it was. One vendor incident can appear as many separate reports.
- **Patterns, not causes.** We can show vendor breaches are more often the giant ones; we cannot prove vendors cause larger breaches.
- **Snapshot.** Data exported from the HHS portal (see snapshot date below); reports filed later or revised are not included.
""")
st.caption("Source: U.S. Department of Health and Human Services, Office for Civil Rights, Breach Portal "
           "(ocrportal.hhs.gov/ocr/breach), current and archived reports, submissions Jan 2020 – Dec 2025. "
           "Data snapshot: " + snapshot_date() + ". Team 4: Rami Smadi, Leith Smadi, Nauman Sadaqat · CYBR/FIN/RMIS 4354, UT Dallas, Fall 2026.")
