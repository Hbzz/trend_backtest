"""Command line entrypoint for market heat driven watchlist generation."""

from __future__ import annotations

import argparse
import os
import warnings

import pandas as pd

from src.market_heat import MarketHeatConfig, build_market_heat_report, export_market_heat_report


def parse_args() -> argparse.Namespace:
    """Parse command line arguments for market heat generation."""
    parser = argparse.ArgumentParser(description="生成 A 股市场热度和今日自选池。")
    parser.add_argument("--board_type", choices=["concept", "industry", "both"], default="both", help="板块类型。")
    parser.add_argument("--top_boards", type=int, default=10, help="每类板块取前 N 个。")
    parser.add_argument("--top_stocks_per_board", type=int, default=10, help="每个热板块取前 N 只成份股。")
    parser.add_argument("--max_watchlist_size", type=int, default=80, help="最终自选池最大股票数量。")
    parser.add_argument("--min_amount", type=float, default=500_000_000.0, help="个股成交额下限，默认5亿。")
    parser.add_argument("--output_dir", default="outputs/市场热度", help="市场热度输出目录。")
    parser.add_argument("--use_system_proxy", action="store_true", help="使用系统代理访问 AkShare/东方财富，默认绕过系统代理。")
    parser.add_argument("--eastmoney_page_size", type=int, default=50, help="东方财富分页大小，默认50；当前网络下100可能被远端断开。")
    parser.add_argument("--proxy_api_url", default=None, help="代理提取接口 URL；也可用环境变量 MARKET_HEAT_PROXY_API_URL。")
    parser.add_argument("--request_delay", type=float, default=1.0, help="访问东方财富前的延迟秒数，默认1秒，降低被断开的概率。")
    return parser.parse_args()


def main() -> None:
    """Generate and export market heat tables."""
    warnings.filterwarnings("ignore", category=pd.errors.SettingWithCopyWarning)
    args = parse_args()
    board_types = ("concept", "industry") if args.board_type == "both" else (args.board_type,)
    proxy_api_url = args.proxy_api_url or os.environ.get("MARKET_HEAT_PROXY_API_URL")
    config = MarketHeatConfig(
        board_types=board_types,
        top_boards=args.top_boards,
        top_stocks_per_board=args.top_stocks_per_board,
        max_watchlist_size=args.max_watchlist_size,
        min_stock_amount=args.min_amount,
        output_dir=args.output_dir,
        bypass_system_proxy=not args.use_system_proxy,
        eastmoney_page_size=args.eastmoney_page_size,
        proxy_api_url=proxy_api_url,
        request_delay_seconds=args.request_delay,
    )
    report = build_market_heat_report(config=config)
    export_market_heat_report(report, args.output_dir)

    print("市场热度自选池生成完成")
    print(f"输出目录：{args.output_dir}/")
    print("")
    print("请重点查看：")
    print("1. 市场情绪温度计.xlsx")
    print("2. 今日板块热度.xlsx")
    print("3. 热门板块成份股.xlsx")
    print("4. 今日自选池.xlsx")


if __name__ == "__main__":
    main()
