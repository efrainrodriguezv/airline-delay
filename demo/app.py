"""Executive briefing app: what propagated delay costs an airline, where, and what its 10-K says.

Role-play for the final demo: a consulting partner walks an airline executive through the findings.
Everything on screen is read live from MongoDB Atlas (database `flightwise`), the same serving layer
Claude queries over MCP in verification/MCP_DEMO.md. Read-only: the app never writes.

    export MONGODB_URI='mongodb+srv://<user>:<url-encoded password>@<cluster>/'   # never commit this
    pip install -r demo/requirements.txt
    streamlit run demo/app.py
"""
import os
from pathlib import Path

import altair as alt
import pandas as pd
import pydeck as pdk
import streamlit as st
from pymongo import MongoClient

FIRM = "Flightwise Advisory"          # fictional firm for the role-play
SCENARIOS = {"low": "Low (crew + other)", "base": "Base (ex. ownership)", "high": "High (full A4A)"}
ASSETS = Path(__file__).resolve().parent / "assets"
LOGOS = ASSETS / "logos"   # filled by demo/fetch_logos.py
ACCENT, AMPLIFY, MUTED = "#1f4e79", "#c0392b", "#9aa5b1"

st.set_page_config(page_title=f"{FIRM} | Delay cost briefing", page_icon="✈️", layout="wide")


# ---------- data access (one function per Mongo query, cached so the recording stays fast) ----------

@st.cache_resource
def get_db():
    uri = os.environ.get("MONGODB_URI")
    if not uri:
        st.error("Set MONGODB_URI in the terminal before `streamlit run` (see demo/README.md).")
        st.stop()
    client = MongoClient(uri, appname="flightwise-demo", serverSelectionTimeoutMS=10000)
    return client[os.environ.get("MONGODB_DB", "flightwise")]


@st.cache_data(ttl=3600)
def profiles(year):
    """carrier_profiles for one year: one row per carrier."""
    docs = get_db().carrier_profiles.find({"year": year}, {"top_hubs": 0, "cost_source": 0})
    df = pd.json_normalize(list(docs))
    return df.sort_values("propagated_cost_usd.base", ascending=False).reset_index(drop=True)


@st.cache_data(ttl=3600)
def industry_by_year():
    """Total propagated cost per year, all carriers, three scenarios (MQL $group)."""
    rows = get_db().carrier_profiles.aggregate([
        {"$group": {"_id": "$year",
                    "low": {"$sum": "$propagated_cost_usd.low"},
                    "base": {"$sum": "$propagated_cost_usd.base"},
                    "high": {"$sum": "$propagated_cost_usd.high"},
                    "legs": {"$sum": "$flown_legs"}}},
        {"$sort": {"_id": 1}},
    ])
    return pd.DataFrame(list(rows)).rename(columns={"_id": "year"})


@st.cache_data(ttl=3600)
def hubs(carrier, year):
    """hub_amplification rows for one carrier and year (hub = origin airport)."""
    docs = get_db().hub_amplification.find({"carrier": carrier, "year": year})
    return pd.json_normalize(list(docs))


@st.cache_data(ttl=3600)
def peer_pass_through(year, min_hubs=10):
    """MCP demo Q1: weighted pass-through per carrier (only hubs with a rating, carriers with 10+ rated hubs)."""
    rows = get_db().hub_amplification.aggregate([
        {"$match": {"year": year, "pass_through_pct": {"$ne": None}}},
        {"$group": {"_id": "$carrier", "name": {"$first": "$carrier_name"}, "hubs_rated": {"$sum": 1},
                    "amplifying_hubs": {"$sum": {"$cond": [{"$gt": ["$pass_through_pct", 100]}, 1, 0]}},
                    "turns": {"$sum": "$late_inbound_turns"},
                    "w": {"$sum": {"$multiply": ["$pass_through_pct", "$late_inbound_turns"]}}}},
        {"$match": {"hubs_rated": {"$gte": min_hubs}}},
        {"$project": {"name": 1, "hubs_rated": 1, "amplifying_hubs": 1,
                      "pass_through_pct": {"$round": [{"$divide": ["$w", "$turns"]}, 1]}}},
        {"$sort": {"pass_through_pct": -1}},
    ])
    return pd.DataFrame(list(rows)).rename(columns={"_id": "carrier"})


@st.cache_data(ttl=3600)
def filing_carriers():
    return sorted(get_db().filings.distinct("carrier"))


@st.cache_data(ttl=3600)
def search_filings(query, carrier, fiscal_year, limit=3):
    """MCP demo Q3: Atlas Search ($search on index filings_text) with exact carrier/year filters."""
    filters = [{"equals": {"path": "carrier", "value": carrier}}]
    if fiscal_year:
        filters.append({"equals": {"path": "fiscal_year", "value": fiscal_year}})
    rows = get_db().filings.aggregate([
        {"$search": {"index": "filings_text",
                     "compound": {"must": [{"text": {"query": query, "path": "text"}}], "filter": filters},
                     "highlight": {"path": "text", "maxNumPassages": 2}}},
        {"$limit": limit},
        {"$project": {"section_title": 1, "fiscal_year": 1, "company": 1, "url": 1, "text": 1,
                      "score": {"$meta": "searchScore"}, "highlights": {"$meta": "searchHighlights"}}},
    ])
    return list(rows)


@st.cache_data
def airports():
    """IATA code -> name, lat, lon (OurAirports, bundled in assets/airports.csv)."""
    return pd.read_csv(ASSETS / "airports.csv")


def hub_map(h, cost_col):
    """Bubble map of one carrier's airports: size = cost, red = amplifies (pass-through > 100%)."""
    m = h.merge(airports(), on="hub", how="inner")
    m["cost_m"] = (m[cost_col] / 1e6).round(1)
    m["pt"] = m["pass_through_pct"].round(1).astype(str).replace("nan", "not rated")
    m["color"] = [[192, 57, 43, 200] if p > 100 else [31, 78, 121, 170] if p == p else [154, 165, 177, 140]
                  for p in m["pass_through_pct"]]        # p == p is False for NaN (unrated)
    m["radius"] = (m[cost_col] / m[cost_col].max()) ** 0.5 * 120_000   # area proportional to cost
    layer = pdk.Layer("ScatterplotLayer", m, get_position=["lon", "lat"], get_radius="radius",
                      get_fill_color="color", pickable=True, stroked=True, get_line_color=[255, 255, 255],
                      line_width_min_pixels=1, radius_min_pixels=3)
    view = pdk.ViewState(latitude=38.5, longitude=-96, zoom=3.1)
    tip = {"html": "<b>{hub}</b> {name}<br/>Cost ${cost_m}M · pass-through {pt}%"}
    return pdk.Deck(layers=[layer], initial_view_state=view, tooltip=tip, map_style="light")


def show_logo(code, where=st, width=120):
    """Airline logo if fetch_logos.py downloaded it, else the IATA code as text."""
    path = LOGOS / f"{code}.png"
    if path.exists():
        where.image(str(path), width=width)
    else:
        where.markdown(f"<div style='font-size:2rem;font-weight:700;color:{ACCENT}'>{code}</div>",
                       unsafe_allow_html=True)


def money(x):
    return f"${x / 1e9:,.2f}B" if x >= 1e9 else f"${x / 1e6:,.1f}M"


# ---------- sidebar: the executive's airline and the assumptions ----------

st.sidebar.markdown(f"### {FIRM}")
st.sidebar.caption("Confidential briefing · prepared for airline leadership")
year = st.sidebar.selectbox("Year", list(range(2025, 2014, -1)), index=0)
prof = profiles(year)
names = dict(zip(prof["carrier"], prof["carrier_name"]))
default = list(prof["carrier"]).index("AA") if "AA" in names else 0
carrier = st.sidebar.selectbox("Airline", list(prof["carrier"]), index=default,
                               format_func=lambda c: f"{names[c]} ({c})")
scenario = st.sidebar.radio("Cost per minute scenario", list(SCENARIOS), index=1, format_func=SCENARIOS.get)
rate = prof["cost_per_min_usd." + scenario].iloc[0]
st.sidebar.caption(f"${rate:,.2f} per delay minute, A4A 2025 (DOT Form 41). Same rate for every carrier, "
                   "so regional carriers are overstated.")

me = prof[prof["carrier"] == carrier].iloc[0]
cost_col = "propagated_cost_usd." + scenario
name = me["carrier_name"]

logo_col, title_col = st.columns([1, 7], vertical_alignment="center")
show_logo(carrier, logo_col)
title_col.title(f"What late aircraft cost {name}")
st.caption(f"{FIRM} · {year} · propagated delay = a late inbound aircraft delaying its next flight "
           "(BTS LateAircraftDelay minutes × airline cost per block minute)")

tab_ind, tab_me, tab_peer, tab_10k = st.tabs(
    ["1 · The industry problem", f"2 · {name}'s exposure", "3 · Peer benchmark", "4 · What your 10-K says"])

# ---------- 1. industry ----------
with tab_ind:
    ind = industry_by_year()
    ind = ind[ind["year"] >= 2004]           # cause codes start Jun 2003, so 2004 is the first full year
    this = ind[ind["year"] == year].iloc[0]
    c1, c2, c3 = st.columns(3)
    c1.metric(f"U.S. airlines, {year}", money(this[scenario]), help="Sum over all reporting carriers")
    c2.metric("Range across scenarios", f"{money(this['low'])} – {money(this['high'])}")
    c3.metric(f"Cumulative {int(ind['year'].min())}–{int(ind['year'].max())}", money(ind[scenario].sum()))
    chart = alt.Chart(ind).mark_area(color=ACCENT, opacity=0.15).encode(
        x=alt.X("year:O", title=None), y=alt.Y("low:Q", title="USD (2025 dollars)"), y2="high:Q"
    ) + alt.Chart(ind).mark_line(color=ACCENT, point=True).encode(
        x="year:O", y=alt.Y(f"{scenario}:Q", axis=alt.Axis(format="$.2s")),
        tooltip=[alt.Tooltip("year:O"), alt.Tooltip(f"{scenario}:Q", format="$,.0f", title="cost")])
    st.altair_chart(chart.properties(height=320), width="stretch")
    st.caption("Line = selected scenario; band = low to high. All years priced at the 2025 rate.")

# ---------- 2. this airline ----------
with tab_me:
    rank = int(prof.index[prof["carrier"] == carrier][0]) + 1
    network_per_leg = prof[cost_col].sum() / prof["flown_legs"].sum()
    my_per_leg = me[cost_col] / me["flown_legs"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Propagated delay cost", money(me[cost_col]), f"#{rank} of {len(prof)} carriers", delta_color="off")
    c2.metric("Cost per flight flown", f"${my_per_leg:,.0f}", f"{my_per_leg - network_per_leg:+,.0f} vs network avg",
              delta_color="inverse")
    c3.metric("Late-aircraft minutes", f"{me['late_aircraft_min'] / 1e6:,.2f}M")
    c4.metric("Share of delay from late aircraft", f"{me['late_aircraft_share_pct']:.1f}%")

    h_all = hubs(carrier, year)
    if h_all.empty:
        st.info("No hub rows for this carrier and year.")
    else:
        st.subheader(f"Where it comes from: {len(h_all)} airports")
        st.pydeck_chart(hub_map(h_all, cost_col), height=420)
        st.caption("Bubble area = propagated delay cost. Red = pass-through above 100% (the airport amplifies "
                   "delay), blue = absorbs part of it, grey = too few late inbound turns to rate. Hover for numbers.")
        h = h_all.sort_values(cost_col, ascending=False).head(10)
        h["amplifies"] = h["pass_through_pct"] > 100
        st.subheader("Top 10 airports by cost")
        bars = alt.Chart(h).mark_bar().encode(
            y=alt.Y("hub:N", sort="-x", title=None),
            x=alt.X(f"{cost_col}:Q", title="Propagated delay cost (USD)", axis=alt.Axis(format="$.2s")),
            color=alt.condition("datum.amplifies", alt.value(AMPLIFY), alt.value(ACCENT)),
            tooltip=["hub", alt.Tooltip(f"{cost_col}:Q", format="$,.0f", title="cost"),
                     alt.Tooltip("share_of_carrier_cost_pct:Q", format=".1f", title="% of airline cost"),
                     alt.Tooltip("pass_through_pct:Q", format=".1f", title="pass-through %")])
        st.altair_chart(bars.properties(height=330), width="stretch")
        top = h.iloc[0]
        st.markdown(f"**{top['hub']} alone is {top['share_of_carrier_cost_pct']:.1f}% of {name}'s cost "
                    f"({money(top[cost_col])}).** Red bars are airports where pass-through is above 100%: "
                    "the station adds delay on top of what arrives, instead of absorbing it.")
        st.dataframe(
            h[["hub", cost_col, "share_of_carrier_cost_pct", "pass_through_pct", "departures", "mean_dep_delay_min"]]
            .rename(columns={cost_col: "cost (USD)", "share_of_carrier_cost_pct": "% of airline cost",
                             "pass_through_pct": "pass-through %", "mean_dep_delay_min": "avg dep delay (min)"}),
            hide_index=True, width="stretch",
            column_config={"cost (USD)": st.column_config.NumberColumn(format="$%,.0f"),
                           "% of airline cost": st.column_config.NumberColumn(format="%.1f"),
                           "pass-through %": st.column_config.NumberColumn(format="%.1f"),
                           "avg dep delay (min)": st.column_config.NumberColumn(format="%.1f")})

# ---------- 3. peers ----------
with tab_peer:
    left, right = st.columns(2)
    with left:
        st.subheader("Cost per flight flown")
        per_leg = prof.assign(per_leg=prof[cost_col] / prof["flown_legs"])
        per_leg = per_leg.sort_values(cost_col, ascending=False).head(15)   # the 15 largest by total cost
        per_leg["you"] = per_leg["carrier"] == carrier
        st.altair_chart(alt.Chart(per_leg).mark_bar().encode(
            y=alt.Y("carrier_name:N", sort="-x", title=None),
            x=alt.X("per_leg:Q", title="USD per flight", axis=alt.Axis(format="$,.0f")),
            color=alt.condition("datum.you", alt.value(ACCENT), alt.value(MUTED)),
            tooltip=["carrier_name", alt.Tooltip("per_leg:Q", format="$,.2f")],
        ).properties(height=380), width="stretch")
        st.caption(f"15 largest carriers by total cost. Network average ${network_per_leg:,.0f} per flight.")
    with right:
        st.subheader("Do hubs absorb or amplify delay?")
        peers = peer_pass_through(year)
        if peers.empty:
            st.info("No rated hubs for this year.")
        else:
            peers["you"] = peers["carrier"] == carrier
            base = alt.Chart(peers).encode(y=alt.Y("name:N", sort="-x", title=None))
            st.altair_chart((base.mark_bar().encode(
                x=alt.X("pass_through_pct:Q", title="Weighted pass-through %", scale=alt.Scale(zero=False)),
                color=alt.condition("datum.you", alt.value(ACCENT), alt.value(MUTED)),
                tooltip=["name", "pass_through_pct", "hubs_rated", "amplifying_hubs"])
                + alt.Chart(pd.DataFrame({"x": [100]})).mark_rule(color=AMPLIFY, strokeDash=[4, 4]).encode(x="x:Q")
            ).properties(height=380), width="stretch")
            st.caption("Share of a late inbound aircraft's delay that reappears on its next departure. "
                       "Above 100% (dashed line) the hubs add delay. Carriers with 10+ rated hubs.")

# ---------- 4. the 10-K ----------
with tab_10k:
    have = filing_carriers()
    if carrier not in have:
        st.info(f"No 10-K passages loaded for {name}. Filings cover: {', '.join(have)}.")
    else:
        c1, c2 = st.columns([3, 1])
        query = c1.text_input("Search the annual report", "air traffic control delays")
        fy = c2.selectbox("Fiscal year", [2025, 2024, 2023, None], format_func=lambda y: str(y) if y else "All")
        hits = search_filings(query, carrier, fy) if query else []
        if not hits:
            st.info("No matching passages.")
        for hit in hits:
            snippet = " … ".join(  # bold the search hits; escape $ so Streamlit doesn't read it as LaTeX
                "".join(f"**{t['value']}**" if t["type"] == "hit" else t["value"] for t in hl["texts"])
                for hl in hit.get("highlights", [])).replace("$", "\\$")
            with st.container(border=True):
                st.markdown(f"**{hit['company']} · FY{hit['fiscal_year']} 10-K · {hit['section_title']}** "
                            f"· score {hit['score']:.2f} · [EDGAR]({hit['url']}) · `{hit['_id']}`")
                st.markdown(snippet or hit["text"][:600].replace("$", "\\$"))
                with st.expander("Full passage"):
                    st.text(hit["text"])
        st.caption("Atlas Search (index filings_text) over Items 1, 1A, 2 and 7 of the last three 10-Ks.")

with st.expander("Method and sources"):
    st.markdown(
        "- **Delay minutes:** BTS On-Time Performance, `LateAircraftDelay`, attributed to the operating carrier.\n"
        f"- **Dollars:** A4A U.S. Passenger Carrier Delay Costs, 2025 cost per block minute; scenario now: "
        f"{SCENARIOS[scenario]} = ${rate:,.2f}/min. Airline cost only (no passenger time).\n"
        "- **Pass-through:** per carrier and origin airport, from aircraft rotations (same tail number), "
        "airports with 200+ late inbound turns.\n"
        "- **Logos:** used only to identify each carrier; trademarks belong to the airlines (demo/assets/logos/SOURCE.txt).\n"
        "- **Checks:** every headline number was recomputed in DuckDB from the raw legs (verification/MCP_DEMO.md).")
