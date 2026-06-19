"""
MT5 Pipeline — Example backtest run (standalone, without Claude Code).

Use this to sanity-check the bridge directly from Python before wiring up the
MCP server. Fill in your EA name, symbol and parameters.

    python run_example.py
"""
import sys
import ctypes
from pathlib import Path

# Make sure the project root is importable, then DPI-aware (for visual mode)
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    ctypes.windll.user32.SetProcessDPIAware()
except Exception:
    pass  # not on Windows / no GUI

from bridge.mt5_tester import MT5Tester

tester = MT5Tester()

r = tester.run_backtest(
    expert="AIGenerated/YourStrategy.ex5",  # compiled EA, relative to MQL5/Experts/
    symbol="XAUUSD",
    timeframe="H1",                # M1 M5 M15 M30 H1 H2 H4 D1
    start_date="2018.01.01",
    end_date="2026.01.01",
    deposit=10000,
    leverage=100,
    model=1,                       # 0=Every Tick  1=OHLC M1  2=Open Prices  4=Real Ticks
    params={                       # your EA's input parameters (optional)
        # "InpFastMA": 20,
        # "InpSlowMA": 50,
    },
    kill_existing=True,
    shutdown_terminal=False,       # keep MT5 open after the test
    visual=True,                   # show MT5 window (set False for headless screening)
)

if r.success:
    pct = r.net_profit / r.initial_deposit * 100 if r.initial_deposit else 0
    print(f"\n  PF={r.profit_factor:.2f}  Sharpe={r.sharpe_ratio:.2f}  "
          f"WR={r.win_rate:.1f}%  DD={r.max_drawdown_pct:.1f}%  "
          f"Net={pct:+.0f}%  Trades={r.total_trades}")
    print(f"  Report: {r.report_path}")
else:
    print(f"\nFAILED: {r.error}")
