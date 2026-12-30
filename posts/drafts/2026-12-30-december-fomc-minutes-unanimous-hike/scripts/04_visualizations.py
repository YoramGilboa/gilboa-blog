"""
04_visualizations.py
====================
STEP 4 of the data pipeline. Run after 03_compute_stats.py.

This file draws every chart. index.qmd calls the same functions, so the
picture in the post and the PNG under images/ are one drawing, not two.

House style: Calibri (CI aliases it to Carlito), cream background, no top
or right spine, no grid, direct labels instead of a legend.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
CLEAN_DIR = POST_DIR / "data" / "clean"
IMG_DIR = POST_DIR / "images"

COLORS = {
    "ink": "#1F3A5F",
    "rust": "#B85C38",
    "green": "#2F6B4F",
    "gold": "#8C6A12",
    "slate": "#5C6B7A",
    "text": "#272727",
    "muted": "#6B6B6B",
    "background": "#F7F4EF",
    "zero": "#8A8178",
}


def year_text(year: int) -> str:
    return "26" if year == 2026 else str(year)


def configure() -> None:
    plt.rcParams.update(
        {
            "font.family": "Calibri",
            "font.size": 14,
            "axes.labelsize": 14,
            "xtick.labelsize": 13,
            "ytick.labelsize": 13,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": False,
            "axes.linewidth": 0.6,
            "axes.edgecolor": COLORS["muted"],
            "axes.labelcolor": COLORS["text"],
            "xtick.color": COLORS["text"],
            "ytick.color": COLORS["text"],
            "text.color": COLORS["text"],
            "figure.facecolor": COLORS["background"],
            "axes.facecolor": COLORS["background"],
            "savefig.facecolor": COLORS["background"],
            "figure.dpi": 120,
        }
    )


def _save(fig: plt.Figure, name: str) -> None:
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(IMG_DIR / name, dpi=150, bbox_inches="tight")


def _endpoint(ax, x, y, color: str) -> None:
    ax.scatter([x], [y], s=40, color=color, zorder=5, edgecolors="white", linewidths=0.8)


def _year_ticks(ax, start: pd.Timestamp, end: pd.Timestamp) -> None:
    ticks = list(pd.date_range(start, end, freq="QS"))
    if not ticks or ticks[0] != start:
        ticks = [start] + ticks
    ax.set_xticks(ticks)
    labels = []
    for stamp in ticks:
        labels.append(f"{stamp:%b}\n{year_text(stamp.year)}")
    ax.set_xticklabels(labels)


def target_path(daily: pd.DataFrame, stats: dict) -> plt.Figure:
    """Federal funds target range as a band, with the December hike labeled.

    The navy lines are the upper and lower bounds. The shaded band is the
    25-basis-point range the Committee sets. Meeting labels mark the July
    hold, the September hike, the October hold, and the December hike.
    """
    window = daily.loc["2025-01-01":"2026-12-30", ["fed_target_lower", "fed_target_upper"]]
    fig, ax = plt.subplots(figsize=(8.0, 5.0))
    ax.fill_between(
        window.index,
        window["fed_target_lower"],
        window["fed_target_upper"],
        color=COLORS["ink"],
        alpha=0.16,
        zorder=2,
        step="post",
    )
    ax.step(window.index, window["fed_target_upper"], where="post", color=COLORS["ink"], linewidth=2.0, zorder=3)
    ax.step(window.index, window["fed_target_lower"], where="post", color=COLORS["ink"], linewidth=2.0, zorder=3)
    marks = [
        (pd.Timestamp("2026-07-29"), 3.82, "July hold", "right"),
        (pd.Timestamp("2026-09-16"), 4.10, "Sept. hike", "right"),
        (pd.Timestamp("2026-10-28"), 3.58, "Oct. hold", "left"),
        (pd.Timestamp("2026-12-09"), 4.36, "Dec. hike", "left"),
    ]
    for stamp, y, label, align in marks:
        ax.axvline(stamp, color=COLORS["slate"], linewidth=0.7, linestyle="--", zorder=1)
        ax.text(stamp, y, f"{label}  " if align == "right" else f"  {label}", color=COLORS["slate"], fontsize=11, ha=align, va="bottom")
    end = window.index[-1]
    _endpoint(ax, end, float(window["fed_target_upper"].iloc[-1]), COLORS["ink"])
    _endpoint(ax, end, float(window["fed_target_lower"].iloc[-1]), COLORS["ink"])
    ax.text(
        end,
        float(window["fed_target_upper"].iloc[-1]) + 0.06,
        f"  {stats['target_upper']:.2f}%",
        color=COLORS["ink"],
        fontsize=12,
        va="bottom",
    )
    ax.text(
        end,
        float(window["fed_target_lower"].iloc[-1]) - 0.06,
        f"  {stats['target_lower']:.2f}%",
        color=COLORS["ink"],
        fontsize=12,
        va="top",
    )
    span = end - window.index[0]
    ax.set_xlim(window.index[0], end + span * 0.16)
    ax.set_ylim(3.40, 4.62)
    _year_ticks(ax, pd.Timestamp("2025-01-01"), pd.Timestamp("2027-01-01"))
    ax.set_ylabel("Target range, percent")
    fig.tight_layout()
    _save(fig, "target-path.png")


def core_pce(monthly: pd.DataFrame, stats: dict) -> plt.Figure:
    """Twelve-month core PCE inflation against the 2 percent goal.

    Core PCE excludes food and energy. The staff told the Committee that
    October core inflation was 3.3 percent. November, released after the
    meeting, is the last point on the line.
    """
    window = monthly.loc["2024-01-01":"2026-11-01", "core_pce_yoy"]
    fig, ax = plt.subplots(figsize=(8.0, 5.0))
    ax.plot(window.index, window, color=COLORS["rust"], linewidth=2.0, zorder=3)
    ax.axhline(stats["inflation_goal"], color=COLORS["slate"], linewidth=0.9, linestyle="--", zorder=2)
    ax.text(
        window.index[2],
        stats["inflation_goal"] + 0.08,
        "2% goal",
        color=COLORS["slate"],
        fontsize=12,
        va="bottom",
    )
    end = window.index[-1]
    _endpoint(ax, end, float(window.iloc[-1]), COLORS["rust"])
    ax.text(
        end,
        float(window.iloc[-1]),
        f"  {stats['core_pce_yoy']:.1f}%",
        color=COLORS["rust"],
        fontsize=12,
        va="center",
    )
    ax.axvline(pd.Timestamp("2026-10-01"), color=COLORS["gold"], linewidth=0.8, linestyle="--", zorder=1)
    ax.text(
        pd.Timestamp("2026-10-01"),
        2.78,
        "October 26\nstaff print  ",
        color=COLORS["gold"],
        fontsize=11,
        ha="right",
        va="center",
    )
    span = end - window.index[0]
    ax.set_xlim(window.index[0], end + span * 0.14)
    ticks = list(window.index[::4])
    if ticks[-1] != end:
        ticks.append(end)
    ax.set_xticks(ticks)
    labels = []
    for stamp in ticks:
        if stamp.month == 1 or stamp == ticks[0]:
            labels.append(f"{stamp:%b}\n{year_text(stamp.year)}")
        else:
            labels.append(f"{stamp:%b}")
    ax.set_xticklabels(labels)
    ax.set_ylabel("Change from a year earlier, percent")
    fig.tight_layout()
    _save(fig, "core-pce.png")


def two_year(daily: pd.DataFrame, stats: dict) -> plt.Figure:
    """The 2-year Treasury yield against the funds-rate midpoint.

    The 2-year yield is a market rate on a note that spans the next several
    FOMC meetings. The midpoint is the center of the Committee's target
    range. A holiday gap in the yield is left blank.
    """
    window = daily.loc["2026-01-02":"2026-12-30", ["dgs2", "fed_midpoint"]]
    fig, ax = plt.subplots(figsize=(8.0, 5.0))
    ax.plot(window.index, window["dgs2"], color=COLORS["rust"], linewidth=2.0, zorder=3)
    ax.step(window.index, window["fed_midpoint"], where="post", color=COLORS["ink"], linewidth=2.0, zorder=3)
    dgs2 = window["dgs2"].dropna()
    end_y = dgs2.index[-1]
    _endpoint(ax, end_y, float(dgs2.iloc[-1]), COLORS["rust"])
    _endpoint(ax, window.index[-1], float(window["fed_midpoint"].iloc[-1]), COLORS["ink"])
    ax.text(
        end_y,
        float(dgs2.iloc[-1]),
        f"  2-year {stats['dgs2_last']:.2f}%",
        color=COLORS["rust"],
        fontsize=12,
        va="center",
    )
    ax.text(
        window.index[-1],
        float(window["fed_midpoint"].iloc[-1]) - 0.08,
        f"  Midpoint {stats['midpoint']:.3f}%",
        color=COLORS["ink"],
        fontsize=12,
        va="top",
    )
    span = window.index[-1] - window.index[0]
    ax.set_xlim(window.index[0], window.index[-1] + span * 0.28)
    _year_ticks(ax, pd.Timestamp("2026-01-01"), pd.Timestamp("2027-01-01"))
    ax.set_ylabel("Percent")
    fig.tight_layout()
    _save(fig, "two-year.png")


def sep_gap(stats: dict) -> plt.Figure:
    """Current midpoint against the December SEP medians.

    The 2026 median matches the new midpoint after rounding. The 2027
    median sits higher. The longer-run median is each participant's
    estimate of the rate that would hold in the absence of shocks.
    """
    labels = [
        "Current\nmidpoint",
        "SEP median\nend-2026",
        "SEP median\nend-2027",
        "SEP median\nlonger run",
    ]
    values = [
        stats["midpoint"],
        stats["sep_funds_2026"],
        stats["sep_funds_2027"],
        stats["sep_funds_longer"],
    ]
    colors = [COLORS["ink"], COLORS["slate"], COLORS["rust"], COLORS["gold"]]
    fig, ax = plt.subplots(figsize=(8.0, 5.0))
    positions = list(range(len(values)))
    ax.bar(positions, values, color=colors, width=0.62, zorder=3)
    for x, value in zip(positions, values):
        label = f"{value:.3f}%" if value == stats["midpoint"] else f"{value:.1f}%"
        ax.text(x, value + 0.08, label, ha="center", va="bottom", fontsize=12, color=COLORS["text"])
    ax.set_xticks(positions)
    ax.set_xticklabels(labels)
    ax.set_ylim(0, 5.4)
    ax.set_ylabel("Percent")
    fig.tight_layout()
    _save(fig, "sep-gap.png")


def main() -> None:
    import json

    stats_path = POST_DIR / "stats" / "summary_stats.json"
    if not stats_path.is_file():
        raise SystemExit("stats/summary_stats.json is missing. Run scripts/03_compute_stats.py first.")
    configure()
    daily = pd.read_csv(CLEAN_DIR / "rates_daily.csv", index_col="date", parse_dates=True)
    monthly = pd.read_csv(CLEAN_DIR / "pce_monthly.csv", index_col="date", parse_dates=True)
    stats = json.loads(stats_path.read_text(encoding="utf-8"))
    target_path(daily, stats)
    core_pce(monthly, stats)
    two_year(daily, stats)
    sep_gap(stats)
    plt.close("all")
    print("Wrote images")


if __name__ == "__main__":
    main()
