"""Chinese output helpers for user-facing reports."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Union

import pandas as pd


OUTPUT_FILE_NAMES = {
    "summary_json": "策略总览.json",
    "summary_xlsx": "策略总览.xlsx",
    "trades_csv": "交易明细.csv",
    "trades_xlsx": "交易明细.xlsx",
    "equity_csv": "每日资金曲线.csv",
    "equity_xlsx": "每日资金曲线.xlsx",
    "candidates_csv": "今日B点候选.csv",
    "candidates_xlsx": "今日B点候选.xlsx",
    "signal_stats_csv": "B点统计.csv",
    "signal_stats_xlsx": "B点统计.xlsx",
    "sensitivity_csv": "参数敏感性分析.csv",
    "sensitivity_xlsx": "参数敏感性分析.xlsx",
    "monthly_returns_csv": "每月收益统计.csv",
    "monthly_returns_xlsx": "每月收益统计.xlsx",
    "equity_chart": "收益曲线.png",
    "drawdown_chart": "回撤曲线.png",
    "signal_chart": "B点收益对比.png",
    "sensitivity_chart": "参数敏感性热力图.png",
    "monthly_chart": "每月收益柱状图.png",
}


FIELD_NAME_MAP = {
    "trade_date": "交易日期",
    "date": "日期",
    "month": "月份",
    "code": "股票代码",
    "name": "股票名称",
    "open": "开盘价",
    "high": "最高价",
    "low": "最低价",
    "close": "收盘价",
    "pre_close": "昨收价",
    "volume": "成交量",
    "amount": "成交额",
    "pct_chg": "涨跌幅",
    "ma5": "5日均线",
    "ma10": "10日均线",
    "ma20": "20日均线",
    "ma60": "60日均线",
    "amount_ma20": "20日平均成交额",
    "volume_ma5": "5日平均成交量",
    "volume_ma20": "20日平均成交量",
    "ret_20": "20日涨幅",
    "ret_60": "60日涨幅",
    "high_20": "20日最高价",
    "high_20_prev": "前20日高点",
    "high_60": "60日最高价",
    "atr20": "20日ATR",
    "volatility_20": "20日波动率",
    "signal": "信号",
    "buy_signal": "买入信号",
    "b_point_signal": "B点信号",
    "sell_signal": "卖出信号",
    "buy_date": "买入日期",
    "sell_date": "卖出日期",
    "buy_price": "买入价格",
    "sell_price": "卖出价格",
    "shares": "股数",
    "holding_days": "持仓天数",
    "pnl": "盈亏金额",
    "pnl_pct": "盈亏比例",
    "cash": "现金",
    "market_value": "持仓市值",
    "total_asset": "总资产",
    "daily_return": "单日收益率",
    "drawdown": "当前回撤",
    "max_drawdown": "最大回撤",
    "total_return": "总收益率",
    "annual_return": "年化收益率",
    "win_rate": "胜率",
    "profit_factor": "盈利因子",
    "profit_loss_ratio": "盈亏比",
    "total_trades": "交易次数",
    "trade_count": "交易次数",
    "avg_holding_days": "平均持仓天数",
    "max_profit": "单笔最大盈利",
    "max_loss": "单笔最大亏损",
    "max_trade_profit": "单笔最大盈利金额",
    "max_trade_loss": "单笔最大亏损金额",
    "max_trade_profit_pct": "单笔最大盈利",
    "max_trade_loss_pct": "单笔最大亏损",
    "buy_cost_per_share": "买入含费成本",
    "sell_commission": "卖出手续费",
    "stamp_tax": "印花税",
    "signal_type": "信号类型",
    "signal_priority": "信号优先级",
    "position_hint": "适合仓位",
    "easy_to_chase_high": "是否容易追高",
    "invalid_condition": "失效条件",
    "reason": "信号原因",
    "trend_or_startup_filter": "是否满足趋势过滤",
    "break_high_20_prev": "是否突破前20日高点",
    "amount_ratio": "成交额放大倍数",
    "volume_ratio": "成交量放大倍数",
    "close_strength": "收盘强度",
    "distance_to_ma20": "距离20日线幅度",
    "no_b_point_reason": "未触发B点原因",
    "monthly_return": "月收益率",
    "parameter_combo": "参数组合",
    "ma10_pullback_range": "ma10回踩范围",
    "ret_60_threshold": "ret_60阈值",
    "amount_ma20_threshold": "amount_ma20阈值",
    "stop_loss_rule": "止损规则",
    "return_drawdown_ratio": "收益回撤比",
}


BUY_SIGNAL_MAP = {
    "B0": "B0：主升启动放量突破",
    "B1": "B1：回踩10日线不破",
    "B2": "B2：平台放量突破",
    "B2_VCP": "B2增强：VCP缩量突破",
    "B3": "B3：分歧后放量反包",
}


SELL_SIGNAL_MAP = {
    "S1": "S1：有效跌破10日线",
    "S2": "S2：跌破20日线",
    "S3": "S3：高位放量长上影止盈",
    "STOP_LOSS": "止损卖出",
    "TAKE_PROFIT": "止盈卖出",
    "END": "回测结束清仓",
}


INDICATOR_EXPLANATIONS = {
    "ma5": "5日收盘价均线",
    "ma10": "10日收盘价均线",
    "ma20": "20日收盘价均线",
    "ma60": "60日收盘价均线",
    "amount_ma20": "最近20日平均成交额",
    "volume_ma20": "最近20日平均成交量",
    "ret_20": "最近20日涨幅",
    "ret_60": "最近60日涨幅",
    "atr20": "最近20日平均真实波幅",
    "volatility_20": "最近20日收益率波动率",
}


SIGNAL_COLUMNS = {
    "signal",
    "buy_signal",
    "b_point_signal",
    "sell_signal",
    "signal_type",
    "信号",
    "买入信号",
    "B点信号",
    "卖出信号",
    "信号类型",
}


def rename_columns_to_chinese(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with known user-facing columns renamed to Chinese."""
    return df.rename(columns=FIELD_NAME_MAP).copy()


def translate_signal_value(value: Any) -> Any:
    """Translate B/S signal codes into Chinese display text."""
    if not isinstance(value, str):
        return value
    text = value.strip()
    return BUY_SIGNAL_MAP.get(text, SELL_SIGNAL_MAP.get(text, value))


def translate_signal_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Translate values in known signal columns while preserving other values."""
    result = df.copy()
    for column in result.columns:
        if column in SIGNAL_COLUMNS or FIELD_NAME_MAP.get(column) in SIGNAL_COLUMNS:
            result[column] = result[column].map(translate_signal_value)
    return result


def prepare_chinese_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Translate signal values and Chinese column names before export."""
    return rename_columns_to_chinese(translate_signal_columns(df))


def export_chinese_csv(df: pd.DataFrame, path: Union[str, Path]) -> None:
    """Export a DataFrame as an Excel-friendly utf-8-sig CSV with Chinese columns."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    prepare_chinese_dataframe(df).to_csv(target, index=False, encoding="utf-8-sig")


def export_chinese_excel(df: pd.DataFrame, path: Union[str, Path]) -> None:
    """Export a DataFrame as XLSX with Chinese columns using openpyxl."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    prepare_chinese_dataframe(df).to_excel(target, index=False, engine="openpyxl")


def make_chinese_summary(summary: dict[str, Any]) -> dict[str, Any]:
    """Convert internal summary metrics into a compact Chinese JSON summary."""
    return {
        "初始资金": _round_number(summary.get("initial_cash")),
        "最终资产": _round_number(summary.get("final_asset")),
        "总收益率": format_percent(summary.get("total_return")),
        "年化收益率": format_percent(summary.get("annual_return")),
        "最大回撤": format_percent(summary.get("max_drawdown")),
        "胜率": format_percent(summary.get("win_rate")),
        "盈利因子": _round_number(summary.get("profit_factor", summary.get("profit_loss_ratio"))),
        "交易次数": summary.get("trade_count", summary.get("total_trades")),
        "平均持仓天数": _round_number(summary.get("avg_holding_days")),
        "单笔最大盈利": format_percent(summary.get("max_trade_profit_pct")),
        "单笔最大亏损": format_percent(summary.get("max_trade_loss_pct")),
    }


def format_percent(value: Any, digits: int = 2) -> Optional[str]:
    """Format a decimal ratio as a percentage string for Chinese reports."""
    if value is None or pd.isna(value):
        return None
    return f"{float(value) * 100:.{digits}f}%"


def configure_chinese_matplotlib() -> None:
    """Configure matplotlib with common Chinese font fallbacks."""
    import matplotlib.pyplot as plt

    plt.rcParams["font.sans-serif"] = [
        "Microsoft YaHei",
        "SimHei",
        "Noto Sans CJK SC",
        "Arial Unicode MS",
        "DejaVu Sans",
    ]
    plt.rcParams["axes.unicode_minus"] = False


def _round_number(value: Any, digits: int = 4) -> Any:
    """Round numeric summary values while leaving None and strings untouched."""
    if value is None or pd.isna(value):
        return None
    if isinstance(value, (int,)):
        return value
    if isinstance(value, float):
        return round(value, digits)
    return value
