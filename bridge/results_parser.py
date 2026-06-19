"""
Results Parser Module.

Parses MT5 Strategy Tester HTML reports and extracts key performance metrics.
"""

import re
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field
from datetime import datetime
from html.parser import HTMLParser


@dataclass
class BacktestMetrics:
    """Key performance metrics from a backtest."""
    # Basic info
    expert_name: str = ""
    symbol: str = ""
    timeframe: str = ""
    period: str = ""

    # Profit metrics
    total_net_profit: float = 0.0
    gross_profit: float = 0.0
    gross_loss: float = 0.0
    profit_factor: float = 0.0

    # Drawdown
    balance_drawdown_absolute: float = 0.0
    balance_drawdown_maximal: float = 0.0
    balance_drawdown_maximal_pct: float = 0.0
    equity_drawdown_absolute: float = 0.0
    equity_drawdown_maximal: float = 0.0
    equity_drawdown_maximal_pct: float = 0.0

    # Trade statistics
    total_trades: int = 0
    short_trades: int = 0
    short_trades_won_pct: float = 0.0
    long_trades: int = 0
    long_trades_won_pct: float = 0.0
    profit_trades: int = 0
    profit_trades_pct: float = 0.0
    loss_trades: int = 0
    loss_trades_pct: float = 0.0

    # Trade metrics
    largest_profit_trade: float = 0.0
    largest_loss_trade: float = 0.0
    average_profit_trade: float = 0.0
    average_loss_trade: float = 0.0

    # Consecutive
    max_consecutive_wins: int = 0
    max_consecutive_losses: int = 0
    max_consecutive_profit: float = 0.0
    max_consecutive_loss: float = 0.0

    # Risk metrics
    sharpe_ratio: float = 0.0
    recovery_factor: float = 0.0
    expected_payoff: float = 0.0

    # Deposit info
    initial_deposit: float = 0.0
    final_balance: float = 0.0

    # Quality score (calculated)
    quality_score: float = 0.0

    # Raw data
    raw_html: str = field(default="", repr=False)

    def calculate_quality_score(self) -> float:
        """
        Calculate an overall quality score for the strategy.

        Returns a score from 0-100 based on multiple factors.
        """
        score = 0.0

        # Profitability (30 points max)
        if self.profit_factor > 1.0:
            pf_score = min((self.profit_factor - 1.0) * 15, 30)
            score += pf_score

        # Win rate (20 points max)
        if self.profit_trades_pct > 50:
            wr_score = min((self.profit_trades_pct - 50) * 0.4, 20)
            score += wr_score

        # Drawdown (20 points max, lower is better)
        if self.equity_drawdown_maximal_pct < 30:
            dd_score = 20 - (self.equity_drawdown_maximal_pct * 0.67)
            score += max(dd_score, 0)

        # Trade count (10 points max, need enough trades for significance)
        if self.total_trades >= 100:
            score += 10
        elif self.total_trades >= 50:
            score += 7
        elif self.total_trades >= 20:
            score += 4

        # Recovery factor (10 points max)
        if self.recovery_factor > 0:
            rf_score = min(self.recovery_factor * 2, 10)
            score += rf_score

        # Sharpe ratio (10 points max)
        if self.sharpe_ratio > 0:
            sr_score = min(self.sharpe_ratio * 5, 10)
            score += sr_score

        self.quality_score = round(score, 2)
        return self.quality_score

    def to_dict(self) -> dict:
        """Convert metrics to dictionary."""
        return {
            "expert_name": self.expert_name,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "period": self.period,
            "total_net_profit": self.total_net_profit,
            "gross_profit": self.gross_profit,
            "gross_loss": self.gross_loss,
            "profit_factor": self.profit_factor,
            "balance_drawdown_maximal_pct": self.balance_drawdown_maximal_pct,
            "equity_drawdown_maximal_pct": self.equity_drawdown_maximal_pct,
            "total_trades": self.total_trades,
            "profit_trades_pct": self.profit_trades_pct,
            "sharpe_ratio": self.sharpe_ratio,
            "recovery_factor": self.recovery_factor,
            "expected_payoff": self.expected_payoff,
            "initial_deposit": self.initial_deposit,
            "final_balance": self.final_balance,
            "quality_score": self.quality_score,
        }

    def summary(self) -> str:
        """Get a human-readable summary of the metrics."""
        return f"""
Strategy: {self.expert_name}
Symbol: {self.symbol} | Timeframe: {self.timeframe}
Period: {self.period}

═══════════════════════════════════════
PROFITABILITY
───────────────────────────────────────
Net Profit:      ${self.total_net_profit:,.2f}
Gross Profit:    ${self.gross_profit:,.2f}
Gross Loss:      ${self.gross_loss:,.2f}
Profit Factor:   {self.profit_factor:.2f}

═══════════════════════════════════════
RISK
───────────────────────────────────────
Max DD (Balance): {self.balance_drawdown_maximal_pct:.2f}%
Max DD (Equity):  {self.equity_drawdown_maximal_pct:.2f}%
Recovery Factor:  {self.recovery_factor:.2f}
Sharpe Ratio:     {self.sharpe_ratio:.2f}

═══════════════════════════════════════
TRADES
───────────────────────────────────────
Total Trades:    {self.total_trades}
Win Rate:        {self.profit_trades_pct:.2f}%
Avg Win:         ${self.average_profit_trade:,.2f}
Avg Loss:        ${self.average_loss_trade:,.2f}
Expected Payoff: ${self.expected_payoff:,.2f}

═══════════════════════════════════════
QUALITY SCORE:   {self.quality_score:.1f}/100
═══════════════════════════════════════
"""


class MT5ReportParser(HTMLParser):
    """HTML parser for MT5 backtest reports."""

    def __init__(self):
        super().__init__()
        self.metrics = BacktestMetrics()
        self._current_tag = ""
        self._current_data = ""
        self._in_table = False
        self._in_row = False
        self._row_cells = []
        self._all_rows = []

    def handle_starttag(self, tag, attrs):
        self._current_tag = tag
        if tag == "table":
            self._in_table = True
        elif tag == "tr" and self._in_table:
            self._in_row = True
            self._row_cells = []

    def handle_endtag(self, tag):
        if tag == "table":
            self._in_table = False
        elif tag == "tr" and self._in_row:
            self._in_row = False
            if self._row_cells:
                self._all_rows.append(self._row_cells)
        elif tag in ("td", "th") and self._in_row:
            self._row_cells.append(self._current_data.strip())
            self._current_data = ""
        self._current_tag = ""

    def handle_data(self, data):
        if self._current_tag in ("td", "th"):
            self._current_data += data


class ResultsParser:
    """
    Parses MT5 Strategy Tester reports.

    Handles HTML report files generated by MT5's Strategy Tester.
    """

    # Mapping of report labels to metrics attributes
    METRIC_MAPPINGS = {
        "Total Net Profit": ("total_net_profit", float),
        "Gross Profit": ("gross_profit", float),
        "Gross Loss": ("gross_loss", float),
        "Profit Factor": ("profit_factor", float),
        "Balance Drawdown Absolute": ("balance_drawdown_absolute", float),
        "Balance Drawdown Maximal": ("balance_drawdown_maximal", float),
        "Equity Drawdown Absolute": ("equity_drawdown_absolute", float),
        "Equity Drawdown Maximal": ("equity_drawdown_maximal", float),
        "Total Trades": ("total_trades", int),
        "Short Trades (won %)": ("short_trades", int),
        "Long Trades (won %)": ("long_trades", int),
        "Profit Trades (% of total)": ("profit_trades", int),
        "Loss Trades (% of total)": ("loss_trades", int),
        "Largest profit trade": ("largest_profit_trade", float),
        "Largest loss trade": ("largest_loss_trade", float),
        "Average profit trade": ("average_profit_trade", float),
        "Average loss trade": ("average_loss_trade", float),
        "Maximum consecutive wins ($)": ("max_consecutive_wins", int),
        "Maximum consecutive losses ($)": ("max_consecutive_losses", int),
        "Sharpe Ratio": ("sharpe_ratio", float),
        "Recovery Factor": ("recovery_factor", float),
        "Expected Payoff": ("expected_payoff", float),
        "Initial Deposit": ("initial_deposit", float),
    }

    def parse_report(self, report_path: Path) -> Optional[BacktestMetrics]:
        """
        Parse an MT5 HTML backtest report.

        Args:
            report_path: Path to the HTML report file

        Returns:
            BacktestMetrics with parsed values, or None if parsing failed
        """
        if not report_path.exists():
            return None

        try:
            # Try different encodings
            content = None
            for encoding in ['utf-8', 'utf-16', 'cp1252', 'latin-1']:
                try:
                    content = report_path.read_text(encoding=encoding)
                    break
                except UnicodeError:
                    continue

            if content is None:
                return None

            metrics = BacktestMetrics(raw_html=content)

            # Parse using HTML parser
            parser = MT5ReportParser()
            parser.feed(content)

            # Process parsed rows
            self._extract_metrics(parser._all_rows, metrics)

            # Also try regex-based extraction for robustness
            self._extract_with_regex(content, metrics)

            # Calculate quality score
            metrics.calculate_quality_score()

            return metrics

        except Exception as e:
            print(f"Error parsing report: {e}")
            return None

    def _extract_metrics(self, rows: list, metrics: BacktestMetrics) -> None:
        """Extract metrics from parsed table rows."""
        for row in rows:
            if len(row) >= 2:
                label = row[0].strip()
                value = row[1].strip()

                # Handle special cases with percentages
                if "won %" in label.lower():
                    self._parse_trades_with_pct(label, value, metrics)
                elif "% of total" in label.lower():
                    self._parse_trades_with_pct(label, value, metrics)
                elif "Drawdown Maximal" in label:
                    self._parse_drawdown(label, value, metrics)
                else:
                    self._set_metric(label, value, metrics)

    def _extract_with_regex(self, content: str, metrics: BacktestMetrics) -> None:
        """Extract metrics using regex patterns."""
        # Expert name
        match = re.search(r'Expert:.*?([A-Za-z0-9_]+)', content)
        if match:
            metrics.expert_name = match.group(1)

        # Symbol
        match = re.search(r'Symbol:.*?([A-Z0-9]+)', content)
        if match:
            metrics.symbol = match.group(1)

        # Period/Timeframe
        match = re.search(r'Period:.*?([A-Z0-9]+\s*\([^)]+\))', content)
        if match:
            metrics.timeframe = match.group(1)

        # Testing period
        match = re.search(r'(\d{4}\.\d{2}\.\d{2}\s*-\s*\d{4}\.\d{2}\.\d{2})', content)
        if match:
            metrics.period = match.group(1)

    def _parse_trades_with_pct(self, label: str, value: str, metrics: BacktestMetrics) -> None:
        """Parse trade statistics that include percentages."""
        # Format: "123 (45.67%)"
        match = re.match(r'(\d+)\s*\(([0-9.]+)%?\)', value)
        if match:
            count = int(match.group(1))
            pct = float(match.group(2))

            if "Short" in label:
                metrics.short_trades = count
                metrics.short_trades_won_pct = pct
            elif "Long" in label:
                metrics.long_trades = count
                metrics.long_trades_won_pct = pct
            elif "Profit Trades" in label:
                metrics.profit_trades = count
                metrics.profit_trades_pct = pct
            elif "Loss Trades" in label:
                metrics.loss_trades = count
                metrics.loss_trades_pct = pct

    def _parse_drawdown(self, label: str, value: str, metrics: BacktestMetrics) -> None:
        """Parse drawdown values that include percentages."""
        # Format: "1234.56 (12.34%)"
        match = re.match(r'([0-9.]+)\s*\(([0-9.]+)%?\)', value)
        if match:
            amount = float(match.group(1))
            pct = float(match.group(2))

            if "Balance" in label:
                metrics.balance_drawdown_maximal = amount
                metrics.balance_drawdown_maximal_pct = pct
            elif "Equity" in label:
                metrics.equity_drawdown_maximal = amount
                metrics.equity_drawdown_maximal_pct = pct

    def _set_metric(self, label: str, value: str, metrics: BacktestMetrics) -> None:
        """Set a metric value based on label mapping."""
        for key, (attr, dtype) in self.METRIC_MAPPINGS.items():
            if key in label:
                try:
                    # Clean value string
                    clean_value = re.sub(r'[^\d.\-]', '', value)
                    if clean_value:
                        setattr(metrics, attr, dtype(clean_value))
                except (ValueError, TypeError):
                    pass
                break

    def parse_multiple_reports(self, report_folder: Path) -> list[BacktestMetrics]:
        """
        Parse all HTML reports in a folder.

        Args:
            report_folder: Path to folder containing reports

        Returns:
            List of BacktestMetrics
        """
        results = []
        for report_file in report_folder.glob("*.html"):
            metrics = self.parse_report(report_file)
            if metrics:
                results.append(metrics)
        return results

    def compare_results(
        self,
        results: list[BacktestMetrics],
        sort_by: str = "quality_score"
    ) -> list[BacktestMetrics]:
        """
        Compare and sort multiple backtest results.

        Args:
            results: List of BacktestMetrics
            sort_by: Attribute to sort by (descending)

        Returns:
            Sorted list of results
        """
        return sorted(
            results,
            key=lambda x: getattr(x, sort_by, 0),
            reverse=True
        )
