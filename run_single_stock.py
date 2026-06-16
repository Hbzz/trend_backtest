"""Command line entrypoint for single-stock B/S point analysis."""

from __future__ import annotations

import argparse

from src.config import BacktestConfig
from src.single_stock import run_single_stock_analysis


def parse_args() -> argparse.Namespace:
    """Parse command line arguments for single-stock analysis."""
    parser = argparse.ArgumentParser(description="运行单只 A 股趋势票 B/S 点回测。")
    parser.add_argument("--code", required=True, help="股票代码，例如 002384。")
    parser.add_argument("--name", default=None, help="股票名称，例如 东山精密。")
    parser.add_argument("--start", default=None, help="回测开始日期，例如 2020-01-01。")
    parser.add_argument("--end", default=None, help="回测结束日期，例如 2026-06-30。")
    parser.add_argument("--debug-date", default=None, help="指定某个交易日输出详细 B 点诊断，例如 2026-04-27。")
    parser.add_argument("--data_dir", default="data/raw", help="本地行情 CSV 目录。")
    parser.add_argument("--initial_cash", type=float, default=200_000.0)
    parser.add_argument("--max_position_pct", type=float, default=1.0)
    parser.add_argument("--min_amount_ma20", type=float, default=500_000_000.0)
    parser.add_argument("--output_root", default="outputs/单股分析")
    return parser.parse_args()


def main() -> None:
    """Run analysis and print a concise Chinese completion message."""
    args = parse_args()
    config = BacktestConfig(
        initial_cash=args.initial_cash,
        max_position_pct=args.max_position_pct,
        max_holdings=1,
        min_amount_ma20=args.min_amount_ma20,
        sell_mode="full",
        start_date=args.start,
        end_date=args.end,
    )
    result = run_single_stock_analysis(
        code=args.code,
        name=args.name,
        start=args.start,
        end=args.end,
        data_dir=args.data_dir,
        output_root=args.output_root,
        config=config,
        debug_date=args.debug_date,
    )

    print(f"单股分析完成：{result.name}")
    print(f"输出目录：{result.output_dir.as_posix()}/")
    print("")
    print("请重点查看：")
    print(f"1. {result.name}_策略总览.xlsx")
    print(f"2. {result.name}_B点统计.xlsx")
    print(f"3. {result.name}_交易明细.xlsx")
    print(f"4. {result.name}_当前状态.xlsx")
    print(f"5. {result.name}_BS点图.png")


if __name__ == "__main__":
    main()
