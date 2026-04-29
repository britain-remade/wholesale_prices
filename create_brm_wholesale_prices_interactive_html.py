import base64
import json
from pathlib import Path

import pandas as pd


SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent

WORKBOOK_PATH = ROOT_DIR / "raw-data" / "wholesale-prices" / "Wholesale Prices.xlsx"
LOGO_PATH = ROOT_DIR / "brand-assets" / "logos" / "BRM-Logo-Colour@2x.png"
OUTPUT_HTML_PATH = ROOT_DIR / "interactive-charts" / "wholesale-prices" / "preview" / "brm_wholesale_prices_interactive.html"

WINDOW_START = pd.Timestamp("2026-01-02")
WINDOW_END = pd.Timestamp("2026-04-21")
EVENT_DATE = pd.Timestamp("2026-02-27")

PRICE_SHEET = "Electricity HH"
CFD_SHEET = "CfD Demand"

IMRP_COL = "LCCC IMRP Day-Ahead Price (£/MWh)"
EPEX_COL = "EPEX Intraday Price, via Elexon (£/MWh)"
CFD_COL = "CfD Proportion"

BR_RED = "#E8000D"
BR_BLUE = "#2161FF"
BR_NAVY = "#000032"
BR_BLACK = "#000000"
BR_GREY = "#F2F2F2"
GRID_GREY = "#D9DDE6"

STRIKE_LEVELS = [
    {"label": "IC", "value": 212, "labelValue": 218},
    {"label": "AR1", "value": 173, "labelValue": 176},
    {"label": "AR6 / AR7", "value": 100, "labelValue": 105},
    {"label": "AR2", "value": 89, "labelValue": 84},
    {"label": "AR3", "value": 57, "labelValue": 62},
    {"label": "AR4", "value": 51, "labelValue": 43},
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
    daily["Source"] = daily[IMRP_COL].notna().map({True: "LCCC IMRP day-ahead", False: "EPEX intraday"})
    return daily[(daily["Date"] >= WINDOW_START) & (daily["Date"] <= WINDOW_END)].copy()


def load_cfd_series() -> pd.DataFrame:
    cfd = pd.read_excel(WORKBOOK_PATH, sheet_name=CFD_SHEET)
    cfd["Date"] = pd.to_datetime(cfd["Date"])
    cfd[CFD_COL] = pd.to_numeric(cfd[CFD_COL], errors="coerce")
    cfd["Pct"] = cfd[CFD_COL] * 100
    cfd = cfd.sort_values("Date")
    return cfd[(cfd["Date"] >= WINDOW_START) & (cfd["Date"] <= WINDOW_END)].copy()


def build_payload() -> dict:
    price_df = load_daily_price_series()
    cfd_df = load_cfd_series()[["Date", "Pct"]].copy()
    merged = price_df[["Date", "Price", "Source"]].merge(cfd_df, on="Date", how="left")
    merged["Date"] = pd.to_datetime(merged["Date"])

    latest_date = merged["Date"].max()
    below_ar6 = int((merged["Price"] < 100).sum())
    share_below_ar6 = round(below_ar6 / len(merged) * 100)
    max_cfd_share = merged["Pct"].max()

    logo_data_uri = ""
    if LOGO_PATH.exists():
        encoded = base64.b64encode(LOGO_PATH.read_bytes()).decode("ascii")
        logo_data_uri = f"data:image/png;base64,{encoded}"

    points = []
    for row in merged.itertuples(index=False):
        points.append(
            {
                "date": row.Date.strftime("%Y-%m-%d"),
                "price": None if pd.isna(row.Price) else round(float(row.Price), 4),
                "source": row.Source,
                "cfdPct": None if pd.isna(row.Pct) else round(float(row.Pct), 4),
            }
        )

    return {
        "headline": "Wholesale power prices have usually sat below the strike price for new offshore wind in 2026 so far.",
        "subhead": (
            f"From {WINDOW_START.strftime('%-d %B')} to {latest_date.strftime('%-d %B %Y')}, "
            f"the daily wholesale price was below the £100/MWh AR6 and AR7 strike price on {share_below_ar6}% of days. "
            f"CfD-backed generators supplied up to {max_cfd_share:.0f}% of GB demand."
        ),
        "sourceText": "Source: Ben James/ElectricityBills.UK 'Wholesale Monitor'",
        "noteText": "Nominal £/MWh, daily series.",
        "logoDataUri": logo_data_uri,
        "eventDate": EVENT_DATE.strftime("%Y-%m-%d"),
        "eventLabel": "Iran war",
        "strikeLevels": STRIKE_LEVELS,
        "points": points,
        "colors": {
            "red": BR_RED,
            "blue": BR_BLUE,
            "navy": BR_NAVY,
            "black": BR_BLACK,
            "grey": BR_GREY,
            "grid": GRID_GREY,
            "priceFill": "#DCE7FF",
            "cfdFill": "#EEF1F8",
        },
    }


HTML_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Britain Remade Interactive Wholesale Prices Chart</title>
  <style>
    :root {
      --br-red: __BR_RED__;
      --br-blue: __BR_BLUE__;
      --br-navy: __BR_NAVY__;
      --br-black: __BR_BLACK__;
      --br-grey: __BR_GREY__;
      --grid-grey: __GRID_GREY__;
      --paper: #ffffff;
      --price-fill: __PRICE_FILL__;
      --cfd-fill: __CFD_FILL__;
    }
    * {
      box-sizing: border-box;
    }
    body {
      margin: 0;
      background: var(--paper);
      color: var(--br-black);
      font-family: "FS Elliot", "Helvetica Neue", Arial, sans-serif;
    }
    .page {
      max-width: 1440px;
      margin: 0 auto;
      padding: 16px 18px 24px;
    }
    .top-rule {
      height: 2px;
      width: 100%;
      background: var(--br-navy);
      margin-bottom: 18px;
    }
    .header {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 28px;
      margin-bottom: 10px;
    }
    .headline-block {
      flex: 1 1 auto;
      min-width: 0;
      max-width: 980px;
    }
    .headline {
      margin: 0;
      font-size: clamp(22px, 4vw, 68px);
      line-height: 0.98;
      font-weight: 700;
      letter-spacing: -0.035em;
    }
    .subhead {
      margin: 18px 0 0;
      font-size: clamp(16px, 2.15vw, 34px);
      line-height: 1.02;
      letter-spacing: -0.025em;
      max-width: 980px;
    }
    .header-side {
      width: min(320px, 28vw);
      min-width: 200px;
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      gap: 10px;
    }
    .logo {
      width: min(340px, 100%);
      height: auto;
      display: block;
    }
    .footer-brand {
      display: flex;
      justify-content: flex-end;
      margin-top: 10px;
    }
    .footer-brand img {
      display: block;
      width: min(132px, 34vw);
      min-width: 84px;
      height: auto;
    }
    .controls {
      margin: 12px 0 8px;
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 12px 18px;
      align-items: center;
    }
    .control-group {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
    }
    .control-label {
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.12em;
      color: rgba(0, 0, 50, 0.56);
      margin-right: 2px;
    }
    .pill {
      appearance: none;
      border: 1px solid rgba(0, 0, 50, 0.15);
      background: #fff;
      color: var(--br-navy);
      border-radius: 999px;
      padding: 9px 14px;
      font: inherit;
      font-size: 14px;
      line-height: 1;
      cursor: pointer;
      transition: background-color 120ms ease, color 120ms ease, border-color 120ms ease, transform 120ms ease;
    }
    .pill:hover {
      transform: translateY(-1px);
      border-color: rgba(0, 0, 50, 0.3);
    }
    .pill.active {
      background: var(--br-navy);
      border-color: var(--br-navy);
      color: #fff;
    }
    .pill.toggle-active[data-toggle="strikes"] {
      background: var(--br-red);
      border-color: var(--br-red);
      color: #fff;
    }
    .pill.toggle-active[data-toggle="cfd"] {
      background: var(--br-blue);
      border-color: var(--br-blue);
      color: #fff;
    }
    .chart-wrap {
      position: relative;
      margin-top: 8px;
    }
    #chart {
      width: 100%;
      height: auto;
      display: block;
      overflow: visible;
    }
    .tooltip {
      position: absolute;
      display: none;
      min-width: 220px;
      max-width: 280px;
      pointer-events: none;
      z-index: 20;
      background: rgba(255, 255, 255, 0.98);
      border: 1px solid rgba(0, 0, 50, 0.12);
      box-shadow: 0 10px 24px rgba(0, 0, 50, 0.12);
      padding: 10px 12px;
      font-size: 14px;
      line-height: 1.28;
      color: var(--br-navy);
    }
    .tooltip-title {
      font-weight: 700;
      color: var(--br-black);
      margin-bottom: 4px;
    }
    .tooltip-row {
      display: flex;
      justify-content: space-between;
      gap: 10px;
      margin-top: 2px;
    }
    .tooltip-key {
      color: rgba(0, 0, 50, 0.72);
    }
    .tooltip-value {
      text-align: right;
      font-weight: 700;
      color: var(--br-black);
    }
    .footer {
      margin-top: 14px;
      color: rgba(0, 0, 50, 0.72);
      font-size: 12px;
      line-height: 1.28;
      max-width: 1100px;
    }
    .footer-note {
      margin-top: 8px;
      font-style: italic;
    }
    @media (max-width: 1050px) {
      .header {
        gap: 18px;
      }
      .header-side {
        width: min(220px, 24vw);
        min-width: 128px;
      }
    }
    @media (max-width: 720px) {
      .page {
        padding: 12px 12px 18px;
      }
      .top-rule {
        margin-bottom: 14px;
      }
      .header {
        gap: 12px;
        margin-bottom: 4px;
      }
      .subhead {
        margin-top: 10px;
      }
      .controls {
        margin-top: 10px;
        gap: 10px;
      }
      .control-group {
        gap: 6px;
      }
      .pill {
        padding: 8px 12px;
        font-size: 13px;
      }
      .tooltip {
        min-width: 190px;
        max-width: 240px;
        font-size: 13px;
      }
      .footer {
        font-size: 11px;
      }
    }
    @media (orientation: portrait) and (max-width: 1050px) {
      .page {
        padding-bottom: 16px;
      }
      .header {
        display: block;
        margin-bottom: 6px;
      }
      .header-side {
        display: none;
      }
    }
  </style>
</head>
<body>
  <div class="page">
    <div class="top-rule"></div>
    <div class="header">
      <div class="headline-block">
        <h1 class="headline" id="headline"></h1>
        <p class="subhead" id="subhead"></p>
      </div>
    </div>

    <div class="controls">
      <div class="control-group">
        <span class="control-label">Range</span>
        <button class="pill range-pill active" data-range="1m" type="button">1M</button>
        <button class="pill range-pill" data-range="3m" type="button">3M</button>
        <button class="pill range-pill" data-range="all" type="button">All</button>
      </div>
      <div class="control-group">
        <span class="control-label">Layers</span>
        <button class="pill toggle-pill toggle-active" data-toggle="strikes" type="button">Strike prices</button>
        <button class="pill toggle-pill toggle-active" data-toggle="cfd" type="button">CfD share</button>
      </div>
    </div>

    <div class="chart-wrap" id="chart-wrap">
      <svg id="chart" preserveAspectRatio="xMidYMid meet" aria-label="Interactive chart of wholesale electricity prices and CfD demand share"></svg>
      <div class="tooltip" id="tooltip"></div>
    </div>

    <div class="footer">
      <div id="source-text"></div>
      <div class="footer-note" id="note-text"></div>
    </div>
    <div class="footer-brand" aria-hidden="true">
      <img id="footer-logo" alt="Britain Remade">
    </div>
  </div>

  <script>
    const payload = __PAYLOAD_JSON__;

    const DAY_MS = 24 * 60 * 60 * 1000;
    const PRICE_TICKS = [0, 60, 120, 180, 225];
    const CFD_TICKS = [0, 7, 13, 20, 26];

    const svg = document.getElementById("chart");
    const chartWrap = document.getElementById("chart-wrap");
    const tooltip = document.getElementById("tooltip");
    const headlineEl = document.getElementById("headline");
    const subheadEl = document.getElementById("subhead");
    const footerLogoEl = document.getElementById("footer-logo");
    const sourceEl = document.getElementById("source-text");
    const noteEl = document.getElementById("note-text");
    const rangeButtons = Array.from(document.querySelectorAll(".range-pill"));
    const toggleButtons = Array.from(document.querySelectorAll(".toggle-pill"));

    headlineEl.textContent = payload.headline;
    subheadEl.textContent = payload.subhead;
    sourceEl.textContent = payload.sourceText;
    noteEl.textContent = payload.noteText;
    footerLogoEl.src = payload.logoDataUri;

    const points = payload.points.map((point) => ({
      ...point,
      time: Date.parse(`${point.date}T00:00:00Z`),
    }));
    const eventTime = Date.parse(`${payload.eventDate}T00:00:00Z`);
    const lastTime = points[points.length - 1].time;

    const state = {
      range: "1m",
      showStrikes: true,
      showCfd: true,
      hoveredPoint: null,
    };

    let layout = null;
    let renderFrame = null;

    function svgEl(tag, attrs = {}, parent = null) {
      const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
      Object.entries(attrs).forEach(([key, value]) => el.setAttribute(key, value));
      if (parent) parent.appendChild(el);
      return el;
    }

    function clearSvg() {
      while (svg.firstChild) svg.removeChild(svg.firstChild);
    }

    function getRangeStart() {
      if (state.range === "1m") return lastTime - 29 * DAY_MS;
      if (state.range === "3m") return lastTime - 89 * DAY_MS;
      return points[0].time;
    }

    function getFilteredPoints() {
      const start = getRangeStart();
      const filtered = points.filter((point) => point.time >= start);
      return filtered.length ? filtered : points.slice();
    }

    function getLayout() {
      const containerWidth = Math.max(chartWrap.clientWidth || window.innerWidth || 320, 320);
      if (containerWidth <= 640) {
        const cfdHeight = state.showCfd ? 150 : 0;
        return {
          width: 860,
          height: 410 + cfdHeight,
          margin: { top: 18, right: 112, bottom: 54, left: 62 },
          priceHeight: state.showCfd ? 250 : 360,
          cfdHeight,
          cfdGap: state.showCfd ? 42 : 0,
          axisFont: 11,
          labelFont: 9.5,
          guideLabelGap: 12,
          yTitleSize: 11,
          crosshairDash: "5 5",
        };
      }
      if (containerWidth <= 980) {
        const cfdHeight = state.showCfd ? 165 : 0;
        return {
          width: 1180,
          height: 500 + cfdHeight,
          margin: { top: 20, right: 152, bottom: 58, left: 76 },
          priceHeight: state.showCfd ? 300 : 410,
          cfdHeight,
          cfdGap: state.showCfd ? 48 : 0,
          axisFont: 12,
          labelFont: 10.5,
          guideLabelGap: 14,
          yTitleSize: 12,
          crosshairDash: "6 5",
        };
      }
      const cfdHeight = state.showCfd ? 176 : 0;
      return {
        width: 1400,
        height: 540 + cfdHeight,
        margin: { top: 24, right: 184, bottom: 62, left: 84 },
        priceHeight: state.showCfd ? 320 : 430,
        cfdHeight,
        cfdGap: state.showCfd ? 52 : 0,
        axisFont: 12.5,
        labelFont: 11.5,
        guideLabelGap: 16,
        yTitleSize: 13,
        crosshairDash: "6 5",
      };
    }

    function buildScales(filteredPoints) {
      const xMin = filteredPoints[0].time;
      const xMax = filteredPoints[filteredPoints.length - 1].time;
      const plotWidth = layout.width - layout.margin.left - layout.margin.right;
      const priceTop = layout.margin.top;
      const priceBottom = priceTop + layout.priceHeight;
      const cfdTop = priceBottom + layout.cfdGap;
      const cfdBottom = cfdTop + layout.cfdHeight;

      const xScale = (time) => {
        if (xMax === xMin) return layout.margin.left;
        return layout.margin.left + ((time - xMin) / (xMax - xMin)) * plotWidth;
      };
      const priceScale = (value) => {
        const yMin = 0;
        const yMax = 225;
        return priceTop + (1 - (value - yMin) / (yMax - yMin)) * layout.priceHeight;
      };
      const cfdScale = (value) => {
        const yMin = 0;
        const yMax = 26;
        return cfdTop + (1 - (value - yMin) / (yMax - yMin)) * layout.cfdHeight;
      };

      return {
        xMin,
        xMax,
        plotWidth,
        priceTop,
        priceBottom,
        cfdTop,
        cfdBottom,
        xScale,
        priceScale,
        cfdScale,
      };
    }

    function linePath(data, xAccessor, yAccessor) {
      let d = "";
      let drawing = false;
      data.forEach((point) => {
        const value = yAccessor(point);
        if (value === null || Number.isNaN(value)) {
          drawing = false;
          return;
        }
        const x = xAccessor(point).toFixed(2);
        const y = value.toFixed(2);
        d += drawing ? ` L ${x} ${y}` : `M ${x} ${y}`;
        drawing = true;
      });
      return d;
    }

    function areaPath(data, xAccessor, yAccessor, baseline) {
      const defined = data.filter((point) => {
        const value = yAccessor(point);
        return value !== null && !Number.isNaN(value);
      });
      if (!defined.length) return "";

      let d = `M ${xAccessor(defined[0]).toFixed(2)} ${baseline.toFixed(2)}`;
      defined.forEach((point) => {
        d += ` L ${xAccessor(point).toFixed(2)} ${yAccessor(point).toFixed(2)}`;
      });
      d += ` L ${xAccessor(defined[defined.length - 1]).toFixed(2)} ${baseline.toFixed(2)} Z`;
      return d;
    }

    function formatCurrency(value) {
      return `£${Math.round(value).toLocaleString("en-GB")}`;
    }

    function formatPrice(value) {
      return `£${value.toFixed(2)}/MWh`;
    }

    function formatPct(value) {
      return `${value.toFixed(1)}%`;
    }

    function formatDateLabel(time, shortMonth = true) {
      return new Intl.DateTimeFormat("en-GB", {
        day: "numeric",
        month: shortMonth ? "short" : "long",
        year: shortMonth ? undefined : "numeric",
        timeZone: "UTC",
      }).format(new Date(time));
    }

    function tickTimes(filteredPoints) {
      const start = filteredPoints[0].time;
      const end = filteredPoints[filteredPoints.length - 1].time;
      const spanDays = Math.round((end - start) / DAY_MS);
      const ticks = [];

      if (spanDays <= 38) {
        for (let time = start; time <= end; time += 7 * DAY_MS) {
          ticks.push(time);
        }
      } else {
        ticks.push(start);
        const cursor = new Date(start);
        cursor.setUTCDate(1);
        if (cursor.getTime() <= start) {
          cursor.setUTCMonth(cursor.getUTCMonth() + 1);
        }
        while (cursor.getTime() < end) {
          ticks.push(cursor.getTime());
          cursor.setUTCMonth(cursor.getUTCMonth() + 1);
        }
        if (!ticks.includes(end)) ticks.push(end);
      }
      return ticks;
    }

    function findClosestPoint(filteredPoints, hoverTime) {
      let low = 0;
      let high = filteredPoints.length - 1;
      while (low < high) {
        const mid = Math.floor((low + high) / 2);
        if (filteredPoints[mid].time < hoverTime) {
          low = mid + 1;
        } else {
          high = mid;
        }
      }
      const right = filteredPoints[low];
      const left = filteredPoints[Math.max(0, low - 1)];
      if (!right) return left || null;
      if (!left) return right;
      return Math.abs(right.time - hoverTime) < Math.abs(hoverTime - left.time) ? right : left;
    }

    function updateRangeButtons() {
      rangeButtons.forEach((button) => {
        const active = button.dataset.range === state.range;
        button.classList.toggle("active", active);
        button.setAttribute("aria-pressed", active ? "true" : "false");
      });
      toggleButtons.forEach((button) => {
        const key = button.dataset.toggle;
        const active = key === "strikes" ? state.showStrikes : state.showCfd;
        button.classList.toggle("toggle-active", active);
        button.setAttribute("aria-pressed", active ? "true" : "false");
      });
    }

    function drawAxisLabel(parent, text, x, y, rotate) {
      svgEl(
        "text",
        {
          x,
          y,
          fill: "#72758A",
          "font-size": layout.yTitleSize,
          "text-anchor": "middle",
          transform: `rotate(${rotate} ${x} ${y})`,
        },
        parent,
      ).textContent = text;
    }

    function updateTooltip(point, x, y, showCfdValue) {
      const strikeDiff = point.price - 100;
      const strikeText = strikeDiff < 0
        ? `${formatCurrency(Math.abs(strikeDiff))} below £100 strike`
        : strikeDiff > 0
          ? `${formatCurrency(Math.abs(strikeDiff))} above £100 strike`
          : "At the £100 strike";

      tooltip.innerHTML = `
        <div class="tooltip-title">${formatDateLabel(point.time, false)}</div>
        <div class="tooltip-row"><span class="tooltip-key">Wholesale price</span><span class="tooltip-value">${formatPrice(point.price)}</span></div>
        <div class="tooltip-row"><span class="tooltip-key">Price source</span><span class="tooltip-value">${point.source}</span></div>
        <div class="tooltip-row"><span class="tooltip-key">Vs AR6 / AR7</span><span class="tooltip-value">${strikeText}</span></div>
        <div class="tooltip-row"><span class="tooltip-key">CfD share</span><span class="tooltip-value">${showCfdValue ? formatPct(point.cfdPct) : "No daily value"}</span></div>
      `;
      tooltip.style.display = "block";

      const wrapRect = chartWrap.getBoundingClientRect();
      const tooltipRect = tooltip.getBoundingClientRect();
      let left = x + 16;
      let top = y - tooltipRect.height - 14;

      if (left + tooltipRect.width > wrapRect.width - 8) {
        left = x - tooltipRect.width - 16;
      }
      if (top < 8) {
        top = y + 16;
      }
      tooltip.style.left = `${Math.max(8, left)}px`;
      tooltip.style.top = `${Math.max(8, top)}px`;
    }

    function hideTooltip() {
      tooltip.style.display = "none";
    }

    function render() {
      layout = getLayout();
      updateRangeButtons();

      const filteredPoints = getFilteredPoints();
      const scales = buildScales(filteredPoints);
      const bottomAxisY = state.showCfd ? scales.cfdBottom : scales.priceBottom;
      const svgHeight = bottomAxisY + layout.margin.bottom;
      svg.setAttribute("viewBox", `0 0 ${layout.width} ${svgHeight}`);

      clearSvg();

      svgEl("rect", { x: 0, y: 0, width: layout.width, height: svgHeight, fill: "#ffffff" }, svg);

      const priceArea = svgEl("g", {}, svg);
      const cfdArea = svgEl("g", {}, svg);
      const axisLayer = svgEl("g", {}, svg);
      const guideLayer = svgEl("g", {}, svg);
      const dataLayer = svgEl("g", {}, svg);
      const interactionLayer = svgEl("g", {}, svg);

      PRICE_TICKS.forEach((tick) => {
        const y = scales.priceScale(tick);
        svgEl(
          "line",
          {
            x1: layout.margin.left,
            y1: y,
            x2: layout.width - layout.margin.right + 10,
            y2: y,
            stroke: payload.colors.grid,
            "stroke-width": 1,
          },
          axisLayer,
        );
        const text = svgEl(
          "text",
          {
            x: layout.margin.left - 14,
            y: y + layout.axisFont / 3,
            fill: payload.colors.navy,
            "font-size": layout.axisFont,
            "text-anchor": "end",
          },
          axisLayer,
        );
        text.textContent = formatCurrency(tick);
      });

      if (state.showCfd) {
        CFD_TICKS.forEach((tick) => {
          const y = scales.cfdScale(tick);
          svgEl(
            "line",
            {
              x1: layout.margin.left,
              y1: y,
              x2: layout.width - layout.margin.right + 10,
              y2: y,
              stroke: payload.colors.grid,
              "stroke-width": 1,
            },
            axisLayer,
          );
          const text = svgEl(
            "text",
            {
              x: layout.margin.left - 14,
              y: y + layout.axisFont / 3,
              fill: payload.colors.navy,
              "font-size": layout.axisFont,
              "text-anchor": "end",
            },
            axisLayer,
          );
          text.textContent = `${tick}%`;
        });
      }

      drawAxisLabel(
        axisLayer,
        "Daily wholesale price (£/MWh)",
        layout.margin.left - 92,
        scales.priceTop + layout.priceHeight / 2,
        -90,
      );
      if (state.showCfd) {
        drawAxisLabel(
          axisLayer,
          "CfD share of GB demand",
          layout.margin.left - 92,
          scales.cfdTop + layout.cfdHeight / 2,
          -90,
        );
      }

      const xTicks = tickTimes(filteredPoints);
      xTicks.forEach((tickTime) => {
        const x = scales.xScale(tickTime);
        svgEl(
          "line",
          {
            x1: x,
            y1: bottomAxisY,
            x2: x,
            y2: bottomAxisY + 12,
            stroke: payload.colors.navy,
            "stroke-width": 2,
          },
          axisLayer,
        );
        const label = svgEl(
          "text",
          {
            x,
            y: bottomAxisY + 34,
            fill: payload.colors.navy,
            "font-size": layout.axisFont,
            "font-weight": 700,
            "text-anchor": tickTime === xTicks[0] ? "start" : tickTime === xTicks[xTicks.length - 1] ? "end" : "middle",
          },
          axisLayer,
        );
        label.textContent = formatDateLabel(tickTime, true);
      });

      if (state.showStrikes) {
        payload.strikeLevels.forEach((strike) => {
          const y = scales.priceScale(strike.value);
          const labelY = scales.priceScale(strike.labelValue);
          const lineEndX = layout.width - layout.margin.right - 18;
          svgEl(
            "line",
            {
              x1: layout.margin.left,
              y1: y,
              x2: lineEndX,
              y2: y,
              stroke: payload.colors.red,
              "stroke-width": 1.5,
              "stroke-dasharray": "6 5",
            },
            guideLayer,
          );
          const label = svgEl(
            "text",
            {
              x: layout.width - layout.margin.right + layout.guideLabelGap,
              y: labelY + layout.labelFont / 3,
              fill: payload.colors.red,
              "font-size": layout.labelFont,
              "font-weight": 700,
              "text-anchor": "start",
            },
            guideLayer,
          );
          label.textContent = `${strike.label}  (£${strike.value})`;
          const bbox = label.getBBox();
          const background = svgEl(
            "rect",
            {
              x: bbox.x - 6,
              y: bbox.y - 3,
              width: bbox.width + 12,
              height: bbox.height + 6,
              rx: 3,
              ry: 3,
              fill: "#ffffff",
            },
            guideLayer,
          );
          guideLayer.insertBefore(background, label);
          svgEl(
            "line",
            {
              x1: lineEndX,
              y1: y,
              x2: bbox.x - 4,
              y2: labelY,
              stroke: payload.colors.red,
              "stroke-width": 1.4,
              "stroke-linecap": "round",
            },
            guideLayer,
          );
        });
      }

      if (eventTime >= scales.xMin && eventTime <= scales.xMax) {
        const eventX = scales.xScale(eventTime);
        svgEl(
          "line",
          {
            x1: eventX,
            y1: scales.priceTop,
            x2: eventX,
            y2: scales.priceBottom,
            stroke: "#B9BDC8",
            "stroke-width": 1.2,
            "stroke-dasharray": layout.crosshairDash,
          },
          guideLayer,
        );
        const eventLabel = svgEl(
          "text",
          {
            x: Math.min(eventX + 10, layout.width - layout.margin.right - 80),
            y: scales.priceTop + 24,
            fill: "#555555",
            "font-size": layout.labelFont + 2,
          },
          guideLayer,
        );
        eventLabel.textContent = payload.eventLabel;
      }

      const priceAreaPath = areaPath(filteredPoints, (point) => scales.xScale(point.time), (point) => scales.priceScale(point.price), scales.priceBottom);
      svgEl(
        "path",
        {
          d: priceAreaPath,
          fill: payload.colors.priceFill,
          opacity: 1,
        },
        priceArea,
      );

      svgEl(
        "path",
        {
          d: linePath(filteredPoints, (point) => scales.xScale(point.time), (point) => scales.priceScale(point.price)),
          fill: "none",
          stroke: payload.colors.blue,
          "stroke-width": 3,
          "stroke-linejoin": "round",
          "stroke-linecap": "round",
        },
        dataLayer,
      );

      if (state.showCfd) {
        const cfdPoints = filteredPoints.filter((point) => point.cfdPct !== null && !Number.isNaN(point.cfdPct));
        svgEl(
          "path",
          {
            d: areaPath(cfdPoints, (point) => scales.xScale(point.time), (point) => scales.cfdScale(point.cfdPct), scales.cfdBottom),
            fill: payload.colors.cfdFill,
            opacity: 1,
          },
          cfdArea,
        );
        svgEl(
          "path",
          {
            d: linePath(filteredPoints, (point) => scales.xScale(point.time), (point) => point.cfdPct === null ? null : scales.cfdScale(point.cfdPct)),
            fill: "none",
            stroke: payload.colors.navy,
            "stroke-width": 2.4,
            "stroke-linejoin": "round",
            "stroke-linecap": "round",
          },
          dataLayer,
        );
      }

      const hoverGroup = svgEl("g", {}, interactionLayer);
      const crosshair = svgEl(
        "line",
        {
          stroke: "#B9BDC8",
          "stroke-width": 1.2,
          "stroke-dasharray": layout.crosshairDash,
          visibility: "hidden",
        },
        hoverGroup,
      );
      const priceDot = svgEl(
        "circle",
        {
          r: 5,
          fill: payload.colors.blue,
          stroke: "#ffffff",
          "stroke-width": 2,
          visibility: "hidden",
        },
        hoverGroup,
      );
      const cfdDot = svgEl(
        "circle",
        {
          r: 5,
          fill: payload.colors.navy,
          stroke: "#ffffff",
          "stroke-width": 2,
          visibility: "hidden",
        },
        hoverGroup,
      );

      const overlay = svgEl(
        "rect",
        {
          x: layout.margin.left,
          y: scales.priceTop,
          width: scales.plotWidth,
          height: (state.showCfd ? scales.cfdBottom : scales.priceBottom) - scales.priceTop,
          fill: "transparent",
          cursor: "crosshair",
        },
        interactionLayer,
      );

      function moveHover(event) {
        const rect = svg.getBoundingClientRect();
        const ratioX = layout.width / rect.width;
        const ratioY = svgHeight / rect.height;
        const svgX = (event.clientX - rect.left) * ratioX;
        const svgY = (event.clientY - rect.top) * ratioY;
        const clampedX = Math.max(layout.margin.left, Math.min(layout.width - layout.margin.right, svgX));
        const hoverTime = scales.xMin + ((clampedX - layout.margin.left) / scales.plotWidth) * (scales.xMax - scales.xMin);
        const point = findClosestPoint(filteredPoints, hoverTime);
        if (!point) return;

        state.hoveredPoint = point;
        const pointX = scales.xScale(point.time);
        const pointY = scales.priceScale(point.price);
        const crosshairBottom = state.showCfd ? scales.cfdBottom : scales.priceBottom;

        crosshair.setAttribute("x1", pointX);
        crosshair.setAttribute("x2", pointX);
        crosshair.setAttribute("y1", scales.priceTop);
        crosshair.setAttribute("y2", crosshairBottom);
        crosshair.setAttribute("visibility", "visible");

        priceDot.setAttribute("cx", pointX);
        priceDot.setAttribute("cy", pointY);
        priceDot.setAttribute("visibility", "visible");

        const showCfdValue = point.cfdPct !== null && !Number.isNaN(point.cfdPct);
        if (state.showCfd && showCfdValue) {
          cfdDot.setAttribute("cx", pointX);
          cfdDot.setAttribute("cy", scales.cfdScale(point.cfdPct));
          cfdDot.setAttribute("visibility", "visible");
        } else {
          cfdDot.setAttribute("visibility", "hidden");
        }

        updateTooltip(point, event.clientX - chartWrap.getBoundingClientRect().left, event.clientY - chartWrap.getBoundingClientRect().top, showCfdValue);
      }

      function clearHover() {
        state.hoveredPoint = null;
        crosshair.setAttribute("visibility", "hidden");
        priceDot.setAttribute("visibility", "hidden");
        cfdDot.setAttribute("visibility", "hidden");
        hideTooltip();
      }

      overlay.addEventListener("pointerenter", moveHover);
      overlay.addEventListener("pointermove", moveHover);
      overlay.addEventListener("pointerdown", moveHover);
      overlay.addEventListener("pointerleave", clearHover);
    }

    function scheduleRender() {
      if (renderFrame) return;
      renderFrame = window.requestAnimationFrame(() => {
        renderFrame = null;
        render();
      });
    }

    rangeButtons.forEach((button) => {
      button.addEventListener("click", () => {
        state.range = button.dataset.range;
        hideTooltip();
        scheduleRender();
      });
    });

    toggleButtons.forEach((button) => {
      button.addEventListener("click", () => {
        if (button.dataset.toggle === "strikes") {
          state.showStrikes = !state.showStrikes;
        } else {
          state.showCfd = !state.showCfd;
        }
        hideTooltip();
        scheduleRender();
      });
    });

    if ("ResizeObserver" in window) {
      const resizeObserver = new ResizeObserver(() => scheduleRender());
      resizeObserver.observe(chartWrap);
    }
    window.addEventListener("resize", scheduleRender);
    window.addEventListener("orientationchange", scheduleRender);

    render();
  </script>
</body>
</html>
"""


def main() -> None:
    payload = build_payload()
    html = HTML_TEMPLATE
    html = html.replace("__PAYLOAD_JSON__", json.dumps(payload))
    html = html.replace("__BR_RED__", BR_RED)
    html = html.replace("__BR_BLUE__", BR_BLUE)
    html = html.replace("__BR_NAVY__", BR_NAVY)
    html = html.replace("__BR_BLACK__", BR_BLACK)
    html = html.replace("__BR_GREY__", BR_GREY)
    html = html.replace("__GRID_GREY__", GRID_GREY)
    html = html.replace("__PRICE_FILL__", payload["colors"]["priceFill"])
    html = html.replace("__CFD_FILL__", payload["colors"]["cfdFill"])
    OUTPUT_HTML_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_HTML_PATH.write_text(html, encoding="utf-8")
    print(f"Saved {OUTPUT_HTML_PATH}")


if __name__ == "__main__":
    main()
