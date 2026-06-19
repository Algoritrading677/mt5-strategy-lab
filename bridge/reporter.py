"""
Reporter Module — polished PDF backtest reports.

Produces a styled report:
  - A dark "Performance Summary" metrics table (navy headers, colored values).
  - A dark equity curve with green/red fills + a drawdown subplot underneath.
  - A "Notes & Interpretation" section (Claude-written or auto-computed).
  - A footer with timestamp / broker / build.

The equity + drawdown series are reconstructed from the Deals table inside MT5's
Strategy Tester HTML report (no screenshot needed). When a report path is given,
the reporter also parses it for the richer metrics (avg win/loss, winners/losers)
so the table is complete regardless of which metrics dict was passed in.

Dependencies (pip): matplotlib, reportlab
"""

import re
import io
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any, Union
from html.parser import HTMLParser

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.ticker import FuncFormatter
from matplotlib.gridspec import GridSpec

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image as RLImage,
)

# ---- palette -------------------------------------------------------------
INK        = colors.HexColor("#0d1117")   # chart background
PANEL      = colors.HexColor("#161b22")
NAVY       = colors.HexColor("#1c2333")   # table header
NAVY_ALT   = colors.HexColor("#f3f5f8")   # zebra light
GRID_LINE  = colors.HexColor("#d0d7de")
GREEN      = colors.HexColor("#1a7f37")
RED        = colors.HexColor("#cf222e")
GREY       = colors.HexColor("#57606a")
MUTED      = colors.HexColor("#8b949e")

GOLD_HEX   = "#e3b341"
GREEN_HEX  = "#2ea043"
RED_HEX    = "#da3633"
INK_HEX    = "#0d1117"
PANEL_HEX  = "#161b22"


# =========================================================================
# HTML parsing helpers
# =========================================================================
class _RowParser(HTMLParser):
    """Collect every table row as a list of cell strings."""

    def __init__(self):
        super().__init__()
        self.rows: List[List[str]] = []
        self._cur: List[str] = []
        self._buf = ""
        self._in_cell = False

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self._cur = []
        elif tag in ("td", "th"):
            self._in_cell = True
            self._buf = ""

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._in_cell:
            self._cur.append(self._buf.strip())
            self._in_cell = False
        elif tag == "tr" and self._cur:
            self.rows.append(self._cur)

    def handle_data(self, data):
        if self._in_cell:
            self._buf += data


def _read_html(report_path: str) -> str:
    raw = Path(report_path).read_bytes()
    try:
        return raw.decode("utf-16", errors="ignore")
    except Exception:
        return raw.replace(b"\x00", b"").decode("utf-8", errors="ignore")


def _to_float(s: str) -> Optional[float]:
    s = (s or "").replace(" ", "").replace("\xa0", "").replace(",", "")
    try:
        return float(s)
    except (ValueError, TypeError):
        return None


# =========================================================================
# Equity + drawdown reconstruction
# =========================================================================
def reconstruct_equity_curve(report_path: str, initial_deposit: float) -> Dict[str, list]:
    """Return {'x': [...], 'balance': [...]} parsed from the Deals table."""
    content = _read_html(report_path)
    parser = _RowParser()
    parser.feed(content)
    rows = parser.rows

    bal_idx = prof_idx = time_idx = None
    header_at = None
    for i, row in enumerate(rows):
        lowered = [c.lower() for c in row]
        if "balance" in lowered and ("time" in lowered or "deal" in lowered):
            header_at = i
            bal_idx = lowered.index("balance")
            if "profit" in lowered:
                prof_idx = lowered.index("profit")
            if "time" in lowered:
                time_idx = lowered.index("time")
            break

    xs: list = []
    balances: list = []
    if header_at is not None:
        running = initial_deposit
        n = 0
        for row in rows[header_at + 1:]:
            if len(row) <= bal_idx:
                continue
            bal = _to_float(row[bal_idx]) if bal_idx is not None else None
            if bal is None and prof_idx is not None and len(row) > prof_idx:
                p = _to_float(row[prof_idx])
                if p is not None:
                    running += p
                    bal = running
            if bal is None:
                continue
            x = n
            if time_idx is not None and len(row) > time_idx:
                m = re.search(r"\d{4}\.\d{2}\.\d{2}", row[time_idx])
                if m:
                    try:
                        x = datetime.strptime(m.group(0), "%Y.%m.%d")
                    except ValueError:
                        x = n
            xs.append(x)
            balances.append(bal)
            n += 1

    if len(balances) < 2:
        return {"x": [0, 1], "balance": [initial_deposit, initial_deposit]}
    return {"x": xs, "balance": balances}


def _drawdown_pct(balances: List[float]) -> List[float]:
    out, peak = [], balances[0]
    for b in balances:
        peak = max(peak, b)
        out.append((b - peak) / peak * 100.0 if peak else 0.0)
    return out


def _parse_extra_metrics(report_path: str) -> Dict[str, Any]:
    """Pull richer fields (avg win/loss, winners/losers) straight from the HTML."""
    content = _read_html(report_path)

    def grab(label, as_type=float):
        pat = rf"{label}:\s*</td>\s*<td[^>]*>(?:<b>)?\s*([-\d\s,.]+)"
        m = re.search(pat, content, re.IGNORECASE)
        if m:
            v = m.group(1).replace(" ", "").replace(",", "")
            try:
                return as_type(v)
            except (ValueError, TypeError):
                return None
        return None

    def grab_count_pct(label):
        pat = rf"{label}:\s*</td>\s*<td[^>]*>(?:<b>)?\s*([-\d\s,.]+)\s*\(([\d.]+)%\)"
        m = re.search(pat, content, re.IGNORECASE | re.DOTALL)
        if m:
            return _to_float(m.group(1)), _to_float(m.group(2))
        return None, None

    out: Dict[str, Any] = {}
    pw, ppct = grab_count_pct(r"Profit Trades \(% of total\)")
    lw, lpct = grab_count_pct(r"Loss Trades \(% of total\)")
    if pw is not None:
        out["profit_trades"] = int(pw); out["profit_trades_pct"] = ppct
    if lw is not None:
        out["loss_trades"] = int(lw); out["loss_trades_pct"] = lpct
    aw = grab("Average profit trade")
    al = grab("Average loss trade")
    if aw is not None:
        out["average_profit_trade"] = aw
    if al is not None:
        out["average_loss_trade"] = al
    return out


# =========================================================================
# Chart
# =========================================================================
def _render_chart(curve: Dict[str, list], initial_deposit: float, title: str) -> bytes:
    xs = curve["x"]
    ys = curve["balance"]
    dd = _drawdown_pct(ys)

    fig = plt.figure(figsize=(9.6, 5.0), facecolor=INK_HEX)
    gs = GridSpec(2, 1, height_ratios=[3, 1], hspace=0.08)

    ax = fig.add_subplot(gs[0]); ax.set_facecolor(PANEL_HEX)
    ax2 = fig.add_subplot(gs[1], sharex=ax); ax2.set_facecolor(PANEL_HEX)

    # --- equity ---
    ax.plot(xs, ys, color=GOLD_HEX, linewidth=1.5, zorder=3)
    ax.axhline(initial_deposit, color="#6e7681", linewidth=0.8, linestyle="-", zorder=2)
    ax.fill_between(xs, initial_deposit, ys, where=[y >= initial_deposit for y in ys],
                    color=GREEN_HEX, alpha=0.30, zorder=1, interpolate=True)
    ax.fill_between(xs, initial_deposit, ys, where=[y < initial_deposit for y in ys],
                    color=RED_HEX, alpha=0.22, zorder=1, interpolate=True)

    ax.set_title(title, color="white", fontsize=10, fontweight="bold", pad=8)
    ax.set_ylabel("Account Balance (USD)", color="#8b949e", fontsize=8)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"${v:,.0f}"))
    ax.tick_params(colors="#8b949e", labelsize=7)
    ax.grid(True, color="#21262d", linewidth=0.6, alpha=0.8)
    for s in ax.spines.values():
        s.set_color("#30363d")
    plt.setp(ax.get_xticklabels(), visible=False)

    # --- drawdown ---
    ax2.fill_between(xs, dd, 0, color=RED_HEX, alpha=0.55, zorder=1)
    ax2.plot(xs, dd, color=RED_HEX, linewidth=0.8, zorder=2)
    ax2.set_ylabel("Drawdown %", color="#8b949e", fontsize=8)
    ax2.tick_params(colors="#8b949e", labelsize=7)
    ax2.grid(True, color="#21262d", linewidth=0.6, alpha=0.8)
    for s in ax2.spines.values():
        s.set_color("#30363d")
    if dd:
        ax2.set_ylim(min(dd) * 1.15 - 0.01, 0.02)

    if xs and isinstance(xs[0], datetime):
        ax2.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
        for lbl in ax2.get_xticklabels():
            lbl.set_rotation(0)

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=140, facecolor=INK_HEX, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf.read()


# =========================================================================
# Formatting helpers
# =========================================================================
def _money(v) -> str:
    try:
        return f"${v:,.2f}"
    except (ValueError, TypeError):
        return str(v)


def _pretty_period(period: str) -> str:
    """'2018.01.01 - 2026.02.21' -> 'Jan 2018 – Jun 2026'."""
    if not period:
        return ""
    ds = re.findall(r"(\d{4})\.(\d{2})\.(\d{2})", period)
    months = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
              "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    if len(ds) >= 2:
        (y1, m1, _), (y2, m2, _) = ds[0], ds[1]
        return f"{months[int(m1)]} {y1} – {months[int(m2)]} {y2}"
    return period


def _years_span(period: str) -> float:
    ds = re.findall(r"(\d{4})\.(\d{2})\.(\d{2})", period or "")
    if len(ds) >= 2:
        a = datetime(int(ds[0][0]), int(ds[0][1]), int(ds[0][2]))
        b = datetime(int(ds[1][0]), int(ds[1][1]), int(ds[1][2]))
        return max((b - a).days / 365.25, 0.01)
    return 0.0


MODEL_LABELS = {
    0: "Every Tick", 1: "OHLC M1 (Fast)", 2: "Open Prices",
    4: "Every Tick (Real Ticks)",
}


# =========================================================================
# Interpretation
# =========================================================================
def _auto_interpretation(m: Dict[str, Any]) -> List[str]:
    bullets = []
    sym = m.get("symbol", "the instrument")
    tf = m.get("timeframe", "")
    trades = m.get("total_trades", 0) or 0
    years = _years_span(m.get("period", "")) or 0
    pf = m.get("profit_factor", 0) or 0
    wr = m.get("win_rate", m.get("profit_trades_pct", 0)) or 0
    net = m.get("net_profit", 0) or 0
    dep = m.get("initial_deposit", 0) or 0
    rr = m.get("reward_risk", 0) or 0

    if years > 0 and trades:
        bullets.append(f"The strategy trades ~{trades/years:.0f} times per year on "
                       f"{sym} {tf} ({trades} trades over {years:.1f} years).")
    if rr > 0:
        be = 100.0 / (1.0 + rr)
        rel = "above" if wr > be else "below"
        bullets.append(f"Win rate ({wr:.1f}%) is {rel} the theoretical breakeven for a "
                       f"{rr:.1f}:1 R:R system (~{be:.1f}%).")
    if pf:
        if pf >= 1.5:
            bullets.append(f"Profit Factor of {pf:.3f} indicates a solid edge: gross "
                           "profits clearly exceed gross losses.")
        elif pf > 1.0:
            bullets.append(f"Profit Factor of {pf:.3f} indicates gross profits only "
                           "marginally exceed gross losses — a thin but positive edge.")
        else:
            bullets.append(f"Profit Factor of {pf:.3f} (< 1.0) means the system loses "
                           "money over this sample; not worth developing as-is.")
    if dep and net:
        bullets.append(f"Net gain of {_money(net)} on a {_money(dep)} account "
                       f"({net/dep*100:+.2f}%) over the test window.")
    bullets.append("No backtester is reality; spread, slippage and modeling quality "
                   "materially affect outcomes. Past performance is not a guarantee.")
    return bullets


# =========================================================================
# Main entry point
# =========================================================================
def build_pdf_report(
    out_path: str,
    strategy_name: str,
    strategy_description: str,
    metrics: Dict[str, Any],
    report_path: Optional[str] = None,
    initial_deposit: float = 10000.0,
    extra_notes: Optional[str] = None,
    interpretation: Optional[Union[str, List[str]]] = None,
    broker: Optional[str] = None,
    build: Optional[str] = None,
    model_label: Optional[str] = None,
    leverage: Optional[int] = None,
) -> str:
    """Build the styled PDF and return its path."""
    out_path = str(out_path)
    m = dict(metrics)  # copy

    # Enrich from the HTML report if available
    if report_path and Path(report_path).exists():
        try:
            m.update({k: v for k, v in _parse_extra_metrics(report_path).items()
                      if v is not None})
        except Exception:
            pass

    # Derived fields
    aw = m.get("average_profit_trade")
    al = m.get("average_loss_trade")
    if aw and al and al != 0 and not m.get("reward_risk"):
        m["reward_risk"] = abs(aw / al)
    if model_label is None:
        model_label = MODEL_LABELS.get(m.get("model"), "")
    period_pretty = _pretty_period(m.get("period", ""))

    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Heading1"], fontSize=17,
                        textColor=colors.HexColor("#0d1117"), spaceAfter=2)
    sub = ParagraphStyle("sub", parent=styles["BodyText"], fontSize=9, textColor=GREY)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontSize=12.5,
                        textColor=colors.HexColor("#0d1117"), spaceBefore=12, spaceAfter=6)
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=9, leading=13)
    bullet = ParagraphStyle("bullet", parent=body, leftIndent=10, spaceAfter=4)
    foot = ParagraphStyle("foot", parent=body, fontSize=7.5, textColor=MUTED,
                          alignment=TA_CENTER, spaceBefore=4)

    doc = SimpleDocTemplate(out_path, pagesize=A4,
                            leftMargin=1.6 * cm, rightMargin=1.6 * cm,
                            topMargin=1.5 * cm, bottomMargin=1.4 * cm)
    story: list = []

    # ---- header ----
    story.append(Paragraph(f"{strategy_name} — Backtest Report", h1))
    story.append(Paragraph(
        f"{m.get('symbol','')} · {m.get('timeframe','')} · "
        f"{period_pretty} · {model_label}", sub))
    story.append(Spacer(1, 8))

    # ---- strategy description ----
    story.append(Paragraph("Strategy", h2))
    story.append(Paragraph(strategy_description.replace("\n", "<br/>"), body))

    # ---- performance summary table ----
    story.append(Paragraph("Performance Summary", h2))

    net = m.get("net_profit", 0) or 0
    final_bal = m.get("final_balance", initial_deposit + net)
    pf = m.get("profit_factor", 0) or 0
    dd_money = m.get("max_drawdown", 0) or 0
    dd_pct = m.get("max_drawdown_pct", 0) or 0
    rr = m.get("reward_risk", 0) or 0
    win = m.get("profit_trades")
    win_pct = m.get("profit_trades_pct")
    loss = m.get("loss_trades")
    loss_pct = m.get("loss_trades_pct")
    wr = m.get("win_rate", win_pct or 0)

    def split(cnt, pct):
        if cnt is None:
            return "—"
        return f"{int(cnt)} ({pct:.1f}%)" if pct is not None else f"{int(cnt)}"

    rows = [
        ["Metric", "Value", "Metric", "Value"],
        ["Initial Deposit", _money(initial_deposit), "Symbol / TF",
         f"{m.get('symbol','')} / {m.get('timeframe','')}"],
        ["Final Balance", _money(final_bal), "Test Period", period_pretty or "—"],
        ["Net P&L", _money(net), "Modelling", model_label or "—"],
        ["Total Trades", str(m.get("total_trades", 0)), "Reward:Risk",
         f"{rr:.2f}:1" if rr else "—"],
        ["Winners (TP)", split(win, win_pct), "Avg Win",
         _money(aw) if aw else "—"],
        ["Losers (SL)", split(loss, loss_pct), "Avg Loss",
         _money(al) if al else "—"],
        ["Profit Factor", f"{pf:.3f}x" if pf else "—", "Win Rate",
         f"{wr:.1f}%" if wr else "—"],
        ["Max Drawdown ($)", _money(dd_money), "Max Drawdown (%)",
         f"{dd_pct:.2f}%"],
        ["Recovery Factor", f"{m.get('recovery_factor',0):.3f}",
         "Leverage", f"1:{leverage}" if leverage else "—"],
    ]

    tbl = Table(rows, colWidths=[3.7 * cm, 4.0 * cm, 3.7 * cm, 4.0 * cm])
    tstyle = [
        # header row
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 9.5),
        ("TOPPADDING", (0, 0), (-1, 0), 7),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 7),
        # body
        ("FONTSIZE", (0, 1), (-1, -1), 9),
        ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 1), (2, -1), "Helvetica-Bold"),
        ("TEXTCOLOR", (0, 1), (0, -1), colors.HexColor("#24292f")),
        ("TEXTCOLOR", (2, 1), (2, -1), colors.HexColor("#24292f")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, NAVY_ALT]),
        ("LINEBELOW", (0, 1), (-1, -1), 0.4, GRID_LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 1), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
    ]
    # colored value cells (rows shifted by +1 for the header)
    tstyle.append(("TEXTCOLOR", (1, 3), (1, 3), GREEN if net >= 0 else RED))   # Net P&L
    tstyle.append(("FONTNAME", (1, 3), (1, 3), "Helvetica-Bold"))
    tstyle.append(("TEXTCOLOR", (1, 7), (1, 7), GREEN if pf >= 1 else RED))    # Profit Factor
    tbl.setStyle(TableStyle(tstyle))
    story.append(tbl)

    # ---- chart ----
    if report_path and Path(report_path).exists():
        try:
            curve = reconstruct_equity_curve(report_path, initial_deposit)
            title = (f"{strategy_name}  |  {m.get('symbol','')} {m.get('timeframe','')}  "
                     f"|  {period_pretty}  |  {model_label}")
            png = _render_chart(curve, initial_deposit, title)
            story.append(Paragraph("Equity Curve &amp; Drawdown", h2))
            story.append(RLImage(io.BytesIO(png), width=17.2 * cm, height=8.9 * cm))
        except Exception as e:
            story.append(Paragraph(f"<i>Equity curve unavailable: {e}</i>", body))

    # ---- interpretation ----
    story.append(Paragraph("Notes &amp; Interpretation", h2))
    if interpretation is None:
        items = _auto_interpretation(m)
    elif isinstance(interpretation, str):
        items = [b.strip("•- ").strip() for b in interpretation.split("\n") if b.strip()]
    else:
        items = list(interpretation)
    for b in items:
        story.append(Paragraph(f"•&nbsp;&nbsp;{b}", bullet))

    if extra_notes:
        story.append(Paragraph("Additional Notes", h2))
        story.append(Paragraph(extra_notes.replace("\n", "<br/>"), body))

    # ---- footer ----
    story.append(Spacer(1, 12))
    parts = [datetime.now().strftime("Generated: %Y-%m-%d %H:%M")]
    if broker:
        parts.append(f"Broker: {broker}")
    if build:
        parts.append(f"Build {build}")
    story.append(Paragraph("  |  ".join(parts), foot))

    doc.build(story)
    return out_path
