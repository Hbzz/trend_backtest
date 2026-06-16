"""Command line entrypoint for the A-share trend B/S point backtest."""

from __future__ import annotations

import argparse
import json

from src.backtest import run_backtest
from src.chinese_output import make_chinese_summary
from src.config import BacktestConfig
from src.data_loader import load_market_data
from src.report import generate_report


def parse_args() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(description="Run A-share trend B/S point backtest.")
    parser.add_argument("--data_dir", default="data/raw", help="Directory containing one CSV per stock.")
    parser.add_argument("--start", default=None, help="Backtest start date, e.g. 2024-01-01.")
    parser.add_argument("--end", default=None, help="Backtest end date, e.g. 2026-06-30.")
    parser.add_argument("--initial_cash", type=float, default=200_000.0)
    parser.add_argument("--max_position_pct", type=float, default=0.25)
    parser.add_argument("--max_holdings", type=int, default=3)
    parser.add_argument("--min_amount_ma20", type=float, default=500_000_000.0)
    parser.add_argument("--sell_mode", choices=["half", "full"], default="half")
    parser.add_argument("--output_dir", default="outputs")
    return parser.parse_args()


def main() -> None:
    """Load local data, run the backtest and write reports."""
    args = parse_args()
    config = BacktestConfig(
        initial_cash=args.initial_cash,
        max_position_pct=args.max_position_pct,
        max_holdings=args.max_holdings,
        min_amount_ma20=args.min_amount_ma20,
        sell_mode=args.sell_mode,
        start_date=args.start,
        end_date=args.end,
        output_dir=args.output_dir,
    )
    data = load_market_data(args.data_dir, config)
    result = run_backtest(data, config)
    summary = generate_report(result.trades, result.equity_curve, config, raw_data=data, prepared_data=result.prepared_data)
    print(json.dumps(make_chinese_summary(summary), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
