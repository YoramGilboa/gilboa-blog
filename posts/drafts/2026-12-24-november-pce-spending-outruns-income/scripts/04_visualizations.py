"""
04_visualizations.py
====================
STEP 4 of the data pipeline. Run after 03_compute_stats.py.

This file draws every chart. index.qmd calls the same functions, so the
picture in the post and the PNG under images/ are one drawing, not two.
Do not run this step until stats/summary_stats.json exists. The saved
PNGs use that file for endpoint labels.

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


def _signed_pct(value: float) -> str:
    return f"{rh(float(value), '0.1'):+.1f}%"


def _endpoint(ax, x, y, color: str) -> None:
    ax.scatter([x], [y], s=40, color=color, zorder=5, edgecolors="white", linewidths=0.8)


def real_gap(monthly: pd.DataFrame, stats: dict) -> plt.Figure:
    """Twelve-month rates for real PCE, real DPI, and real income excluding transfers.

    The rust line is real consumer spending. The navy line is real disposable
    income. The gold line is real personal income excluding current transfer
    receipts. All three are percent changes from the same month a year earlier.
    """
    window = monthly.loc[
        "2024-01-01":"2026-11-01",
        ["pce_real_yoy", "dpi_real_yoy", "pi_real_ex_transfers_yoy"],
    ]
    series = [
        ("pce_real_yoy", "Real PCE", COLORS["rust"], stats["real_pce_yoy"]),
        ("dpi_real_yoy", "Real DPI", COLORS["ink"], stats["real_dpi_yoy"]),
        ("pi_real_ex_transfers_yoy", "Real income ex transfers", COLORS["gold"], stats["real_ex_transfer_yoy"]),
    ]
    fig, ax = plt.subplots(figsize=(8.0, 5.2))
    for column, _name, color, _printed in series:
        ax.plot(window.index, window[column], color=color, linewidth=2.0, zorder=3)
        _endpoint(ax, window.index[-1], float(window[column].iloc[-1]), color)
    ax.axhline(0, color=COLORS["zero"], linewidth=0.8, zorder=2)
    end = window.index[-1]
    offsets = {
        "pce_real_yoy": 0.18,
        "dpi_real_yoy": 0.0,
        "pi_real_ex_transfers_yoy": -0.18,
    }
    for column, name, color, printed in series:
        ax.text(
            end,
            float(window[column].iloc[-1]) + offsets[column],
            f"  {name} {_signed_pct(printed)}",
            color=color,
            fontsize=12,
            va="center",
        )
    span = end - window.index[0]
    ax.set_xlim(window.index[0], end + span * 0.46)
    ticks = list(window.index[::3])
    if ticks[-1] != end:
        ticks[-1] = end
    ax.set_xticks(ticks)
    ax.set_xticklabels(_month_labels(pd.DatetimeIndex(ticks)))
    ax.set_ylabel("Change from a year earlier, percent")
    fig.tight_layout()
    _save(fig, "real-gap.png")


def funding_bars(stats: dict) -> plt.Figure:
    """Twelve-month contributions to the rise in current-dollar PCE.

    Bars are billions of dollars at a seasonally adjusted annual rate.
    Lower saving is the decline in personal saving, which funds spending.
    The payments bar is the rise in personal interest payments and personal
    current transfer payments, which sits between disposable income and PCE.
    """
    rows = [
        ("Wages and salaries", stats["wages_12m_dol"], COLORS["ink"]),
        ("Other market income, net", stats["other_market_12m_dol"], COLORS["slate"]),
        ("Government social benefits", stats["gov_benefits_12m_dol"], COLORS["green"]),
        ("Personal interest income", stats["interest_12m_dol"], COLORS["gold"]),
        ("Lower personal saving", stats["saving_support_12m_dol"], COLORS["rust"]),
        ("Interest and transfer\npayments", stats["payments_drag_12m_dol"], COLORS["muted"]),
    ]
    rows = rows[::-1]
    values = [float(value) for _label, value, _color in rows]
    labels = [label for label, _value, _color in rows]
    colors = [color for _label, _value, color in rows]
    fig, ax = plt.subplots(figsize=(8.0, 5.0))
    positions = list(range(len(rows)))
    ax.barh(positions, values, color=colors, height=0.62, zorder=3)
    ax.axvline(0, color=COLORS["zero"], linewidth=0.8, zorder=2)
    ax.set_yticks(positions)
    ax.set_yticklabels(labels)
    low = min(0.0, min(values))
    high = max(values)
    span = high - low
    pad = max(span * 0.22, 40.0)
    ax.set_xlim(low - pad * 0.70, high + pad)
    for y, value in zip(positions, values):
        text = f"{value:+.1f}"
        if value >= 0:
            ax.text(value + span * 0.015, y, text, va="center", ha="left", fontsize=12, color=COLORS["text"])
        else:
            ax.text(value - span * 0.02, y, text, va="center", ha="right", fontsize=12, color=COLORS["text"])
    ax.set_xlabel("Change from November 2025, billions of dollars, annual rate")
    fig.tight_layout()
    _save(fig, "funding-bars.png")


def saving_rate(monthly: pd.DataFrame, stats: dict) -> plt.Figure:
    """Personal saving as a percent of disposable personal income.

    The November 2025 and November 2026 endpoints are labeled with the
    rounded prints. October 2026 is marked because that month's first
    published rate was later revised.
    """
    window = monthly.loc["2024-01-01":"2026-11-01", "saving_rate"]
    fig, ax = plt.subplots(figsize=(8.0, 5.0))
    ax.plot(window.index, window, color=COLORS["ink"], linewidth=2.0, zorder=3)
    end = window.index[-1]
    start_mark = pd.Timestamp("2025-11-01")
    _endpoint(ax, start_mark, float(window.loc[start_mark]), COLORS["ink"])
    _endpoint(ax, end, float(window.iloc[-1]), COLORS["ink"])
    oct_stamp = pd.Timestamp("2026-10-01")
    ax.scatter(
        [oct_stamp],
        [float(window.loc[oct_stamp])],
        s=36,
        facecolors="none",
        edgecolors=COLORS["rust"],
        linewidths=1.4,
        zorder=5,
    )
    ax.text(
        start_mark,
        float(window.loc[start_mark]) + 0.18,
        f"{stats['saving_rate_year_ago']:.1f}%",
        color=COLORS["ink"],
        fontsize=12,
        ha="center",
        va="bottom",
    )
    ax.text(
        end,
        float(window.iloc[-1]) - 0.18,
        f"  {stats['saving_rate']:.1f}%",
        color=COLORS["ink"],
        fontsize=12,
        va="center",
    )
    ax.annotate(
        "October 26, revised",
        xy=(oct_stamp, float(window.loc[oct_stamp])),
        xytext=(-78, 18),
        textcoords="offset points",
        fontsize=11,
        color=COLORS["rust"],
        arrowprops={"arrowstyle": "-", "color": COLORS["rust"], "lw": 0.8},
        zorder=6,
    )
    span = end - window.index[0]
    ax.set_xlim(window.index[0], end + span * 0.18)
    ticks = list(window.index[::3])
    if ticks[-1] != end:
        ticks[-1] = end
    ax.set_xticks(ticks)
    ax.set_xticklabels(_month_labels(pd.DatetimeIndex(ticks)))
    ax.set_ylabel("Percent of disposable personal income")
    low = float(window.min())
    high = float(window.max())
    ax.set_ylim(low - 0.35, high + 0.45)
    fig.tight_layout()
    _save(fig, "saving-rate.png")


def rebate_path(monthly: pd.DataFrame, stats: dict) -> plt.Figure:
    """Month changes in other social benefits and in Medicare benefits.

    BEA said the October increase and the November decrease in government
    social benefits were led by other social benefits, and that October
    included one-time Medicare Improvement Fund premium rebate payments.
    Medicare benefits themselves rose by similar amounts in both months.
    """
    window = monthly.loc["2026-01-01":"2026-11-01", ["other_benefits_mom_dol", "medicare_mom_dol"]]
    fig, ax = plt.subplots(figsize=(8.0, 5.0))
    positions = list(range(len(window)))
    other = window["other_benefits_mom_dol"].astype(float).to_numpy()
    medicare = window["medicare_mom_dol"].astype(float).to_numpy()
    width = 0.38
    ax.bar(
        [p - width / 2 for p in positions],
        other,
        width=width,
        color=COLORS["rust"],
        zorder=3,
        label="Other social benefits",
    )
    ax.bar(
        [p + width / 2 for p in positions],
        medicare,
        width=width,
        color=COLORS["ink"],
        zorder=3,
        label="Medicare benefits",
    )
    ax.axhline(0, color=COLORS["zero"], linewidth=0.8, zorder=2)
    last = len(window) - 1
    oct_i = last - 1
    ax.text(
        oct_i - width / 2,
        float(other[oct_i]) + 1.1,
        f"{stats['other_benefits_oct_dol']:+.1f}",
        ha="center",
        va="bottom",
        fontsize=11,
        color=COLORS["rust"],
    )
    ax.text(
        last - width / 2,
        float(other[last]) - 1.1,
        f"{stats['other_benefits_nov_dol']:+.1f}",
        ha="center",
        va="top",
        fontsize=11,
        color=COLORS["rust"],
    )
    ax.text(
        last + width / 2,
        float(medicare[last]) + 1.1,
        f"{stats['medicare_nov_dol']:+.1f}",
        ha="center",
        va="bottom",
        fontsize=11,
        color=COLORS["ink"],
    )
    ax.set_xlim(-0.6, last + 0.7)
    low = min(float(other.min()), float(medicare.min()), 0.0)
    high = max(float(other.max()), float(medicare.max()), 0.0)
    span = high - low
    ax.set_ylim(low - span * 0.18, high + span * 0.22)
    ax.set_xticks(positions)
    ax.set_xticklabels(_month_labels(window.index))
    ax.set_ylabel("Change from the prior month, billions of dollars")
    ax.legend(frameon=False, loc="upper left")
    fig.tight_layout()
    _save(fig, "rebate-path.png")


def main() -> None:
    import json

    stats_path = POST_DIR / "stats" / "summary_stats.json"
    if not stats_path.is_file():
        raise SystemExit("stats/summary_stats.json is missing. Run scripts/03_compute_stats.py first.")
    configure()
    monthly = pd.read_csv(CLEAN_DIR / "monthly.csv", index_col="date", parse_dates=True)
    stats = json.loads(stats_path.read_text(encoding="utf-8"))
    real_gap(monthly, stats)
    funding_bars(stats)
    saving_rate(monthly, stats)
    rebate_path(monthly, stats)
    plt.close("all")
    print("Wrote images")


if __name__ == "__main__":
    main()
