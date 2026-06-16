"""Command line entrypoint for batch watchlist analysis."""

from __future__ import annotations

import argparse

from src.config import BacktestConfig
from src.watchlist import analyze_watchlist


def parse_args() -> argparse.Namespace:
    """Parse command line arguments for watchlist analysis."""
    parser = argparse.ArgumentParser(description="批量分析自选池股票的 B/S 点。")
    parser.add_argument("--watchlist", required=True, help="自选池 CSV/XLSX 文件，例如 outputs/市场热度/今日自选池.xlsx。")
    parser.add_argument("--data_dir", default="data/raw", help="本地行情 CSV 目录。")
    parser.add_argument("--start", default=None, help="回测开始日期，例如 2024-01-01。")
    parser.add_argument("--end", default=None, help="回测结束日期，例如 2026-06-30。")
    parser.add_argument("--output_dir", default="outputs/自选池分析", help="自选池分析输出目录。")
    parser.add_argument("--limit", type=int, default=None, help="最多分析前 N 只股票。")
    parser.add_argument("--initial_cash", type=float, default=200_000.0)
    parser.add_argument("--max_position_pct", type=float, default=0.25)
    parser.add_argument("--min_amount_ma20", type=float, default=500_000_000.0)
    parser.add_argument("--no_download", action="store_true", help="只读取本地 CSV，缺数据时记录错误，不联网下载。")
    return parser.parse_args()


def main() -> None:
    """Run batch watchlist analysis and print output paths."""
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
    result = analyze_watchlist(
        watchlist=args.watchlist,
        data_dir=args.data_dir,
        output_dir=args.output_dir,
        start=args.start,
        end=args.end,
        config=config,
        limit=args.limit,
        allow_download=not args.no_download,
    )

    print("自选池批量分析完成")
    print(f"输出目录：{result.output_dir.as_posix()}/")
    print(f"分析成功：{len(result.summary)} 只")
    print(f"B点候选：{len(result.b_candidates)} 只")
    print(f"S点预警：{len(result.s_warnings)} 只")
    print(f"运行错误：{len(result.errors)} 只")
    print("")
    print("请重点查看：")
    print("1. 自选池汇总.xlsx")
    print("2. 今日B点候选.xlsx")
    print("3. 今日S点预警.xlsx")
    print("4. 个股/ 目录下的单股分析结果")


if __name__ == "__main__":
    main()
