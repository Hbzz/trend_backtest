"""Persist backtest tables, metrics and charts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from .chinese_output import (
    OUTPUT_FILE_NAMES,
    configure_chinese_matplotlib,
    export_chinese_csv,
    export_chinese_excel,
    make_chinese_summary,
)
from .confirmation_plan import CONFIRMATION_COLUMNS, append_confirmation_plan
from .diagnostics import build_strategy_diagnostics
from .metrics import calculate_summary
from .utils import ensure_dir, frame_dates_to_str, to_builtin

configure_chinese_matplotlib()


def generate_report(
    trades: pd.DataFrame,
    equity_curve: pd.DataFrame,
    config,
    raw_data: Optional[pd.DataFrame] = None,
    prepared_data: Optional[pd.DataFrame] = None,
    run_diagnostics: bool = True,
) -> dict[str, Any]:
    """Write CSV, JSON and PNG outputs under config.output_dir."""
    output_dir = Path(config.output_dir)
    reports_dir = ensure_dir(output_dir / "reports")
    charts_dir = ensure_dir(output_dir / "charts")

    trades_out = frame_dates_to_str(trades) if not trades.empty else _empty_trades_frame()
    equity_out = frame_dates_to_str(equity_curve) if not equity_curve.empty else _empty_equity_frame()
    candidates_out = frame_dates_to_str(_latest_candidates(prepared_data))

    summary = calculate_summary(trades, equity_curve, config)

    chinese_summary = make_chinese_summary(summary)
    with (reports_dir / OUTPUT_FILE_NAMES["summary_json"]).open("w", encoding="utf-8") as file:
        json.dump(_jsonable(chinese_summary), file, ensure_ascii=False, indent=2)
    export_chinese_excel(pd.DataFrame([chinese_summary]), reports_dir / OUTPUT_FILE_NAMES["summary_xlsx"])
    export_chinese_csv(trades_out, reports_dir / OUTPUT_FILE_NAMES["trades_csv"])
    export_chinese_excel(trades_out, reports_dir / OUTPUT_FILE_NAMES["trades_xlsx"])
    export_chinese_csv(equity_out, reports_dir / OUTPUT_FILE_NAMES["equity_csv"])
    export_chinese_excel(equity_out, reports_dir / OUTPUT_FILE_NAMES["equity_xlsx"])
    export_chinese_csv(candidates_out, reports_dir / OUTPUT_FILE_NAMES["candidates_csv"])
    export_chinese_excel(candidates_out, reports_dir / OUTPUT_FILE_NAMES["candidates_xlsx"])

    _plot_equity_curve(equity_curve, charts_dir / OUTPUT_FILE_NAMES["equity_chart"])
    _plot_drawdown(equity_curve, charts_dir / OUTPUT_FILE_NAMES["drawdown_chart"])
    if run_diagnostics:
        build_strategy_diagnostics(
            trades=trades,
            equity_curve=equity_curve,
            output_dir=output_dir,
            raw_data=raw_data,
            config=config,
            run_sensitivity=raw_data is not None,
        )
    return summary


def _plot_equity_curve(equity_curve: pd.DataFrame, path: Path) -> None:
    """Draw total asset over time."""
    plt.figure(figsize=(10, 5))
    if not equity_curve.empty:
        plt.plot(equity_curve["date"], equity_curve["total_asset"], label="总资产")
    plt.title("收益曲线")
    plt.xlabel("日期")
    plt.ylabel("总资产")
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(path, dpi=150)
    plt.close()


def _plot_drawdown(equity_curve: pd.DataFrame, path: Path) -> None:
    """Draw account drawdown over time."""
    plt.figure(figsize=(10, 5))
    if not equity_curve.empty:
        plt.plot(equity_curve["date"], equity_curve["drawdown"], label="当前回撤", color="tab:red")
    plt.title("回撤曲线")
    plt.xlabel("日期")
    plt.ylabel("回撤")
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(path, dpi=150)
    plt.close()


def _jsonable(value: Any) -> Any:
    """Recursively convert values for JSON dumping."""
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    return to_builtin(value)


def _latest_candidates(prepared_data: Optional[pd.DataFrame]) -> pd.DataFrame:
    """Return latest-date B1/B2/B3 candidates for Chinese user reports."""
    columns = [
        "trade_date",
        "code",
        "name",
        "close",
        "low",
        "pct_chg",
        "amount_ma20",
        "ret_20",
        "ret_60",
        "ma5",
        "ma10",
        "ma20",
        "ma60",
        "b_point_signal",
        "signal_type",
        "signal_priority",
        "position_hint",
        "easy_to_chase_high",
        "invalid_condition",
        "trend_or_startup_filter",
        "break_high_20_prev",
        "high_20_prev",
        "amount_ratio",
        "volume_ratio",
        "close_strength",
        "distance_to_ma20",
        "reason",
        "no_b_point_reason",
        *CONFIRMATION_COLUMNS,
    ]
    if prepared_data is None or prepared_data.empty:
        return pd.DataFrame(columns=columns)

    latest_date = prepared_data["trade_date"].max()
    latest = prepared_data[prepared_data["trade_date"] == latest_date].copy()
    signal_column = "b_point_signal" if "b_point_signal" in latest.columns else "buy_signal"
    if signal_column not in latest.columns:
        return pd.DataFrame(columns=columns)
    latest = latest[latest[signal_column].isin(["B0", "B1", "B2", "B2_VCP", "B3"])]
    if latest.empty:
        return pd.DataFrame(columns=columns)

    latest["b_point_signal"] = latest[signal_column]
    latest["signal_type"] = latest["b_point_signal"]
    latest["reason"] = latest["b_point_signal"].map(
        {
            "B0": "股价放量突破前20日高点，成交额明显放大，收盘位置较强，属于主升启动观察信号。",
            "B1": "回踩10日线不破后企稳",
            "B2": "平台放量突破前20日高点",
            "B2_VCP": "VCP缩量收敛后放量突破20日高点",
            "B3": "分歧后放量反包",
        }
    )
    latest = append_confirmation_plan(latest, "b_point_signal")
    return latest[[column for column in columns if column in latest.columns]].sort_values(["signal_type", "code"])


def _empty_trades_frame() -> pd.DataFrame:
    """Return trades.csv headers even when there are no completed trades."""
    return pd.DataFrame(
        columns=[
            "code",
            "name",
            "buy_date",
            "buy_price",
            "buy_signal",
            "sell_date",
            "sell_price",
            "sell_signal",
            "shares",
            "pnl",
            "pnl_pct",
            "holding_days",
        ]
    )


def _empty_equity_frame() -> pd.DataFrame:
    """Return equity_curve.csv headers even when no dates are available."""
    return pd.DataFrame(columns=["date", "cash", "market_value", "total_asset", "daily_return", "drawdown"])
