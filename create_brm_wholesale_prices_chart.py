import os
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")
os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")

import pandas as pd
from matplotlib import dates as mdates
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter

from create_brm_line_chart import (
    BR_BLACK,
    BR_BLUE,
    BR_NAVY,
    BR_WHITE,
    GRID_GREY,
    add_logo,
    brand_font,
    prepare_logo_image,
    register_fonts,
    wrap_text_to_figure_width,
)


SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent

WORKBOOK_PATH = ROOT_DIR / "raw-data" / "wholesale-prices" / "Wholesale Prices.xlsx"
OUTPUT_PNG_PATH = ROOT_DIR / "charts" / "png" / "wholesale-prices" / "brm_wholesale_prices_ben_james_style.png"

WINDOW_START = pd.Timestamp("2026-01-02")
WINDOW_END = pd.Timestamp("2026-04-21")
EVENT_DATE = pd.Timestamp("2026-02-27")

PRICE_SHEET = "Electricity HH"
CFD_SHEET = "CfD Demand"

IMRP_COL = "LCCC IMRP Day-Ahead Price (£/MWh)"
EPEX_COL = "EPEX Intraday Price, via Elexon (£/MWh)"
CFD_COL = "CfD Proportion"

PRICE_LINE = BR_BLUE
PRICE_FILL = "#DCE7FF"
CFD_LINE = BR_NAVY
CFD_FILL = "#EEF1F8"
STRIKE_LINE = "#E8000D"

STRIKE_LEVELS = [
    {"label": "IC", "value": 212, "label_value": 218},
    {"label": "AR1", "value": 173, "label_value": 176},
    {"label": "AR6 / AR7", "value": 100, "label_value": 105},
    {"label": "AR2", "value": 89, "label_value": 84},
    {"label": "AR3", "value": 57, "label_value": 62},
    {"label": "AR4", "value": 51, "label_value": 43},
]


def load_daily_price_series() -> pd.DataFrame:
    prices = pd.read_excel(WORKBOOK_PATH, sheet_name=PRICE_SHEET)
    prices["Date"] = pd.to_datetime(prices["Date"])
    prices[IMRP_COL] = pd.to_numeric(prices[IMRP_COL], errors="coerce")
    prices[EPEX_COL] = pd.to_numeric(prices[EPEX_COL], errors="coerce")

    daily = (
        prices.groupby("Date", as_index=False)[[IMRP_COL, EPEX_COL]]
        .mean(numeric_only=True)
        .sort_values("Date")
    )
    daily["Price"] = daily[IMRP_COL].combine_first(daily[EPEX_COL])
    daily["Source"] = daily[IMRP_COL].notna().map({True: "IMRP", False: "EPEX"})
    return daily[(daily["Date"] >= WINDOW_START) & (daily["Date"] <= WINDOW_END)].copy()


def load_cfd_series() -> pd.DataFrame:
    cfd = pd.read_excel(WORKBOOK_PATH, sheet_name=CFD_SHEET)
    cfd["Date"] = pd.to_datetime(cfd["Date"])
    cfd[CFD_COL] = pd.to_numeric(cfd[CFD_COL], errors="coerce")
    cfd["Pct"] = cfd[CFD_COL] * 100
    cfd = cfd.sort_values("Date")
    return cfd[(cfd["Date"] >= WINDOW_START) & (cfd["Date"] <= WINDOW_END)].copy()


def add_series_label(ax, x, y, text, color, font_size=10.5):
    ax.text(
        x,
        y,
        text,
        ha="left",
        va="center",
        color=color,
        fontproperties=brand_font("bold", font_size),
        bbox={
            "boxstyle": "square,pad=0.18",
            "facecolor": BR_WHITE,
            "edgecolor": BR_WHITE,
        },
        clip_on=False,
        zorder=8,
    )


def price_axis_formatter(value, _pos) -> str:
    return f"£{int(value):,}"


def pct_axis_formatter(value, _pos) -> str:
    return f"{int(value)}%"


def make_chart(price_df: pd.DataFrame, cfd_df: pd.DataFrame) -> None:
    if price_df.empty:
        raise ValueError("No daily price data found for the selected window.")

    register_fonts()
    plt.close("all")

    fig = plt.figure(figsize=(14.4, 10.2), facecolor=BR_WHITE)
    ax_price = fig.add_axes([0.08, 0.39, 0.72, 0.32], facecolor=BR_WHITE)
    ax_cfd = fig.add_axes([0.08, 0.18, 0.72, 0.15], facecolor=BR_WHITE, sharex=ax_price)

    fig.add_artist(
        Line2D(
            [0.045, 0.955],
            [0.94, 0.94],
            transform=fig.transFigure,
            color=BR_NAVY,
            linewidth=1.4,
        )
    )

    latest_date = price_df["Date"].max()
    below_ar6 = int((price_df["Price"] < 100).sum())
    share_below_ar6 = round(below_ar6 / len(price_df) * 100)
    max_cfd_share = cfd_df["Pct"].max() if not cfd_df.empty else float("nan")

    headline = (
        "Wholesale power prices have usually sat below the strike price "
        "for new offshore wind in 2026 so far."
    )
    subhead = (
        f"From {WINDOW_START.strftime('%-d %B')} to {latest_date.strftime('%-d %B %Y')}, "
        f"the daily wholesale price was below the £100/MWh AR6 and AR7 strike price "
        f"on {share_below_ar6}% of days. CfD-backed generators supplied up to "
        f"{max_cfd_share:.0f}% of GB demand."
    )

    headline_font = brand_font("bold", 24)
    subhead_font = brand_font("regular", 18)

    text_x = 0.08
    max_text_width = 0.58

    wrapped_headline = wrap_text_to_figure_width(fig, headline, headline_font, max_text_width)
    headline_text = fig.text(
        text_x,
        0.89,
        wrapped_headline,
        ha="left",
        va="top",
        color=BR_BLACK,
        fontproperties=headline_font,
        linespacing=1.0,
    )

    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    headline_bbox = headline_text.get_window_extent(renderer=renderer).transformed(
        fig.transFigure.inverted()
    )

    wrapped_subhead = wrap_text_to_figure_width(fig, subhead, subhead_font, max_text_width)
    fig.text(
        text_x,
        headline_bbox.y0 - 0.018,
        wrapped_subhead,
        ha="left",
        va="top",
        color=BR_BLACK,
        fontproperties=subhead_font,
        linespacing=1.02,
    )

    logo_img = prepare_logo_image()
    if logo_img is not None:
        add_logo(fig, logo_img)

    price_floor = 0
    price_ceiling = 225

    ax_price.fill_between(
        price_df["Date"],
        price_df["Price"],
        price_floor,
        color=PRICE_FILL,
        alpha=1.0,
        zorder=1,
    )
    ax_price.plot(
        price_df["Date"],
        price_df["Price"],
        color=PRICE_LINE,
        linewidth=2.4,
        solid_capstyle="round",
        zorder=3,
    )

    label_date = WINDOW_END + pd.Timedelta(days=2.2)
    line_end_date = label_date - pd.Timedelta(days=1.1)
    connector_end_date = label_date - pd.Timedelta(days=0.28)
    for strike in STRIKE_LEVELS:
        ax_price.hlines(
            strike["value"],
            WINDOW_START,
            line_end_date,
            color=STRIKE_LINE,
            linewidth=1.5,
            linestyle=(0, (4.2, 3.0)),
            alpha=0.95,
            zorder=2,
        )
        ax_price.plot(
            [line_end_date, connector_end_date],
            [strike["value"], strike["label_value"]],
            color=STRIKE_LINE,
            linewidth=1.4,
            solid_capstyle="round",
            zorder=3,
        )
        add_series_label(
            ax_price,
            label_date,
            strike["label_value"],
            f"{strike['label']}  (£{strike['value']})",
            STRIKE_LINE,
        )

    ax_price.axvline(
        EVENT_DATE,
        color="#B9BDC8",
        linewidth=1.1,
        linestyle=(0, (6, 4)),
        zorder=2,
    )
    ax_price.text(
        EVENT_DATE + pd.Timedelta(days=0.8),
        219,
        "Iran war",
        ha="left",
        va="center",
        color="#555555",
        fontproperties=brand_font("regular", 13),
    )

    if not cfd_df.empty:
        ax_cfd.fill_between(
            cfd_df["Date"],
            cfd_df["Pct"],
            0,
            color=CFD_FILL,
            alpha=1.0,
            zorder=1,
        )
        ax_cfd.plot(
            cfd_df["Date"],
            cfd_df["Pct"],
            color=CFD_LINE,
            linewidth=2.0,
            solid_capstyle="round",
            zorder=2,
        )

    for ax in (ax_price, ax_cfd):
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.grid(axis="y", color=GRID_GREY, linewidth=1.0, alpha=0.95)
        ax.tick_params(axis="both", which="both", length=0, pad=8)

    ax_price.set_xlim(WINDOW_START, WINDOW_END + pd.Timedelta(days=18))
    ax_price.set_ylim(price_floor, price_ceiling)
    ax_price.set_yticks([0, 60, 120, 180, 225])
    ax_price.yaxis.set_major_formatter(FuncFormatter(price_axis_formatter))
    ax_price.set_ylabel(
        "Daily wholesale price (£/MWh)",
        color="#72758A",
        fontproperties=brand_font("regular", 13.5),
        labelpad=12,
    )
    for label in ax_price.get_yticklabels():
        label.set_color(BR_NAVY)
        label.set_fontproperties(brand_font("regular", 12))
    plt.setp(ax_price.get_xticklabels(), visible=False)

    ax_cfd.set_ylim(0, 26)
    ax_cfd.set_yticks([0, 7, 13, 20, 26])
    ax_cfd.yaxis.set_major_formatter(FuncFormatter(pct_axis_formatter))
    ax_cfd.set_ylabel(
        "CfD share of GB demand",
        color="#72758A",
        fontproperties=brand_font("regular", 13.5),
        labelpad=14,
    )
    for label in ax_cfd.get_yticklabels():
        label.set_color(BR_NAVY)
        label.set_fontproperties(brand_font("regular", 12))

    major_dates = [
        pd.Timestamp("2026-01-01"),
        pd.Timestamp("2026-02-01"),
        pd.Timestamp("2026-03-01"),
        pd.Timestamp("2026-04-01"),
        WINDOW_END,
    ]
    ax_cfd.set_xticks(major_dates)
    ax_cfd.xaxis.set_major_formatter(mdates.DateFormatter("%-d %b"))
    ax_cfd.xaxis.set_minor_locator(mdates.WeekdayLocator(interval=1))
    ax_cfd.tick_params(axis="x", which="minor", length=6, width=1.1, color=BR_NAVY)
    ax_cfd.tick_params(axis="x", which="major", length=10, width=1.8, color=BR_NAVY, pad=10)
    for label in ax_cfd.get_xticklabels():
        label.set_color(BR_NAVY)
        label.set_fontproperties(brand_font("bold", 13))

    source_text = "Source: Ben James/ElectricityBills.UK 'Wholesale Monitor'"
    wrapped_source = wrap_text_to_figure_width(
        fig,
        source_text,
        brand_font("regular", 11),
        0.86,
    )
    fig.text(
        0.08,
        0.11,
        wrapped_source,
        ha="left",
        va="top",
        color=BR_NAVY,
        alpha=0.75,
        fontproperties=brand_font("regular", 11),
        linespacing=1.18,
    )
    fig.text(
        0.08,
        0.07,
        "Nominal £/MWh, daily series.",
        ha="left",
        va="top",
        color=BR_NAVY,
        alpha=0.75,
        fontproperties=brand_font("italic", 11),
    )

    OUTPUT_PNG_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT_PNG_PATH, dpi=200, bbox_inches="tight", facecolor=BR_WHITE)
    plt.close(fig)


def main() -> None:
    price_df = load_daily_price_series()
    cfd_df = load_cfd_series()
    make_chart(price_df, cfd_df)
    print(f"Saved {OUTPUT_PNG_PATH}")


if __name__ == "__main__":
    main()
