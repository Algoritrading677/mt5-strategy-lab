"""
MT5 Bridge — MCP Server.

Exposes the bridge to Claude Code as a set of tools so Claude can autonomously
write a strategy, compile it, fix compile errors, run backtests (fast or real
ticks), parse results, and build a PDF report. Visual runs open MT5 straight on
the Graph (equity-curve) tab so you watch it draw itself live.

Run (stdio transport, which is what Claude Code expects):
    python -m bridge.server

Requires: pip install fastmcp MetaTrader5 matplotlib reportlab
"""

import shutil
import traceback
from pathlib import Path
from typing import Optional, Dict, Any

from fastmcp import FastMCP

from .config import get_config
from .compiler import Compiler
from .mt5_tester import MT5Tester
from .results_parser import ResultsParser
from .reporter import build_pdf_report
from .mt5_window import patch_terminal_ini, GRAPH_TAB

mcp = FastMCP("mt5-bridge")

# Model codes (match mt5_tester.MT5Tester)
#   0 = Every tick            (slow)
#   1 = OHLC 1-minute         (FAST screening — default)
#   2 = Open prices only      (fastest, directional check)
#   4 = Every tick, real ticks (most realistic — use for survivors)
FAST_MODEL = 1
REAL_TICK_MODEL = 4


def _cfg():
    return get_config()


# ---------------------------------------------------------------------------
# 0. Health / sanity
# ---------------------------------------------------------------------------
@mcp.tool()
def mt5_health() -> Dict[str, Any]:
    """
    Check the bridge is wired correctly. Returns which MT5 paths exist
    (terminal64, metaeditor64, data folder, Experts folder). ALWAYS call this
    first in a fresh session before writing or testing anything.
    """
    try:
        return {"ok": True, **_cfg().validate()}
    except Exception as e:
        return {"ok": False, "error": str(e), "trace": traceback.format_exc()}


# ---------------------------------------------------------------------------
# 1. Write the strategy source
# ---------------------------------------------------------------------------
@mcp.tool()
def write_strategy(name: str, mql5_code: str) -> Dict[str, Any]:
    """
    Write an MQL5 Expert Advisor source file into the Experts/AIGenerated folder.

    Args:
        name: strategy name WITHOUT extension (e.g. "GoldBreakoutH1").
        mql5_code: the COMPLETE .mq5 source (no placeholders, no '...rest').

    Returns the saved path. Call compile_strategy(name) next.
    """
    try:
        cfg = _cfg()
        cfg.ensure_generated_folder()
        path = cfg.generated_folder / f"{name}.mq5"
        path.write_text(mql5_code, encoding="utf-8")
        return {"ok": True, "name": name, "path": str(path), "bytes": len(mql5_code)}
    except Exception as e:
        return {"ok": False, "error": str(e), "trace": traceback.format_exc()}


# ---------------------------------------------------------------------------
# 2. Compile (returns errors/warnings so Claude can self-fix)
# ---------------------------------------------------------------------------
@mcp.tool()
def compile_strategy(name: str) -> Dict[str, Any]:
    """
    Compile Experts/AIGenerated/<name>.mq5 with metaeditor64 (headless).

    Returns {success, errors, warnings, ex5_path, log}. If success is False,
    READ the 'errors' list, fix the .mq5 with write_strategy, and call this
    again. Repeat until success (cap yourself at ~5 attempts).
    """
    try:
        cfg = _cfg()
        compiler = Compiler(cfg)
        src = cfg.generated_folder / f"{name}.mq5"
        result = compiler.compile(src)
        return {
            "ok": True,
            "success": result.success,
            "errors": result.errors,
            "warnings": result.warnings,
            "ex5_path": str(result.output_file) if result.output_file else None,
            "compile_time": round(result.compile_time, 2),
        }
    except Exception as e:
        return {"ok": False, "error": str(e), "trace": traceback.format_exc()}


# ---------------------------------------------------------------------------
# 3. Run a backtest
# ---------------------------------------------------------------------------
@mcp.tool()
def run_backtest(
    name: str,
    symbol: str,
    timeframe: str = "H1",
    start_date: str = "2018.01.01",
    end_date: str = "2026.02.21",
    deposit: float = 10000,
    leverage: int = 100,
    model: int = FAST_MODEL,
    params: Optional[Dict[str, Any]] = None,
    visual: bool = False,
    timeout: int = 600,
) -> Dict[str, Any]:
    """
    Run an MT5 Strategy Tester backtest on Experts/AIGenerated/<name>.ex5.

    Args:
        name: strategy name (the compiled .ex5 in AIGenerated).
        symbol: e.g. "XAUUSD", "EURUSD", "GER40".
        timeframe: M1/M5/M15/M30/H1/H4/D1/...
        start_date / end_date: "YYYY.MM.DD".
        model: 1 = OHLC M1 (FAST, default, for screening),
               4 = real ticks (most realistic, for survivors),
               2 = open prices (fastest), 0 = every tick.
        params: optional dict of EA input overrides, e.g. {"InpFastMA": 20}.
        visual: True keeps MT5 visible and opens it on the Graph tab so you
                watch the equity curve draw itself live (slightly slower).

    Returns the full metrics dict + report_path (HTML). Pass report_path to
    parse_report() or make_report().
    """
    try:
        cfg = _cfg()
        # Visual run: patch terminal.ini so MT5 opens on the Graph tab. The
        # tester force-kills MT5 first, so the patched ini survives the relaunch.
        if visual:
            try:
                patch_terminal_ini(cfg, tester_tab=GRAPH_TAB)
            except Exception:
                pass  # non-fatal; the backtest still runs
        tester = MT5Tester(cfg)
        expert = f"AIGenerated/{name}.ex5"
        res = tester.run_backtest(
            expert=expert, symbol=symbol, timeframe=timeframe,
            start_date=start_date, end_date=end_date, deposit=deposit,
            leverage=leverage, model=model, params=params,
            timeout=timeout, visual=visual, silent=True,
        )
        return {
            "ok": res.success,
            "error": res.error,
            "name": name,
            "symbol": symbol,
            "timeframe": timeframe,
            "model": model,
            "period": f"{start_date} - {end_date}",
            "net_profit": res.net_profit,
            "final_balance": res.final_balance,
            "profit_factor": res.profit_factor,
            "max_drawdown": res.max_drawdown,
            "max_drawdown_pct": res.max_drawdown_pct,
            "total_trades": res.total_trades,
            "win_rate": res.win_rate,
            "sharpe_ratio": res.sharpe_ratio,
            "recovery_factor": res.recovery_factor,
            "expected_payoff": res.expected_payoff,
            "initial_deposit": res.initial_deposit,
            "report_path": res.report_path,
            "duration_seconds": round(res.duration_seconds, 1),
        }
    except Exception as e:
        return {"ok": False, "error": str(e), "trace": traceback.format_exc()}


# ---------------------------------------------------------------------------
# 4. Rich parse of an existing HTML report (adds quality_score)
# ---------------------------------------------------------------------------
@mcp.tool()
def parse_report(report_path: str) -> Dict[str, Any]:
    """
    Parse an MT5 HTML report into the full metric set, including the computed
    quality_score (0-100). Use when you want every metric (long/short splits,
    consecutive wins, averages) beyond what run_backtest returns.
    """
    try:
        metrics = ResultsParser().parse_report(Path(report_path))
        if metrics is None:
            return {"ok": False, "error": "Could not parse report."}
        d = metrics.to_dict()
        d["ok"] = True
        return d
    except Exception as e:
        return {"ok": False, "error": str(e), "trace": traceback.format_exc()}


# ---------------------------------------------------------------------------
# 5. Build the PDF report (description + metrics + equity curve + verdict)
# ---------------------------------------------------------------------------
@mcp.tool()
def make_report(
    name: str,
    strategy_description: str,
    metrics: Dict[str, Any],
    report_path: Optional[str] = None,
    out_dir: Optional[str] = None,
    extra_notes: Optional[str] = None,
    interpretation: Optional[Any] = None,
    leverage: Optional[int] = None,
    broker: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Build a polished PDF backtest report (dark equity+drawdown chart, styled
    metrics table, interpretation, footer) and return its path.

    Args:
        name: strategy name (used in the title and filename).
        strategy_description: plain-English description of the rules tested.
        metrics: the dict returned by run_backtest or parse_report.
        report_path: the MT5 HTML report (drives the equity/drawdown chart and
                     fills richer metrics like avg win/loss and winners/losers).
        out_dir: where to save the PDF (default: <data_folder>/Reports).
        extra_notes: optional free-text notes.
        interpretation: YOUR analysis as a list of short bullet strings (or a
                        newline-separated string). 3-5 bullets reads best. If
                        omitted, the report auto-computes sensible bullets.
        leverage: account leverage (e.g. 100) shown in the table.
        broker: broker label for the footer; auto-derived from the terminal path
                if omitted.
    """
    try:
        cfg = _cfg()
        if out_dir is None:
            out_dir = str(cfg.mt5_data_folder / "Reports")
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        out_pdf = str(Path(out_dir) / f"{name}_report.pdf")
        initial = metrics.get("initial_deposit", 10000) or 10000
        if broker is None:
            # e.g. "...\YourBroker MetaTrader 5\terminal64.exe" -> "YourBroker"
            folder = cfg.mt5_terminal_path.parent.name
            broker = folder.replace("MetaTrader 5", "").strip() or None
        path = build_pdf_report(
            out_path=out_pdf, strategy_name=name,
            strategy_description=strategy_description, metrics=metrics,
            report_path=report_path, initial_deposit=initial,
            extra_notes=extra_notes, interpretation=interpretation,
            broker=broker, leverage=leverage,
        )
        return {"ok": True, "pdf_path": path}
    except Exception as e:
        return {"ok": False, "error": str(e), "trace": traceback.format_exc()}


# ---------------------------------------------------------------------------
# 6. Visual setup — open MT5 on the Graph (equity-curve) tab
# ---------------------------------------------------------------------------
@mcp.tool()
def focus_graph_view(
    left: Optional[int] = None,
    top: Optional[int] = None,
    right: Optional[int] = None,
    bottom: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Patch terminal.ini so the NEXT MT5 launch opens on the Graph tab (the live
    equity curve) with side panes hidden. run_backtest already calls this
    automatically when visual=True, so you only need it directly to also dock
    the window to specific coordinates.

    Args:
        left/top/right/bottom: optional window position in pixels (e.g. the right
        half of a 3200px screen: left=1600 top=0 right=3200 bottom=1902). Pass all
        four or none.

    NOTE: MT5 must be closed when this runs (the tester force-kills it for you).
    """
    try:
        window = None
        if None not in (left, top, right, bottom):
            window = (left, top, right, bottom)
        return patch_terminal_ini(_cfg(), tester_tab=GRAPH_TAB, window=window)
    except Exception as e:
        return {"ok": False, "error": str(e), "trace": traceback.format_exc()}


# ---------------------------------------------------------------------------
# 7. Convenience: import an external .mq5 into AIGenerated
# ---------------------------------------------------------------------------
@mcp.tool()
def import_mq5(source_path: str, name: Optional[str] = None) -> Dict[str, Any]:
    """
    Copy an existing .mq5 file into Experts/AIGenerated so it can be compiled
    and tested. Useful when a strategy file already exists on disk.
    """
    try:
        cfg = _cfg()
        cfg.ensure_generated_folder()
        src = Path(source_path)
        if not src.exists():
            return {"ok": False, "error": f"Not found: {source_path}"}
        target_name = (name or src.stem) + ".mq5"
        target = cfg.generated_folder / target_name
        shutil.copy2(str(src), str(target))
        return {"ok": True, "name": Path(target_name).stem, "path": str(target)}
    except Exception as e:
        return {"ok": False, "error": str(e), "trace": traceback.format_exc()}


if __name__ == "__main__":
    mcp.run()  # stdio transport
