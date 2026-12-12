"""
03_visualizations.py
====================
STEP 3 of the data pipeline.

This file draws every chart. index.qmd calls the same functions, so the
picture in the post and the PNG under images/ are one drawing, not two.

Commentary lives next to the lines that make each mark. The notes say what
the reader is being shown and why a label, a gap, or a dot is where it is.
Quarto captions carry the takeaway sentence. Nothing in the image repeats
that sentence as a title.

House style: Calibri (CI aliases it to Carlito), cream background, no top
or right spine, no grid, direct labels instead of a legend wherever the
series can be named at the line.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

POST_DIR = Path(__file__).resolve().parents[1]
CLEAN_DIR = POST_DIR / "data" / "clean"
IMG_DIR = POST_DIR / "images"

# One palette for the whole post. Ink is the policy and core series.
# Rust is the gasoline / energy drag. Green is services. Gold is food
# or a second price series that must not be mistaken for core.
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

NOV = pd.Timestamp("2026-11-01")
PARTITION = ["Gasoline", "Other energy", "Core goods", "Food", "Services less energy"]
PARTITION_COLORS = {
    "Gasoline": COLORS["rust"],
    "Other energy": COLORS["slate"],
    "Core goods": COLORS["gold"],
    "Food": COLORS["green"],
    "Services less energy": COLORS["ink"],
}


def rh(value: float, places: str) -> float:
    """Round half away from zero, matching 04_compute_stats.py."""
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
    """Write the PNG and leave the figure open.

    Quarto displays the open figure once. Returning the figure as well
    made the page show a second copy of every chart.
    """
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(IMG_DIR / name, dpi=150, bbox_inches="tight")


def _month_labels(index: pd.DatetimeIndex) -> list[str]:
    """Tick text is Mon, with the year on January and on the first point."""
    labels = []
    for i, stamp in enumerate(index):
        if i == 0 or stamp.month == 1:
            labels.append(f"{stamp:%b}\n{year_text(stamp.year)}")
        else:
            labels.append(f"{stamp:%b}")
    return labels


def november_split(contributions: pd.DataFrame) -> plt.Figure:
    """Horizontal bars: who added to the November CPI month, and who subtracted.

    The five names are a partition of the all-items basket. Gasoline is
    pulled out of energy so the chart can show that the energy drag is the
    gasoline drag. Shelter is not a bar here. Shelter sits inside services
    less energy, and the next chart is where shelter is drawn on its own.
    Other energy has no month change of its own. It is energy's contribution
    minus gasoline's contribution.
    """
    rows = contributions.set_index("component").loc[PARTITION]
    values = rows["contribution_pp"].to_numpy()
    labels = [
        "Gasoline",
        "Other energy",
        "Core goods",
        "Food",
        "Services less energy",
    ]
    # barh draws the first row at the bottom. Reverse so gasoline, the
    # large negative bar, is the first thing a reader sees at the top.
    labels = labels[::-1]
    values = values[::-1]
    colors = [PARTITION_COLORS[name] for name in labels]

    fig, ax = plt.subplots(figsize=(8.0, 4.8))
    positions = list(range(len(labels)))
    ax.barh(positions, values, color=colors, height=0.62, zorder=3)
    ax.axvline(0, color=COLORS["zero"], linewidth=0.8, zorder=2)
    span = max(values) - min(values)
    pad = span * 0.03
    for y, value in zip(positions, values):
        shown = rh(float(value), "0.01")
        # A rounded zero has no direction, so it does not get a plus sign.
        text = "0.00" if abs(shown) < 0.005 else f"{shown:+.2f}"
        # Put the number just outside the bar so it is not sitting on the fill.
        if value >= 0:
            ax.text(value + pad, y, text, va="center", ha="left", fontsize=12, color=COLORS["text"])
        else:
            ax.text(value - pad, y, text, va="center", ha="right", fontsize=12, color=COLORS["text"])
    ax.set_yticks(positions)
    ax.set_yticklabels(labels)
    ax.set_xlabel("Contribution to the November price change, percentage points")
    # Room for the negative gasoline label on the left and the positive labels on the right.
    lo, hi = min(values), max(values)
    ax.set_xlim(lo - span * 0.22, hi + span * 0.22)
    fig.tight_layout()
    _save(fig, "november-split.png")


def shelter_and_goods(cpi: pd.DataFrame) -> plt.Figure:
    """Month changes for shelter, services less energy, and core goods.

    Three lines, one idea: what happened under the headline once energy is
    set aside. Rent and owners' equivalent rent are not lines. They are in
    the prose, because putting five lines on this axis hides the shelter
    tenth. Core CPI is not a line either. Core is goods plus services, so
    drawing it on top of both would double count the picture.
    """
    window = cpi.loc["2026-01-01":"2026-11-01", ["shelter_mom", "services_mom", "core_goods_mom"]]
    series = [
        ("shelter_mom", "Shelter", COLORS["ink"]),
        ("services_mom", "Services less energy", COLORS["green"]),
        ("core_goods_mom", "Core goods", COLORS["gold"]),
    ]
    fig, ax = plt.subplots(figsize=(8.0, 4.8))
    ax.axhline(0, color=COLORS["zero"], linewidth=0.8, zorder=1)
    for column, name, color in series:
        ax.plot(window.index, window[column], color=color, linewidth=2.0, zorder=3)
        last = window[column].iloc[-1]
        # Endpoint dot. The name and the latest tenth sit to the right of November.
        ax.scatter(
            [window.index[-1]],
            [last],
            s=40,
            color=color,
            zorder=5,
            edgecolors="white",
            linewidth=0.8,
        )
    # Stagger the three November labels. Core goods is the low line, so it
    # can sit on its point. The two service lines end near each other.
    end = window.index[-1]
    shelter = float(window["shelter_mom"].iloc[-1])
    services = float(window["services_mom"].iloc[-1])
    goods = float(window["core_goods_mom"].iloc[-1])
    ax.text(end, shelter + 0.035, f"  Shelter {rh(shelter, '0.1'):+.1f}", color=COLORS["ink"], fontsize=11, va="bottom")
    ax.text(end, services - 0.035, f"  Services less energy {rh(services, '0.1'):+.1f}", color=COLORS["green"], fontsize=11, va="top")
    ax.text(end, goods, f"  Core goods {rh(goods, '0.1'):+.1f}", color=COLORS["gold"], fontsize=11, va="center")
    span = end - window.index[0]
    ax.set_xlim(window.index[0], end + span * 0.38)
    ax.set_xticks(window.index)
    ax.set_xticklabels(_month_labels(window.index))
    ax.set_ylabel("Change from the prior month, percent")
    fig.tight_layout()
    _save(fig, "shelter-services.png")


def year_rates(cpi: pd.DataFrame) -> plt.Figure:
    """Year rates for headline, core, shelter, and services less energy.

    A year rate uses the unadjusted index. October 2026 is missing because
    October 2025 was not published. The line breaks there on purpose. Do not
    connect September to November across that hole. Gasoline is not on this
    chart. Its year rate is a different object from the headline year rate,
    and the prose gives the gasoline print on its own.
    """
    columns = ["headline_yoy", "core_yoy", "shelter_yoy", "services_yoy"]
    window = cpi.loc["2026-01-01":"2026-11-01", columns]
    series = [
        ("headline_yoy", "Headline", COLORS["rust"]),
        ("core_yoy", "Core", COLORS["ink"]),
        ("shelter_yoy", "Shelter", COLORS["green"]),
        ("services_yoy", "Services less energy", COLORS["gold"]),
    ]
    fig, ax = plt.subplots(figsize=(8.0, 4.8))
    for column, name, color in series:
        # A missing October 2026 value breaks the line. That is the missing year rate.
        ax.plot(window.index, window[column], color=color, linewidth=2.0, zorder=3)
        if column == "headline_yoy":
            continue
        last = window[column].iloc[-1]
        ax.scatter(
            [window.index[-1]],
            [last],
            s=36,
            color=color,
            zorder=5,
            edgecolors="white",
            linewidth=0.8,
        )
    # Headline and shelter end on nearly the same point. Draw headline as a
    # ring after shelter so the rust edge stays visible around the green dot.
    headline_last = float(window["headline_yoy"].iloc[-1])
    ax.scatter(
        [window.index[-1]],
        [headline_last],
        s=110,
        facecolors="none",
        edgecolors=COLORS["rust"],
        linewidth=1.8,
        zorder=6,
    )
    end = window.index[-1]
    # These four November rates sit in a tight band. Offset the labels from
    # the dots so the words do not land on top of each other.
    offsets = {
        "headline_yoy": (0.22, COLORS["rust"], "Headline"),
        "shelter_yoy": (0.06, COLORS["green"], "Shelter"),
        "services_yoy": (-0.10, COLORS["gold"], "Services less energy"),
        "core_yoy": (-0.28, COLORS["ink"], "Core"),
    }
    for column, (shift, color, name) in offsets.items():
        value = float(window[column].iloc[-1])
        ax.text(
            end,
            value + shift,
            f"  {name} {rh(value, '0.1'):.1f}",
            color=color,
            fontsize=11,
            va="center",
        )
    gap = pd.Timestamp("2026-10-01")
    # The note sits in the October column, above the fall lines and clear of
    # the May peak and the November labels. It explains the break.
    ax.text(
        gap,
        3.95,
        "October 26\nyear rate\nnot published",
        ha="center",
        va="bottom",
        fontsize=9,
        color=COLORS["muted"],
    )
    span = end - window.index[0]
    ax.set_xlim(window.index[0], end + span * 0.42)
    # Leave headroom so the October note sits above the lines and is not clipped.
    ax.set_ylim(2.2, 4.85)
    ax.set_xticks(window.index)
    ax.set_xticklabels(_month_labels(window.index))
    ax.set_ylabel("Change from a year earlier, percent")
    fig.tight_layout()
    _save(fig, "year-rates.png")


def year_rate_window(cpi: pd.DataFrame) -> plt.Figure:
    """Two readings of November, and a blank where the leaving month would be.

    The published headline month is seasonally adjusted. The year rate is
    not. This figure is headline CPI only. Core CPI is missing the same
    October 2025 index, so the same blank applies to core, and the caption
    says so. The bottom line does not print a subtraction, because the
    leaving month's change was never published.
    """
    sa_mom = rh(float(cpi.loc[NOV, "headline_mom"]), "0.1")
    nsa_mom = rh(float(cpi.loc[NOV, "headline_nsa_mom"]), "0.01")
    yoy = rh(float(cpi.loc[NOV, "headline_yoy"]), "0.01")

    fig, ax = plt.subplots(figsize=(8.0, 5.0))
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 6.6)
    ax.axis("off")

    def box(x: float, role: str, month: str, adjusted: str, unadjusted: str, edge: str, width: float = 3.5) -> None:
        ax.add_patch(
            plt.Rectangle((x, 1.7), width, 2.9, facecolor=edge, alpha=0.12, edgecolor=edge, linewidth=1.2)
        )
        mid = x + width / 2
        ax.text(mid, 4.15, role, ha="center", va="center", fontsize=13, color=edge, fontweight="bold")
        ax.text(mid, 3.6, month, ha="center", va="center", fontsize=12, color=COLORS["muted"])
        ax.plot([x + 0.15, x + width - 0.15], [3.15, 3.15], color=edge, linewidth=0.6, alpha=0.7)
        ax.text(x + 0.15, 2.65, "Adjusted month", ha="left", va="center", fontsize=10, color=COLORS["muted"])
        ax.text(x + width - 0.15, 2.65, adjusted, ha="right", va="center", fontsize=10, color=COLORS["muted"])
        ax.text(x + 0.15, 2.05, "Unadjusted month", ha="left", va="center", fontsize=10, color=COLORS["ink"], fontweight="bold")
        ax.text(x + width - 0.15, 2.05, unadjusted, ha="right", va="center", fontsize=10, color=COLORS["ink"], fontweight="bold")

    # Left box: the month that would leave a normal twelve-month window.
    # Both readings are blank because October 2025, the prior month, is missing.
    # These are monthly changes, not the index. November 2025's index was
    # published and is the base of the year rate. Its monthly change was not.
    box(0.15, "Leaves the window", "November 2025", "missing", "missing", COLORS["gold"], width=4.0)
    ax.add_patch(
        plt.Rectangle((4.3, 1.7), 4.05, 2.9, facecolor=COLORS["slate"], alpha=0.08, edgecolor=COLORS["muted"], linewidth=0.7)
    )
    ax.text(
        6.3,
        3.15,
        "October 2025 is missing,\nso this step cannot be subtracted",
        ha="center",
        va="center",
        fontsize=12,
        color=COLORS["muted"],
    )
    box(
        8.5,
        "Enters the window",
        "November 26",
        f"{sa_mom:+.1f}%",
        f"{nsa_mom:+.2f}%",
        COLORS["ink"],
    )
    ax.text(
        6.0,
        5.45,
        f"Headline year rate, unadjusted index: {yoy:.2f}%",
        ha="center",
        va="center",
        fontsize=14,
        color=COLORS["ink"],
    )
    ax.text(
        6.0,
        0.7,
        "The year rate uses the unadjusted index against November 2025. It does not use the adjusted month.",
        ha="center",
        va="center",
        fontsize=11,
        color=COLORS["ink"],
    )
    fig.tight_layout()
    _save(fig, "year-rate-window.png")


def dot_shift(medians: pd.DataFrame, dots: pd.DataFrame) -> plt.Figure:
    """Did the dots move? Top panel is the median path. Bottom panel is 2027.

    The top panel compares the September median with the December median at
    each horizon the SEP prints. The bottom panel counts December participants
    at each 2027 eighth. A horizontal position inside a cluster is not a
    second variable. These are counts, drawn as bars, so nobody has to
    pick overlapping dots apart.

    The new midpoint is 4.125, the center of the 4.00 to 4.25 range set on
    December 9. The September median is the one-decimal print, 4.1, which
    is not itself an eighth.
    """
    horizons = ["2026", "2027", "2028", "2029", "Longer run"]
    dec = medians[(medians["meeting"] == "December") & (medians["variable"] == "funds")].set_index("horizon")
    sep = medians[(medians["meeting"] == "September") & (medians["variable"] == "funds")].set_index("horizon")
    x = list(range(len(horizons)))

    fig, axes = plt.subplots(2, 1, figsize=(8.0, 7.2), gridspec_kw={"height_ratios": [1.15, 1]})
    ax = axes[0]
    dec_y = [float(dec.loc[h, "median"]) for h in horizons]
    sep_y = [float(sep.loc[h, "median"]) for h in horizons]
    ax.plot(x, sep_y, color=COLORS["gold"], linewidth=1.8, zorder=3)
    ax.plot(x, dec_y, color=COLORS["ink"], linewidth=2.2, zorder=3)
    ax.scatter(x, sep_y, s=40, color=COLORS["gold"], zorder=4, edgecolors="white", linewidth=0.8)
    ax.scatter(x, dec_y, s=40, color=COLORS["ink"], zorder=5, edgecolors="white", linewidth=0.8)
    # Name the lines at the right edge, where the longer-run points separate.
    ax.text(4.08, sep_y[-1] - 0.08, "  September median", color=COLORS["gold"], fontsize=11, va="top")
    ax.text(4.08, dec_y[-1] + 0.06, "  December median", color=COLORS["ink"], fontsize=11, va="bottom")
    # 2026 medians are the same number, so the two dots sit on one point.
    # Say so, instead of drawing a line that a reader could take for a third path.
    # September's 2026 median equals December's, so one label names both dots.
    ax.text(-0.08, dec_y[0], f"{dec_y[0]:.1f}  ", color=COLORS["ink"], fontsize=11, ha="right", va="center")
    ax.text(1.0, dec_y[1] + 0.18, f"{sep_y[1]:.1f} to {dec_y[1]:.1f}", color=COLORS["ink"], fontsize=11, ha="center", va="bottom")
    ax.set_xticks(x)
    ax.set_xticklabels(["2026", "2027", "2028", "2029", "Longer run"])
    ax.set_ylabel("Median funds rate, percent")
    ax.set_xlim(-0.25, 5.15)
    ax.set_ylim(2.9, 5.15)

    panel = axes[1]
    year = dots[dots["horizon"] == "2027"].sort_values("rate")
    panel.bar(
        year["rate"],
        year["participants"],
        width=0.08,
        color=COLORS["ink"],
        zorder=3,
    )
    for rate, count in zip(year["rate"], year["participants"]):
        # The count sits on the bar. The rate sits under the axis, so the
        # number on the bar cannot be read as the funds rate.
        panel.text(rate, count + 0.25, str(int(count)), ha="center", va="bottom", fontsize=12, color=COLORS["text"])
    # One reference line: the midpoint of the range set on December 9.
    # The September median is the gold line in the panel above, not a second
    # line here. The two rates are 0.025 apart and their labels collided.
    panel.axvline(4.125, color=COLORS["rust"], linewidth=1.1, linestyle="--", zorder=2)
    panel.text(4.20, 10.4, "New midpoint 4.125", color=COLORS["rust"], fontsize=10, ha="left", va="bottom")
    # Faint ticks at the empty eighths, so a gap reads as zero participants.
    panel.set_xticks([3.875, 4.125, 4.375], minor=True)
    panel.tick_params(axis="x", which="minor", length=5, color=COLORS["muted"])
    panel.set_xticks([3.625, 4.625, 4.875])
    panel.set_xticklabels(["3.625", "4.625", "4.875"])
    panel.set_xlabel("End-2027 funds rate, percent")
    panel.set_ylabel("Participants")
    panel.set_ylim(0, 12.2)
    panel.set_xlim(3.35, 5.15)
    fig.tight_layout()
    _save(fig, "dot-shift.png")


def main() -> None:
    configure()
    cpi = pd.read_csv(CLEAN_DIR / "cpi_monthly.csv", index_col="date", parse_dates=True)
    contributions = pd.read_csv(CLEAN_DIR / "contributions.csv")
    medians = pd.read_csv(CLEAN_DIR / "sep_medians.csv")
    dots = pd.read_csv(CLEAN_DIR / "sep_dots.csv")
    november_split(contributions)
    shelter_and_goods(cpi)
    year_rates(cpi)
    year_rate_window(cpi)
    dot_shift(medians, dots)
    print("Wrote charts to", IMG_DIR)


if __name__ == "__main__":
    main()
