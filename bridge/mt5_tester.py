"""
MT5 Strategy Tester - Runs actual MT5 backtests via command line.

Uses /tester /config: /skipwnd flags for headless tester-mode execution.
subprocess.run() blocks until MT5 finishes and exits — no polling needed.

Usage:
    from bridge.mt5_tester import MT5Tester

    tester = MT5Tester()
    result = tester.run_backtest(
        expert="ChannelBreakout.ex5",
        symbol="XAUUSD",
        timeframe="H1",
    )
    print(result.summary())

    # Batch mode from CSV:
    results = tester.run_batch("backtests.csv")
"""

import os
import subprocess
import time
import csv
import re
import shutil
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any

from .config import get_config, Config


@dataclass
class MT5TestResult:
    """Results from an MT5 Strategy Tester backtest."""
    success: bool
    expert: str
    symbol: str
    timeframe: str
    start_date: str
    end_date: str
    initial_deposit: float
    final_balance: float = 0.0
    net_profit: float = 0.0
    total_trades: int = 0
    profit_factor: float = 0.0
    max_drawdown: float = 0.0
    max_drawdown_pct: float = 0.0
    win_rate: float = 0.0
    sharpe_ratio: float = 0.0
    recovery_factor: float = 0.0
    expected_payoff: float = 0.0
    report_path: Optional[str] = None
    error: Optional[str] = None
    duration_seconds: float = 0.0

    def summary(self) -> str:
        if not self.success:
            return f"FAILED: {self.error}"
        pct = self.net_profit / self.initial_deposit * 100 if self.initial_deposit else 0
        return (
            f"\n=== MT5 Backtest Results ===\n"
            f"Expert: {self.expert}\n"
            f"Symbol: {self.symbol} | TF: {self.timeframe}\n"
            f"Period: {self.start_date} to {self.end_date}\n"
            f"Duration: {self.duration_seconds:.0f}s\n"
            f"\n"
            f"Deposit:       ${self.initial_deposit:,.0f}\n"
            f"Final Balance: ${self.final_balance:,.2f}\n"
            f"Net Profit:    ${self.net_profit:,.2f} ({pct:+.2f}%)\n"
            f"\n"
            f"Trades:        {self.total_trades}\n"
            f"Win Rate:      {self.win_rate:.1f}%\n"
            f"Profit Factor: {self.profit_factor:.2f}\n"
            f"Sharpe Ratio:  {self.sharpe_ratio:.2f}\n"
            f"Recovery:      {self.recovery_factor:.2f}\n"
            f"Expected:      ${self.expected_payoff:,.2f}\n"
            f"\n"
            f"Max Drawdown:  ${self.max_drawdown:,.2f} ({self.max_drawdown_pct:.2f}%)\n"
            f"===========================\n"
        )


class MT5Tester:
    """
    Run MT5 Strategy Tester backtests via command line.

    Key flags:
        /tester    - launch directly in tester mode
        /config:   - path to tester.ini
        /skipwnd   - skip main window (headless)

    subprocess.run() blocks until MT5 exits (ShutdownTerminal=1).
    No polling needed.
    """

    TIMEFRAME_MAP = {
        "M1": 1, "M5": 5, "M15": 15, "M30": 30,
        "H1": 60, "H2": 120, "H4": 240, "H6": 360, "H8": 480,
        "D1": 1440, "W1": 10080, "MN1": 43200,
    }

    def __init__(self, config: Optional[Config] = None):
        self.config = config or get_config()
        self.terminal_path = self.config.mt5_terminal_path
        self.data_folder = self.config.mt5_data_folder

    def _parse_setfile(self, setfile_path: str) -> str:
        """Parse .set file -> key=value lines for [TesterInputs]."""
        if not os.path.exists(setfile_path):
            return ""

        # Try UTF-16 first (MT5 native), then fallbacks
        for encoding in ["utf-16", "utf-16-le", "utf-8", "cp1252"]:
            try:
                with open(setfile_path, "r", encoding=encoding) as f:
                    lines = f.readlines()
                break
            except (UnicodeDecodeError, UnicodeError):
                continue
        else:
            # Last resort: binary
            with open(setfile_path, "rb") as f:
                content = f.read().replace(b'\x00', b'')
            lines = content.decode("utf-8", errors="ignore").split("\n")

        return "\n".join(
            line.strip() for line in lines
            if "=" in line and not line.strip().startswith(";")
        )

    def _create_tester_ini(
        self,
        expert: str,
        symbol: str,
        timeframe: str,
        start_date: str,
        end_date: str,
        deposit: float = 10000,
        leverage: int = 100,
        model: int = 1,
        setfile: Optional[str] = None,
        params: Optional[Dict[str, Any]] = None,
        report_name: Optional[str] = None,
        shutdown_terminal: bool = True,
        visual: bool = False,
    ) -> str:
        """Create tester.ini in the MT5 data folder. Returns path.

        Args:
            params: Dict of EA input parameters (e.g., {"Length": 50}).
                    Merged with setfile params (params dict wins on conflict).
        """
        period = self.TIMEFRAME_MAP.get(timeframe.upper(), 60)

        # Build TesterInputs from setfile + params dict
        input_lines = []
        if setfile:
            parsed = self._parse_setfile(setfile)
            if parsed:
                input_lines.append(parsed)
        if params:
            for k, v in params.items():
                input_lines.append(f"{k}={v}")

        tester_inputs = "\n".join(input_lines) if input_lines else ""

        if report_name is None:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            report_name = f"bt_{symbol}_{timeframe}_{ts}"

        expert_normalized = expert.replace("/", "\\")

        ini_content = f"""[Tester]
Expert={expert_normalized}
Symbol={symbol}
Period={period}
Model={model}
UseTickData={1 if model == 4 else 0}
FromDate={start_date}
ToDate={end_date}
Optimization=0
ShutdownTerminal={1 if shutdown_terminal else 0}
Report={report_name}
ReplaceReport=1
ReportType=1
InitialDeposit={int(deposit)}
Currency=USD
Leverage={leverage}
Visual=0"""

        if tester_inputs:
            ini_content += f"\n\n[TesterInputs]\n{tester_inputs}"

        tester_ini_path = os.path.join(str(self.data_folder), "tester.ini")
        with open(tester_ini_path, "w", encoding="cp1252") as f:
            f.write(ini_content.strip())

        return tester_ini_path

    def _kill_mt5(self, silent: bool = False):
        """Kill any running MT5 terminal processes."""
        try:
            result = subprocess.run(
                ["taskkill", "/F", "/IM", "terminal64.exe"],
                capture_output=True, timeout=10
            )
            if not silent and result.returncode == 0:
                print("[MT5] Killed existing process")
            time.sleep(3)
        except Exception:
            pass

    def _parse_html_report(self, report_path: str) -> Dict[str, Any]:
        """
        Parse MT5 Strategy Tester HTML report.
        Extracts all key metrics via regex.
        """
        result = {}

        try:
            with open(report_path, "rb") as f:
                raw = f.read()

            # Decode — try UTF-16, fallback to stripping nulls
            try:
                content = raw.decode("utf-16", errors="ignore")
            except Exception:
                content = raw.replace(b'\x00', b'').decode("utf-8", errors="ignore")

            # Helper: extract a metric value after a label
            def extract(label: str, as_type=float):
                # Pattern: Label:</td><td ...><b>VALUE</b>
                pattern = rf"{label}:\s*</td>\s*<td[^>]*>(?:<b>)?\s*([-\d\s,.]+)\s*(?:</b>)?"
                m = re.search(pattern, content, re.IGNORECASE)
                if m:
                    val = m.group(1).replace(" ", "").replace(",", "")
                    try:
                        return as_type(val)
                    except (ValueError, TypeError):
                        pass
                return as_type(0)

            def extract_pct(label: str):
                """Extract value and percentage from 'VALUE (PCT%)'."""
                pattern = rf"{label}:\s*</td>\s*<td[^>]*>(?:<b>)?\s*([-\d\s,.]+)\s*\(([\d.]+)%\)"
                m = re.search(pattern, content, re.IGNORECASE | re.DOTALL)
                if m:
                    val = m.group(1).replace(" ", "").replace(",", "")
                    pct = m.group(2)
                    try:
                        return float(val), float(pct)
                    except (ValueError, TypeError):
                        pass
                return 0.0, 0.0

            result["total_net_profit"] = extract("Total Net Profit")
            result["gross_profit"] = extract("Gross Profit")
            result["gross_loss"] = extract("Gross Loss")
            result["profit_factor"] = extract("Profit Factor")
            result["expected_payoff"] = extract("Expected Payoff")
            result["sharpe_ratio"] = extract("Sharpe Ratio")
            result["recovery_factor"] = extract("Recovery Factor")

            # Drawdown with percentage
            dd_val, dd_pct = extract_pct("Balance Drawdown Maximal")
            result["max_drawdown"] = dd_val
            result["max_drawdown_pct"] = dd_pct

            # If balance DD didn't parse, try equity DD
            if dd_val == 0:
                dd_val, dd_pct = extract_pct("Equity Drawdown Maximal")
                result["max_drawdown"] = dd_val
                result["max_drawdown_pct"] = dd_pct

            # Total Trades — MT5 reports "Total Deals", divide by 2
            total_deals = extract("Total Deals", int)
            if total_deals > 0:
                result["total_trades"] = total_deals // 2
            else:
                # Some reports use "Total Trades" directly
                result["total_trades"] = extract("Total Trades", int)

            # Win rate — "Profit Trades (% of total)" -> "COUNT (PCT%)"
            wt_val, wt_pct = extract_pct("Profit Trades \\(% of total\\)")
            result["win_rate"] = wt_pct
            result["profit_trades"] = int(wt_val)

            # Short/Long trades
            _, short_pct = extract_pct("Short Trades \\(won %\\)")
            _, long_pct = extract_pct("Long Trades \\(won %\\)")
            result["short_win_pct"] = short_pct
            result["long_win_pct"] = long_pct

            result["initial_deposit"] = extract("Initial Deposit")

        except Exception as e:
            result["error"] = str(e)

        return result

    def run_backtest(
        self,
        expert: str,
        symbol: str,
        timeframe: str = "H1",
        start_date: str = "2018.01.01",
        end_date: str = "2026.02.21",
        deposit: float = 10000,
        leverage: int = 100,
        model: int = 1,
        setfile: Optional[str] = None,
        params: Optional[Dict[str, Any]] = None,
        timeout: int = 600,
        kill_existing: bool = True,
        shutdown_terminal: bool = True,
        silent: bool = False,
        visual: bool = False,
    ) -> MT5TestResult:
        """
        Run a backtest using MT5 Strategy Tester.

        Launches MT5 with /tester /config: /skipwnd flags.
        Blocks until MT5 exits (ShutdownTerminal=1).

        Args:
            expert: EA path relative to MQL5/Experts/ (e.g., "MyEA.ex5")
            symbol: Trading symbol (e.g., "XAUUSD")
            timeframe: "M1","M5","M15","M30","H1","H4","D1"
            start_date: "YYYY.MM.DD"
            end_date: "YYYY.MM.DD"
            deposit: Initial deposit
            leverage: Account leverage
            model: 0=Every tick, 1=OHLC M1 (fast), 4=Real ticks (accurate)
            setfile: Path to .set file with EA parameters
            params: Dict of EA input overrides (e.g., {"Length": 50})
            timeout: Max seconds to wait
            kill_existing: Kill running MT5 first
            shutdown_terminal: If False, MT5 stays open after test
            silent: Suppress output
        """
        start_time = time.time()

        if kill_existing:
            self._kill_mt5(silent)

        report_name = f"bt_{symbol}_{timeframe}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        tester_ini_path = self._create_tester_ini(
            expert=expert,
            symbol=symbol,
            timeframe=timeframe,
            start_date=start_date,
            end_date=end_date,
            deposit=deposit,
            leverage=leverage,
            model=model,
            setfile=setfile,
            params=params,
            report_name=report_name,
            shutdown_terminal=shutdown_terminal,
            visual=visual,
        )

        if not silent:
            print(f"[MT5] {expert} on {symbol} {timeframe} ({start_date} - {end_date})")

        # Build command — skip main window unless visual mode
        if visual:
            cmd = f'"{self.terminal_path}" /tester /config:"{tester_ini_path}"'
        else:
            cmd = f'"{self.terminal_path}" /tester /config:"{tester_ini_path}" /skipwnd'

        if not silent:
            print(f"[MT5] Launching...")

        report_path = str(Path(self.data_folder) / f"{report_name}.htm")

        if shutdown_terminal:
            # BLOCKING — wait for MT5 to finish and exit
            try:
                subprocess.run(cmd, shell=True, timeout=timeout)
                time.sleep(3)  # give MT5 time to flush the report to disk
            except subprocess.TimeoutExpired:
                return MT5TestResult(
                    success=False, expert=expert, symbol=symbol,
                    timeframe=timeframe, start_date=start_date,
                    end_date=end_date, initial_deposit=deposit,
                    error=f"Timed out after {timeout}s"
                )
            except Exception as e:
                return MT5TestResult(
                    success=False, expert=expert, symbol=symbol,
                    timeframe=timeframe, start_date=start_date,
                    end_date=end_date, initial_deposit=deposit,
                    error=f"Failed to launch MT5: {e}"
                )
        else:
            # NON-BLOCKING — launch MT5, poll for report file
            try:
                subprocess.Popen(cmd, shell=True)
            except Exception as e:
                return MT5TestResult(
                    success=False, expert=expert, symbol=symbol,
                    timeframe=timeframe, start_date=start_date,
                    end_date=end_date, initial_deposit=deposit,
                    error=f"Failed to launch MT5: {e}"
                )

            if not silent:
                print(f"[MT5] Waiting for report...")

            # Poll for report file (MT5 writes it when test finishes)
            poll_interval = 2
            elapsed = 0
            while elapsed < timeout:
                time.sleep(poll_interval)
                elapsed += poll_interval
                if os.path.exists(report_path):
                    # Wait a moment for MT5 to finish writing
                    time.sleep(1)
                    break
            else:
                return MT5TestResult(
                    success=False, expert=expert, symbol=symbol,
                    timeframe=timeframe, start_date=start_date,
                    end_date=end_date, initial_deposit=deposit,
                    error=f"No report after {timeout}s (MT5 still running)",
                    duration_seconds=timeout,
                )

        duration = time.time() - start_time

        if not os.path.exists(report_path):
            # Try without .htm (some MT5 versions)
            for ext in [".htm", ".html"]:
                alt = str(Path(self.data_folder) / f"{report_name}{ext}")
                if os.path.exists(alt):
                    report_path = alt
                    break
            else:
                return MT5TestResult(
                    success=False, expert=expert, symbol=symbol,
                    timeframe=timeframe, start_date=start_date,
                    end_date=end_date, initial_deposit=deposit,
                    error="No report file generated",
                    duration_seconds=duration,
                )

        if not silent:
            print(f"[MT5] Report: {report_path}")

        # Parse report
        metrics = self._parse_html_report(report_path)
        net_profit = metrics.get("total_net_profit", 0)

        result = MT5TestResult(
            success=True,
            expert=expert,
            symbol=symbol,
            timeframe=timeframe,
            start_date=start_date,
            end_date=end_date,
            initial_deposit=deposit,
            final_balance=deposit + net_profit,
            net_profit=net_profit,
            total_trades=metrics.get("total_trades", 0),
            profit_factor=metrics.get("profit_factor", 0),
            max_drawdown=metrics.get("max_drawdown", 0),
            max_drawdown_pct=metrics.get("max_drawdown_pct", 0),
            win_rate=metrics.get("win_rate", 0),
            sharpe_ratio=metrics.get("sharpe_ratio", 0),
            recovery_factor=metrics.get("recovery_factor", 0),
            expected_payoff=metrics.get("expected_payoff", 0),
            report_path=report_path,
            duration_seconds=duration,
        )

        if not silent:
            print(result.summary())

        return result

    def run_batch(
        self,
        csv_path: str,
        start_date: str = "2018.01.01",
        end_date: str = "2026.02.21",
        deposit: float = 10000,
        leverage: int = 100,
        model: int = 1,
        setfiles_folder: Optional[str] = None,
        silent: bool = False,
    ) -> List[MT5TestResult]:
        """
        Run multiple backtests from a CSV file.

        CSV format:
            symbol,timeframe,ea,setfile
            XAUUSD,H1,ChannelBreakout.ex5,channel_gold.set
            EURUSD,H4,MeanRevert.ex5,mr_eurusd.set
        """
        results = []

        with open(csv_path, "r") as f:
            rows = list(csv.DictReader(f))

        total = len(rows)
        if not silent:
            print(f"[MT5] Batch: {total} backtests queued")

        for i, row in enumerate(rows):
            if not silent:
                print(f"\n[MT5] === Test {i+1}/{total} ===")

            setfile = None
            if row.get("setfile"):
                if setfiles_folder:
                    setfile = os.path.join(setfiles_folder, row["setfile"])
                else:
                    setfile = row["setfile"]

            try:
                result = self.run_backtest(
                    expert=row["ea"],
                    symbol=row["symbol"],
                    timeframe=row.get("timeframe", "H1"),
                    start_date=row.get("start_date", start_date),
                    end_date=row.get("end_date", end_date),
                    deposit=deposit,
                    leverage=leverage,
                    model=model,
                    setfile=setfile,
                    silent=silent,
                )
                results.append(result)
            except Exception as e:
                results.append(MT5TestResult(
                    success=False,
                    expert=row.get("ea", ""),
                    symbol=row.get("symbol", ""),
                    timeframe=row.get("timeframe", ""),
                    start_date=start_date,
                    end_date=end_date,
                    initial_deposit=deposit,
                    error=str(e),
                ))

        # Print summary
        if not silent:
            print(f"\n[MT5] === Batch Complete ===")
            passed = sum(1 for r in results if r.success)
            print(f"[MT5] {passed}/{total} successful")
            for r in results:
                status = "OK" if r.success else "FAIL"
                pf = f"PF={r.profit_factor:.2f}" if r.success else r.error
                print(f"  [{status}] {r.symbol} {r.timeframe}: {pf}")

        return results

    def compile_and_test(
        self,
        mq5_path: str,
        symbol: str,
        timeframe: str = "H1",
        start_date: str = "2018.01.01",
        end_date: str = "2026.02.21",
        deposit: float = 10000,
        model: int = 1,
        setfile: Optional[str] = None,
        silent: bool = False,
    ) -> MT5TestResult:
        """
        Compile an .mq5 file and run backtest in one call.

        Args:
            mq5_path: Path to .mq5 source file
        """
        from .compiler import Compiler

        mq5 = Path(mq5_path)
        if not mq5.exists():
            return MT5TestResult(
                success=False, expert=mq5.stem, symbol=symbol,
                timeframe=timeframe, start_date=start_date,
                end_date=end_date, initial_deposit=deposit,
                error=f"Source file not found: {mq5_path}"
            )

        # Copy to Experts folder
        target = self.config.mql5_experts_folder / mq5.name
        shutil.copy2(str(mq5), str(target))

        if not silent:
            print(f"[MT5] Compiling {mq5.name}...")

        # Compile
        compiler = Compiler(self.config)
        comp = compiler.compile(target)

        if not comp.success:
            error_msg = "; ".join(comp.errors[:3])
            return MT5TestResult(
                success=False, expert=mq5.stem, symbol=symbol,
                timeframe=timeframe, start_date=start_date,
                end_date=end_date, initial_deposit=deposit,
                error=f"Compilation failed: {error_msg}"
            )

        if not silent:
            print(f"[MT5] Compiled in {comp.compile_time:.1f}s")

        # Run backtest
        ex5_name = mq5.stem + ".ex5"
        return self.run_backtest(
            expert=ex5_name,
            symbol=symbol,
            timeframe=timeframe,
            start_date=start_date,
            end_date=end_date,
            deposit=deposit,
            model=model,
            setfile=setfile,
            silent=silent,
        )
