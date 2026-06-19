"""
MT5 Strategy Lab — bridge package.

Lets Claude Code autonomously write, compile, test, and report on MQL5 trading
strategies using MetaTrader 5's Strategy Tester. Backtests run via terminal64.exe
with INI config files (100% MT5 engine).
"""

from .config import Config, get_config
from .compiler import Compiler, CompilationResult
from .mt5_tester import MT5Tester, MT5TestResult
from .results_parser import ResultsParser, BacktestMetrics
from .reporter import build_pdf_report, reconstruct_equity_curve
from .mt5_window import patch_terminal_ini

__version__ = "1.1.0"
__all__ = [
    "Config",
    "get_config",
    "Compiler",
    "CompilationResult",
    "MT5Tester",
    "MT5TestResult",
    "ResultsParser",
    "BacktestMetrics",
    "build_pdf_report",
    "reconstruct_equity_curve",
    "patch_terminal_ini",
]
