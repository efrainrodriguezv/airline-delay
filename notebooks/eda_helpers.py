"""Shared setup for the FlightWise EDA notebook: paths, DuckDB connection, cached queries, chart style.

Kept out of the notebook so the notebook reads as analysis, not plumbing.
"""
from __future__ import annotations

import os
import textwrap
from pathlib import Path

import duckdb
import numpy as np
import matplotlib as mpl
import matplotlib.pyplot as plt
import pandas as pd


# ---------------------------------------------------------------- paths
def _repo_root(start: Path | None = None) -> Path:
    p = (start or Path.cwd()).resolve()
    for cand in [p, *p.parents]:
        if (cand / "CLAUDE.md").exists() and (cand / "spark").is_dir():
            return cand
    return p


ROOT = _repo_root()
# Curated Parquet written by spark/bronze_to_silver.py: <DATA>/flights and <DATA>/rotation,
# both hive-partitioned Year=YYYY/Month=M. Override with FW_DATA=/some/path.
DATA = Path(os.environ.get("FW_DATA", ROOT / "data" / "curated")).expanduser()
CACHE = ROOT / "data" / "eda_cache"        # gitignored (data/): DuckDB file with cached aggregates
FIG = ROOT / "docs" / "figures"            # committed: presentation PNGs

# Operating regional carriers (fly under a major's code). Same list as
# verification/late_aircraft_share.sql plus three that only appear in older years
# (QX Horizon, EV ExpressJet/ASA, XE ExpressJet).
REGIONAL = ("OO", "YX", "9E", "MQ", "OH", "YV", "ZW", "G7", "PT", "C5", "QX", "EV", "XE")

CARRIER_NAMES = {
    "AA": "American", "AS": "Alaska", "B6": "JetBlue", "DL": "Delta", "F9": "Frontier",
    "G4": "Allegiant", "HA": "Hawaiian", "NK": "Spirit", "UA": "United", "WN": "Southwest",
    "VX": "Virgin America", "US": "US Airways", "CO": "Continental", "NW": "Northwest",
    "FL": "AirTran", "HP": "America West", "TZ": "ATA", "DH": "Independence Air", "AQ": "Aloha",
    "OO": "SkyWest", "YX": "Republic", "9E": "Endeavor", "MQ": "Envoy", "OH": "PSA",
    "YV": "Mesa", "ZW": "Air Wisconsin", "G7": "GoJet", "PT": "Piedmont", "C5": "CommuteAir",
    "QX": "Horizon", "EV": "ExpressJet", "XE": "ExpressJet (XE)", "MX": "Breeze",
}


# ---------------------------------------------------------------- DuckDB
def connect(memory_limit: str | None = None) -> duckdb.DuckDBPyConnection:
    """File-backed DuckDB so cached aggregates survive kernel restarts.

    The Parquet itself is never copied into DuckDB: `flights` and `rotation` are views,
    and DuckDB reads only the columns and Year/Month partitions each query touches.
    """
    for sub in ("flights", "rotation"):
        if not (DATA / sub).is_dir():
            raise FileNotFoundError(
                f"{DATA / sub} not found. Download the curated Parquet first (see the notebook's "
                "first cell) or set FW_DATA to its folder.")
    CACHE.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(CACHE / "eda.duckdb"))
    con.execute(f"SET temp_directory = '{CACHE / 'spill'}'")   # window queries spill here, not to RAM
    if memory_limit or os.environ.get("FW_MEM"):
        con.execute(f"SET memory_limit = '{memory_limit or os.environ['FW_MEM']}'")
    con.execute("SET preserve_insertion_order = false")         # lets big scans stream
    for sub in ("flights", "rotation"):
        con.execute(f"""
            CREATE OR REPLACE VIEW {sub} AS
            SELECT * FROM read_parquet('{DATA / sub}/*/*/*.parquet', hive_partitioning = true)
        """)
    return con


def q(con: duckdb.DuckDBPyConnection, name: str, sql: str, refresh: bool = False) -> pd.DataFrame:
    """Run `sql` once, keep the result as table `name` in the cache DB, return it as a DataFrame.

    Full-history scans take seconds to minutes; re-running chart cells should not repeat them.
    Pass refresh=True (or set REFRESH=True in the notebook) after the Parquet changes.
    """
    if refresh:
        con.execute(f"DROP TABLE IF EXISTS {name}")
    con.execute(f"CREATE TABLE IF NOT EXISTS {name} AS {sql}")
    return con.execute(f"SELECT * FROM {name}").df()


# ---------------------------------------------------------------- chart style
# Reference palette (validated for colour-vision deficiency in adjacent order).
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
BLUE, ORANGE = SERIES[0], SERIES[1]
INK, INK2 = "#191919", "#666666"
GRID, AXIS = "#e7e7e7", "#c2c2c2"
MUTED = "#b8b8b8"                     # de-emphasised marks (context, not the story)
SOURCE = "Source: BTS On-Time Performance (Reporting Carrier), 2003–2025. FlightWise analysis."

W, H = 11, 6.2                        # inches; ~16:9 for slides


def style() -> None:
    mpl.rcParams.update({
        "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
        "font.family": "sans-serif",
        "font.sans-serif": ["Helvetica Neue", "Helvetica", "Inter", "Arial", "DejaVu Sans"],
        "font.size": 11, "text.color": INK,
        "axes.edgecolor": AXIS, "axes.linewidth": 1, "axes.labelcolor": INK2, "axes.labelsize": 11,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 1,
        "axes.axisbelow": True, "axes.titlesize": 12, "axes.titleweight": "semibold",
        "axes.titlelocation": "left", "axes.titlecolor": INK, "axes.titlepad": 10,
        "xtick.color": INK2, "ytick.color": INK2, "xtick.labelsize": 10, "ytick.labelsize": 10,
        "xtick.major.size": 0, "ytick.major.size": 0, "xtick.major.pad": 6, "ytick.major.pad": 6,
        "lines.linewidth": 2, "lines.solid_capstyle": "round", "lines.solid_joinstyle": "round",
        "legend.frameon": False, "legend.fontsize": 10, "legend.labelcolor": INK2,
        "figure.dpi": 110, "savefig.dpi": 200,
    })


def frame(title: str, subtitle: str = "", nrows: int = 1, ncols: int = 1, source: str = SOURCE,
          size: tuple[float, float] = (W, H), **kw):
    """Figure with a left-aligned takeaway title, a subtitle and a source line."""
    fig, axes = plt.subplots(nrows, ncols, figsize=size, **kw)
    # Wrap long titles instead of letting them run off the slide; push the plot down to fit.
    t_lines = textwrap.wrap(title, 88)
    s_lines = textwrap.wrap(subtitle, 135) if subtitle else []
    y = 0.955
    fig.text(0.035, y, "\n".join(t_lines), fontsize=16, fontweight="semibold", color=INK, va="top",
             linespacing=1.25)
    y -= 0.062 * len(t_lines) + 0.012
    if s_lines:
        fig.text(0.035, y, "\n".join(s_lines), fontsize=11.5, color=INK2, va="top", linespacing=1.35)
        y -= 0.044 * len(s_lines)
    top = y - (0.07 if nrows * ncols > 1 else 0.045)
    fig.text(0.035, 0.025, source, fontsize=8.5, color=INK2, va="bottom")
    fig.subplots_adjust(left=0.085, right=0.965, top=top, bottom=0.14, wspace=0.22, hspace=0.45)
    return fig, axes


def save(fig, name: str) -> Path:
    FIG.mkdir(parents=True, exist_ok=True)
    path = FIG / f"{name}.png"
    fig.savefig(path)
    return path


def pct_axis(ax, axis: str = "y", decimals: int | None = None) -> None:
    """Percent ticks at clean steps (1/2/5/10 x 10^k); decimals=None picks the fewest that keep ticks distinct."""
    a = ax.yaxis if axis == "y" else ax.xaxis
    a.set_major_locator(mpl.ticker.MaxNLocator(nbins=6, steps=[1, 2, 2.5, 5, 10]))
    if decimals is not None:
        a.set_major_formatter(mpl.ticker.PercentFormatter(xmax=100, decimals=decimals))
        return
    def f(v, _):
        ticks = a.get_majorticklocs()
        step = min((abs(t2 - t1) for t1, t2 in zip(ticks, ticks[1:]) if t2 != t1), default=1)
        d = 0 if step >= 1 else int(np.ceil(-np.log10(step) - 1e-9))
        return f"{v:.{d}f}%"
    a.set_major_formatter(mpl.ticker.FuncFormatter(f))


def year_axis(ax) -> None:
    ax.xaxis.set_major_locator(mpl.ticker.MaxNLocator(integer=True, nbins=8))


def compact_axis(ax, axis: str = "y") -> None:
    # One style per axis: compact (K/M/B) as soon as the axis reaches 10,000.
    a_ = ax.yaxis if axis == "y" else ax.xaxis
    lim = max(abs(x) for x in (ax.get_ylim() if axis == "y" else ax.get_xlim()))
    def f(v, _):
        if lim < 1e4: return f"{v:,.0f}"
        if lim >= 1e9: return f"{v/1e9:g}B"
        if lim >= 1e6: return f"{v/1e6:g}M"
        return f"{v/1e3:g}K"
    a_.set_major_formatter(mpl.ticker.FuncFormatter(f))


def end_label(ax, x, y, text, dx=6, dy=0, color=INK, **kw) -> None:
    """Value at the end of a line (text in ink, never the series colour)."""
    ax.annotate(text, (x, y), xytext=(dx, dy), textcoords="offset points", va="center",
                fontsize=10.5, color=color, **kw)
