"""Strategy diagnostics and parameter sensitivity analysis."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Iterable, Optional, Union

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .backtest import run_backtest
from .chinese_output import (
    OUTPUT_FILE_NAMES,
    configure_chinese_matplotlib,
    export_chinese_csv,
    export_chinese_excel,
)
from .config import BacktestConfig
from .metrics import calculate_summary
from .utils import ensure_dir

configure_chinese_matplotlib()


SIGNAL_LABELS = {
    "B0": "B0 主升启动放量突破",
    "B1": "B1 回踩 10 日线",
    "B2": "B2 平台突破",
    "B2_VCP": "B2增强 VCP缩量突破",
    "B3": "B3 分歧后反包",
}

STOP_RULES = {
    "跌破10日线减半": {"sell_mode": "half", "stop_loss_rule": "s1_half"},
    "跌破10日线全卖": {"sell_mode": "full", "stop_loss_rule": "s1_full"},
    "跌破20日线全卖": {"sell_mode": "full", "stop_loss_rule": "s2_full"},
}


def build_strategy_diagnostics(
    trades: pd.DataFrame,
    equity_curve: Optional[pd.DataFrame] = None,
    output_dir: Optional[Union[str, Path]] = None,
    raw_data: Optional[pd.DataFrame] = None,
    config: Optional[BacktestConfig] = None,
    run_sensitivity: bool = True,
) -> dict[str, pd.DataFrame]:
    """Build diagnostics tables and charts, optionally writing them to disk."""
    signal_diagnostics = calculate_signal_diagnostics(trades)
    sensitivity = pd.DataFrame()
    if raw_data is not None and config is not None and run_sensitivity:
        sensitivity = run_parameter_sensitivity(raw_data, config)

    if output_dir is not None:
        save_diagnostics_outputs(
            signal_diagnostics=signal_diagnostics,
            sensitivity=sensitivity,
            equity_curve=equity_curve,
            output_dir=output_dir,
        )
    return {"signal_diagnostics": signal_diagnostics, "parameter_sensitivity": sensitivity}


def calculate_signal_diagnostics(trades: pd.DataFrame) -> pd.DataFrame:
    """Summarize trade performance by B1/B2/B3 buy signal type."""
    rows = []
    for signal, label in SIGNAL_LABELS.items():
        group = _trades_for_signal(trades, signal)
        rows.append(_signal_record(signal, label, group))
    return pd.DataFrame(rows)


def run_parameter_sensitivity(
    raw_data: pd.DataFrame,
    base_config: BacktestConfig,
    ma10_buffers: Iterable[float] = (0.01, 0.02, 0.03, 0.05),
    ret_60_thresholds: Iterable[float] = (0.10, 0.20, 0.30, 0.50),
    amount_ma20_thresholds: Iterable[float] = (300_000_000, 500_000_000, 1_000_000_000, 2_000_000_000),
    stop_rules: Optional[dict[str, dict[str, str]]] = None,
) -> pd.DataFrame:
    """Run grid sensitivity tests and return one row per parameter combination."""
    stop_rules = stop_rules or STOP_RULES
    rows = []
    for ma10_range in ma10_buffers:
        for ret_60_threshold in ret_60_thresholds:
            for amount_threshold in amount_ma20_thresholds:
                for stop_rule_name, stop_rule_params in stop_rules.items():
                    config = replace(
                        base_config,
                        b1_touch_ma10_buffer=1.0 + ma10_range,
                        trend_ret_60_threshold=ret_60_threshold,
                        min_amount_ma20=amount_threshold,
                        sell_mode=stop_rule_params["sell_mode"],
                        stop_loss_rule=stop_rule_params["stop_loss_rule"],
                    )
                    result = run_backtest(raw_data, config)
                    summary = calculate_summary(result.trades, result.equity_curve, config)
                    rows.append(
                        _sensitivity_record(
                            ma10_range=ma10_range,
                            ret_60_threshold=ret_60_threshold,
                            amount_threshold=amount_threshold,
                            stop_rule_name=stop_rule_name,
                            summary=summary,
                        )
                    )
    return pd.DataFrame(rows)


def save_diagnostics_outputs(
    signal_diagnostics: pd.DataFrame,
    sensitivity: pd.DataFrame,
    equity_curve: Optional[pd.DataFrame],
    output_dir: Union[str, Path],
) -> None:
    """Write diagnostics CSV files and charts under the report output directory."""
    output_dir = Path(output_dir)
    reports_dir = ensure_dir(output_dir / "reports")
    charts_dir = ensure_dir(output_dir / "charts")

    sensitivity_out = sensitivity if not sensitivity.empty else _empty_parameter_sensitivity()
    monthly_returns = calculate_monthly_returns(equity_curve) if equity_curve is not None else _empty_monthly_returns()
    export_chinese_csv(signal_diagnostics, reports_dir / OUTPUT_FILE_NAMES["signal_stats_csv"])
    export_chinese_excel(signal_diagnostics, reports_dir / OUTPUT_FILE_NAMES["signal_stats_xlsx"])
    export_chinese_csv(sensitivity_out, reports_dir / OUTPUT_FILE_NAMES["sensitivity_csv"])
    export_chinese_excel(sensitivity_out, reports_dir / OUTPUT_FILE_NAMES["sensitivity_xlsx"])
    export_chinese_csv(monthly_returns, reports_dir / OUTPUT_FILE_NAMES["monthly_returns_csv"])
    export_chinese_excel(monthly_returns, reports_dir / OUTPUT_FILE_NAMES["monthly_returns_xlsx"])

    plot_signal_return_bar(signal_diagnostics, charts_dir / OUTPUT_FILE_NAMES["signal_chart"])
    plot_parameter_sensitivity_heatmap(sensitivity, charts_dir / OUTPUT_FILE_NAMES["sensitivity_chart"])
    if equity_curve is not None:
        plot_monthly_returns(equity_curve, charts_dir / OUTPUT_FILE_NAMES["monthly_chart"])


def plot_signal_return_bar(signal_diagnostics: pd.DataFrame, path: Union[str, Path]) -> None:
    """Draw a bar chart of average return by B point type."""
    plt.figure(figsize=(8, 5))
    labels = signal_diagnostics["买入信号"].tolist()
    values = signal_diagnostics["平均收益"].fillna(0).astype(float).tolist()
    colors = ["#4c78a8", "#f58518", "#eeca3b", "#54a24b"][: len(labels)]
    plt.bar(labels, values, color=colors)
    plt.axhline(0, color="black", linewidth=0.8)
    plt.title("B点收益对比")
    plt.xlabel("买入信号")
    plt.ylabel("平均收益")
    plt.grid(True, axis="y", alpha=0.3)
    plt.tight_layout()
    plt.savefig(path, dpi=150)
    plt.close()


def plot_parameter_sensitivity_heatmap(sensitivity: pd.DataFrame, path: Union[str, Path]) -> None:
    """Draw a heatmap of mean total return by ret_60 threshold and ma10 pullback range."""
    plt.figure(figsize=(8, 5))
    if sensitivity.empty:
        plt.title("参数敏感性热力图")
        plt.text(0.5, 0.5, "暂无参数敏感性数据", ha="center", va="center")
        plt.axis("off")
    else:
        pivot = sensitivity.pivot_table(
            index="ret_60阈值",
            columns="ma10回踩范围",
            values="总收益",
            aggfunc="mean",
        ).sort_index().sort_index(axis=1)
        image = plt.imshow(pivot.values, aspect="auto", cmap="RdYlGn")
        plt.colorbar(image, label="平均总收益")
        plt.xticks(range(len(pivot.columns)), [_format_pct(value) for value in pivot.columns])
        plt.yticks(range(len(pivot.index)), [_format_pct(value) for value in pivot.index])
        plt.xlabel("ma10回踩范围")
        plt.ylabel("ret_60阈值")
        plt.title("参数敏感性热力图")
        for row_idx, row_value in enumerate(pivot.index):
            for col_idx, col_value in enumerate(pivot.columns):
                value = pivot.loc[row_value, col_value]
                plt.text(col_idx, row_idx, _format_pct(value), ha="center", va="center", fontsize=8)
    plt.tight_layout()
    plt.savefig(path, dpi=150)
    plt.close()


def plot_monthly_returns(equity_curve: pd.DataFrame, path: Union[str, Path]) -> None:
    """Draw monthly account returns from the daily equity curve."""
    plt.figure(figsize=(10, 5))
    monthly = calculate_monthly_returns(equity_curve)
    if monthly.empty:
        plt.title("每月收益柱状图")
        plt.text(0.5, 0.5, "暂无资金曲线数据", ha="center", va="center")
        plt.axis("off")
    else:
        colors = np.where(monthly["monthly_return"] >= 0, "#54a24b", "#e45756")
        plt.bar(monthly["month"], monthly["monthly_return"], color=colors)
        plt.axhline(0, color="black", linewidth=0.8)
        plt.title("每月收益柱状图")
        plt.xlabel("月份")
        plt.ylabel("月收益率")
        plt.xticks(rotation=45, ha="right")
        plt.grid(True, axis="y", alpha=0.3)
    plt.tight_layout()
    plt.savefig(path, dpi=150)
    plt.close()


def calculate_monthly_returns(equity_curve: pd.DataFrame) -> pd.DataFrame:
    """Return one row per month with account monthly return."""
    if equity_curve.empty:
        return pd.DataFrame(columns=["month", "monthly_return"])
    curve = equity_curve.copy()
    curve["date"] = pd.to_datetime(curve["date"])
    monthly_asset = curve.set_index("date")["total_asset"].resample("ME").last()
    monthly_return = monthly_asset.pct_change()
    first_month = monthly_asset.index.min()
    first_asset = float(curve["total_asset"].iloc[0])
    if first_asset > 0 and pd.notna(first_month):
        monthly_return.loc[first_month] = monthly_asset.loc[first_month] / first_asset - 1.0
    result = monthly_return.dropna().reset_index()
    result["month"] = result["date"].dt.strftime("%Y-%m")
    result = result.rename(columns={"total_asset": "monthly_return"})
    return result[["month", "monthly_return"]]


def _signal_record(signal: str, label: str, trades: pd.DataFrame) -> dict[str, Union[float, int, str, None]]:
    """Build one B signal diagnostic row."""
    if trades.empty:
        return {
            "买入信号": signal,
            "信号名称": label,
            "交易次数": 0,
            "胜率": None,
            "平均收益": None,
            "中位数收益": None,
            "平均持仓天数": None,
            "最大盈利": None,
            "最大亏损": None,
            "最大回撤": 0.0,
            "盈亏比": None,
        }

    wins = trades[trades["pnl"] > 0]
    losses = trades[trades["pnl"] < 0]
    return {
        "买入信号": signal,
        "信号名称": label,
        "交易次数": int(len(trades)),
        "胜率": float((trades["pnl"] > 0).mean()),
        "平均收益": float(trades["pnl_pct"].mean()),
        "中位数收益": float(trades["pnl_pct"].median()),
        "平均持仓天数": float(trades["holding_days"].mean()),
        "最大盈利": float(trades["pnl_pct"].max()),
        "最大亏损": float(trades["pnl_pct"].min()),
        "最大回撤": _max_trade_sequence_drawdown(trades["pnl_pct"]),
        "盈亏比": _profit_loss_ratio(wins, losses),
    }


def _sensitivity_record(
    ma10_range: float,
    ret_60_threshold: float,
    amount_threshold: float,
    stop_rule_name: str,
    summary: dict,
) -> dict[str, Union[float, int, str, None]]:
    """Build one parameter sensitivity row."""
    total_return = summary.get("total_return")
    max_drawdown = summary.get("max_drawdown")
    combo = (
        f"ma10={_format_pct(ma10_range)}, "
        f"ret_60={_format_pct(ret_60_threshold)}, "
        f"amount_ma20={amount_threshold / 100_000_000:.0f}亿, "
        f"stop={stop_rule_name}"
    )
    return {
        "参数组合": combo,
        "ma10回踩范围": ma10_range,
        "ret_60阈值": ret_60_threshold,
        "amount_ma20阈值": amount_threshold,
        "止损规则": stop_rule_name,
        "总收益": total_return,
        "最大回撤": max_drawdown,
        "胜率": summary.get("win_rate"),
        "交易次数": summary.get("trade_count"),
        "收益回撤比": _return_drawdown_ratio(total_return, max_drawdown),
    }


def _trades_for_signal(trades: pd.DataFrame, signal: str) -> pd.DataFrame:
    """Return trades for a buy signal, handling empty trade tables."""
    if trades.empty or "buy_signal" not in trades.columns:
        return pd.DataFrame()
    return trades[trades["buy_signal"] == signal].copy()


def _profit_loss_ratio(wins: pd.DataFrame, losses: pd.DataFrame) -> Optional[float]:
    """Return average win divided by average absolute loss."""
    if wins.empty or losses.empty:
        return None
    avg_win = wins["pnl"].mean()
    avg_loss = losses["pnl"].mean()
    if avg_loss == 0:
        return None
    return float(avg_win / abs(avg_loss))


def _max_trade_sequence_drawdown(returns: pd.Series) -> float:
    """Calculate max drawdown from compounded trade returns for one signal type."""
    if returns.empty:
        return 0.0
    equity = pd.concat([pd.Series([1.0]), (1.0 + returns.astype(float)).cumprod()], ignore_index=True)
    drawdown = equity / equity.cummax() - 1.0
    return float(drawdown.min())


def _return_drawdown_ratio(total_return: Optional[float], max_drawdown: Optional[float]) -> Optional[float]:
    """Return total return divided by absolute max drawdown."""
    if total_return is None or max_drawdown in (None, 0):
        return None
    if pd.isna(total_return) or pd.isna(max_drawdown):
        return None
    if abs(float(max_drawdown)) == 0:
        return None
    return float(total_return) / abs(float(max_drawdown))


def _format_pct(value: float) -> str:
    """Format a decimal return as a compact percent string."""
    if pd.isna(value):
        return ""
    return f"{float(value) * 100:.0f}%"


def _empty_parameter_sensitivity() -> pd.DataFrame:
    """Return parameter_sensitivity.csv headers when no sensitivity data is available."""
    return pd.DataFrame(
        columns=[
            "参数组合",
            "ma10回踩范围",
            "ret_60阈值",
            "amount_ma20阈值",
            "止损规则",
            "总收益",
            "最大回撤",
            "胜率",
            "交易次数",
            "收益回撤比",
        ]
    )


def _empty_monthly_returns() -> pd.DataFrame:
    """Return monthly return headers when no equity curve is available."""
    return pd.DataFrame(columns=["month", "monthly_return"])
