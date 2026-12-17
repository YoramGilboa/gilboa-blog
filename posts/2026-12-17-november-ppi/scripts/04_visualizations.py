"""
04_visualizations.py
====================
STEP 4 of the data pipeline. Run after 03_compute_stats.py.

This file draws every chart. index.qmd calls the same functions, so the
picture in the post and the PNG under images/ are one drawing, not two.
Do not run this step until stats/summary_stats.json exists. The saved
PNGs use that file for endpoint labels.

Quarto captions carry the takeaway sentence. Nothing in the image repeats
that sentence as a title. Endpoint labels use the rounded prints in
summary stats, the same numbers the prose prints.

House style: Calibri (CI aliases it to Carlito), cream background, no top
or right spine, no grid, direct labels instead of a legend.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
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


def rh(value: float, places: str) -> float:
    return float(Decimal(str(value)).quantize(Decimal(places), rounding=ROUND_HALF_UP))


def year_text(year: int) -> str:
    """2026 prints as 26 only when it is attached to a month."""
    return "26" if year == 2026 else str(year)


def configure() -> None:
    plt.rcParams.update(
        {
            "font.family": "Calibri",
            "font.size": 12,
            "axes.labelsize": 12,
            "xtick.labelsize": 11,
            "ytick.labelsize": 11,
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
    """Write the PNG and leave the figure open so Quarto shows it once."""
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(IMG_DIR / name, dpi=150, bbox_inches="tight")


def _month_labels(index: pd.DatetimeIndex) -> list[str]:
    labels = []
    for i, stamp in enumerate(index):
        if i == 0 or stamp.month == 1:
            labels.append(f"{stamp:%b}\n{year_text(stamp.year)}")
        else:
            labels.append(f"{stamp:%b}")
    return labels


def _signed(value: float) -> str:
    return f"{rh(float(value), '0.1'):+.1f}%"


def _endpoint(ax, x, y, color: str) -> None:
    ax.scatter([x], [y], s=40, color=color, zorder=5, edgecolors="white", linewidths=0.8)


def gate_pump_margin(monthly: pd.DataFrame, stats: dict) -> plt.Figure:
    """Refinery gasoline, pump gasoline, and fuel retailer margins.

    All three are seasonally adjusted month changes. The margin line is a
    retailer spread, not a third gasoline price. The lines are drawn from
    the index file. The words at the right use the rounded stats prints.
    """
    window = monthly.loc["2026-01-01":"2026-11-01", ["gasoline_sa_mom", "pump_sa_mom", "margin_sa_mom"]]
    series = [
        ("gasoline_sa_mom", "Refinery gasoline", COLORS["rust"], stats["gasoline_mom"]),
        ("pump_sa_mom", "Pump gasoline", COLORS["gold"], stats["pump_mom"]),
        ("margin_sa_mom", "Fuel margins", COLORS["green"], stats["margin_mom"]),
    ]
    fig, ax = plt.subplots(figsize=(8.0, 5.0))
    for column, _name, color, _printed in series:
        ax.plot(window.index, window[column], color=color, linewidth=2.0, zorder=3)
        _endpoint(ax, window.index[-1], float(window[column].iloc[-1]), color)
    ax.axhline(0, color=COLORS["zero"], linewidth=0.8, zorder=2)
    end = window.index[-1]
    # November leaves the three lines far apart, so each label sits on its
    # own line. The margin label is nudged up so it clears the last point.
    offsets = {"gasoline_sa_mom": 0.0, "pump_sa_mom": 0.0, "margin_sa_mom": 1.4}
    for column, name, color, printed in series:
        ax.text(
            end,
            float(window[column].iloc[-1]) + offsets[column],
            f"  {name} {_signed(printed)}",
            color=color,
            fontsize=11,
            va="center",
        )
    span = end - window.index[0]
    ax.set_xlim(window.index[0], end + span * 0.48)
    low = float(window.min().min())
    high = float(window.max().max())
    pad = (high - low) * 0.08
    ax.set_ylim(low - pad, high + pad)
    ax.set_xticks(window.index)
    ax.set_xticklabels(_month_labels(window.index))
    ax.set_ylabel("Change from the prior month, percent")
    fig.tight_layout()
    _save(fig, "gate-pump-margin.png")


def assemblies(monthly: pd.DataFrame, stats: dict) -> plt.Figure:
    """Unadjusted month changes for assemblies and the parent category.

    Bars are the narrow assemblies index. The line is electronic components
    and accessories, the category that contains them. Both are unadjusted
    so the comparison is the same kind of change. The November bar label
    is the rounded stats print.
    """
    window = monthly.loc["2026-01-01":"2026-11-01", ["assemblies_nsa_mom", "components_nsa_mom"]]
    fig, ax = plt.subplots(figsize=(8.0, 5.0))
    positions = list(range(len(window)))
    values = window["assemblies_nsa_mom"].astype(float).to_numpy()
    ax.bar(positions, values, color=COLORS["rust"], width=0.72, zorder=3)
    ax.plot(
        positions,
        window["components_nsa_mom"].astype(float),
        color=COLORS["ink"],
        linewidth=2.0,
        marker="o",
        markersize=5,
        markerfacecolor=COLORS["ink"],
        markeredgecolor="white",
        markeredgewidth=0.6,
        zorder=4,
    )
    ax.axhline(0, color=COLORS["zero"], linewidth=0.8, zorder=2)
    last = len(window) - 1
    nov = float(values[-1])
    span = float(values.max() - values.min())
    pad = span * 0.015
    ax.text(
        last,
        nov + pad,
        _signed(stats["assemblies_mom"]),
        ha="center",
        va="bottom",
        fontsize=11,
        color=COLORS["rust"],
    )
    parent_last = float(window["components_nsa_mom"].iloc[-1])
    # Start the words to the right of the November bar so they do not
    # cross the rust fill. The bar is 0.72 wide, centered on the tick.
    ax.text(
        last + 0.55,
        parent_last,
        f"Components {_signed(stats['components_nsa_mom'])}",
        color=COLORS["ink"],
        fontsize=11,
        va="center",
        ha="left",
    )
    ax.set_xlim(-0.6, last + 3.4)
    ax.set_ylim(float(values.min()) - span * 0.12, float(values.max()) + span * 0.14)
    ax.set_xticks(positions)
    ax.set_xticklabels(_month_labels(window.index))
    ax.set_ylabel("Change from the prior month, percent")
    fig.tight_layout()
    _save(fig, "assemblies.png")


def headline_and_core(monthly: pd.DataFrame, stats: dict) -> plt.Figure:
    """Seasonally adjusted month changes on top, unadjusted year rates below.

    The rust line is final demand. The navy line drops food, energy, and
    trade. The bottom panel is not the top panel multiplied by twelve.
    Year rates use the unadjusted indexes.
    """
    window = monthly.loc[
        "2026-01-01":"2026-11-01",
        ["headline_sa_mom", "core_sa_mom", "headline_nsa_yoy", "core_nsa_yoy"],
    ]
    fig, axes = plt.subplots(2, 1, figsize=(8.0, 7.2), sharex=True)
    panels = [
        (
            axes[0],
            [("headline_sa_mom", "Final demand", COLORS["rust"], stats["headline_mom"]),
             ("core_sa_mom", "Core", COLORS["ink"], stats["core_mom"])],
            "Change from the prior month, percent",
            True,
        ),
        (
            axes[1],
            [("headline_nsa_yoy", "Final demand", COLORS["rust"], stats["headline_yoy"]),
             ("core_nsa_yoy", "Core", COLORS["ink"], stats["core_yoy"])],
            "Change from a year earlier, percent",
            False,
        ),
    ]
    end = window.index[-1]
    for ax, series, ylabel, zero_line in panels:
        for column, _name, color, _printed in series:
            ax.plot(window.index, window[column], color=color, linewidth=2.0, zorder=3)
            _endpoint(ax, end, float(window[column].iloc[-1]), color)
        if zero_line:
            ax.axhline(0, color=COLORS["zero"], linewidth=0.8, zorder=2)
        # The two November points sit close. Offset the labels so the words
        # do not land on the same line.
        shifts = {series[0][0]: 0.06, series[1][0]: -0.06}
        if not zero_line:
            shifts = {series[0][0]: 0.12, series[1][0]: -0.12}
        for column, name, color, printed in series:
            ax.text(
                end,
                float(window[column].iloc[-1]) + shifts[column],
                f"  {name} {_signed(printed)}",
                color=color,
                fontsize=11,
                va="center",
            )
        ax.set_ylabel(ylabel)
    span = end - window.index[0]
    axes[1].set_xlim(window.index[0], end + span * 0.42)
    axes[1].set_xticks(window.index)
    axes[1].set_xticklabels(_month_labels(window.index))
    fig.tight_layout()
    _save(fig, "headline-core.png")


def pce_sources(stats: dict) -> plt.Figure:
    """November source indexes that can feed services inside core PCE.

    Airline passenger services is drawn twice, adjusted and not. Brokerage
    and portfolio management are not seasonally adjusted. Gasoline is not
    on this chart. Core PCE drops it.
    """
    rows = [
        ("Airline, adjusted", stats["airline_sa_mom"], COLORS["ink"]),
        ("Airline, not adjusted", stats["airline_nsa_mom"], COLORS["slate"]),
        ("Brokerage, not adjusted", stats["broker_mom"], COLORS["green"]),
        ("Portfolio management,\nnot adjusted", stats["portfolio_mom"], COLORS["gold"]),
    ]
    rows = rows[::-1]
    values = [float(value) for _label, value, _color in rows]
    labels = [label for label, _value, _color in rows]
    colors = [color for _label, _value, color in rows]
    fig, ax = plt.subplots(figsize=(8.0, 4.6))
    positions = list(range(len(rows)))
    ax.barh(positions, values, color=colors, height=0.62, zorder=3)
    ax.axvline(0, color=COLORS["zero"], linewidth=0.8, zorder=2)
    ax.set_yticks(positions)
    ax.set_yticklabels(labels)
    low = min(values)
    high = max(values)
    span = high - low
    pad = max(span * 0.35, 1.2)
    ax.set_xlim(low - pad * 0.55, high + pad)
    for y, value in zip(positions, values):
        text = _signed(value)
        if value >= 0:
            ax.text(value + span * 0.03, y, text, va="center", ha="left", fontsize=11, color=COLORS["text"])
        else:
            ax.text(value - span * 0.03, y, text, va="center", ha="right", fontsize=11, color=COLORS["text"])
    ax.set_xlabel("Change from the prior month, percent")
    fig.tight_layout()
    _save(fig, "pce-sources.png")


def main() -> None:
    import json

    stats_path = POST_DIR / "stats" / "summary_stats.json"
    if not stats_path.is_file():
        raise SystemExit("stats/summary_stats.json is missing. Run scripts/03_compute_stats.py first.")
    configure()
    monthly = pd.read_csv(CLEAN_DIR / "monthly.csv", index_col="date", parse_dates=True)
    stats = json.loads(stats_path.read_text(encoding="utf-8"))
    gate_pump_margin(monthly, stats)
    assemblies(monthly, stats)
    headline_and_core(monthly, stats)
    pce_sources(stats)
    plt.close("all")
    print("Wrote images")


if __name__ == "__main__":
    main()
