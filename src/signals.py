"""Daily B/S point signal definitions.

All signals in this module are confirmed with same-day market data only.
The backtest engine executes confirmed signals on the next trading day's open.
"""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd

from .config import BacktestConfig


BUY_SIGNAL_COLUMNS = {"B2_VCP": "buy_b2_vcp", "B2": "buy_b2", "B3": "buy_b3"}
B_POINT_SIGNAL_COLUMNS = {
    "B2_VCP": "buy_b2_vcp",
    "B0": "buy_b0",
    "B3": "buy_b3",
    "B1": "buy_b1",
    "B2": "buy_b2",
}


def add_signal_columns(data: pd.DataFrame, config: Optional[BacktestConfig] = None) -> pd.DataFrame:
    """Add trend, buy and sell signal columns to an indicator-enriched frame."""
    config = config or BacktestConfig()
    required = {
        "code",
        "trade_date",
        "open",
        "high",
        "low",
        "close",
        "ma5",
        "ma10",
        "ma20",
        "amount_ma20",
        "volume",
        "volume_ma20",
        "ret_60",
        "high_20_prev",
        "pct_chg",
    }
    missing = required - set(data.columns)
    if missing:
        raise ValueError(f"Missing required columns for signals: {sorted(missing)}")

    pieces = []
    for _, group in data.groupby("code", sort=False):
        pieces.append(_add_group_signals(group, config))
    return pd.concat(pieces, ignore_index=True).sort_values(["code", "trade_date"]).reset_index(drop=True)


def trend_filter(data: pd.DataFrame, config: Optional[BacktestConfig] = None) -> pd.Series:
    """Return the trend stock filter for each row."""
    config = config or BacktestConfig()
    return (
        (data["close"] > data["ma20"])
        & (data["ma5"] > data["ma10"])
        & (data["ma10"] > data["ma20"])
        & (data["ma20"] > data["ma20"].shift(config.ma20_slope_lag))
        & (data["ret_60"] > config.trend_ret_60_threshold)
        & (data["amount_ma20"] > config.min_amount_ma20)
    ).fillna(False)


def get_buy_signal(row: pd.Series, config: Optional[BacktestConfig] = None) -> Optional[str]:
    """Return the highest-priority buy signal name for one row, if any."""
    config = config or BacktestConfig()
    if row.get("b_point_signal") in {"B0", "B1"}:
        return None
    for signal_name in config.buy_signal_priority:
        column = BUY_SIGNAL_COLUMNS.get(signal_name)
        if column is None:
            continue
        if bool(row.get(column, False)):
            return signal_name
    return None


def s3_take_profit_signal(row: pd.Series, cost_price: float, config: Optional[BacktestConfig] = None) -> bool:
    """Check S3 using both row shape data and the current position cost."""
    config = config or BacktestConfig()
    close = float(row.get("close", np.nan))
    high = float(row.get("high", np.nan))
    volume = float(row.get("volume", np.nan))
    volume_ma20 = float(row.get("volume_ma20", np.nan))
    if cost_price <= 0 or close <= 0 or pd.isna(volume_ma20) or volume_ma20 <= 0:
        return False

    profit_ok = close / cost_price - 1.0 > config.s3_profit_threshold
    upper_shadow_ok = high / close - 1.0 > config.s3_upper_shadow_pct
    volume_ok = volume > volume_ma20 * config.s3_volume_multiplier
    return bool(profit_ok and upper_shadow_ok and volume_ok)


def _add_group_signals(group: pd.DataFrame, config: BacktestConfig) -> pd.DataFrame:
    """Calculate all signals for a single stock."""
    g = group.sort_values("trade_date").copy()
    g["trend_filter"] = trend_filter(g, config)
    g["startup_trend_filter"] = (
        (g["close"] > g["ma20"])
        & (g["ma10"] >= g["ma20"] * 0.98)
        & (g["ma20"] >= g["ma20"].shift(config.ma20_slope_lag) * 0.98)
    ).fillna(False)
    g["trend_or_startup_filter"] = (g["trend_filter"] | g["startup_trend_filter"]).fillna(False)

    g["break_high_20_prev"] = (g["close"] > g["high_20_prev"]).fillna(False)
    g["amount_ratio"] = g["amount"] / g["amount_ma20"]
    g["volume_ratio"] = g["volume"] / g["volume_ma20"]
    g["close_strength"] = _close_strength(g)
    g["distance_to_ma20"] = (g["close"] / g["ma20"] - 1.0).replace([np.inf, -np.inf], np.nan)
    g["prior_5day_runup"] = (g["close"].shift(1) / g["close"].shift(6) - 1.0).replace([np.inf, -np.inf], np.nan)
    g["one_price_abnormal"] = ((g["high"] <= g["low"]) | ((g["high"] - g["low"]) <= 0)).fillna(True)

    prev_close = g["close"].shift(1)
    prev_open = g["open"].shift(1)
    prev_high = g["high"].shift(1)
    prev_volume = g["volume"].shift(1)

    g["buy_b1"] = (
        g["trend_filter"]
        & (g["low"] <= g["ma10"] * config.b1_touch_ma10_buffer)
        & (g["close"] >= g["ma10"])
        & ((g["close"] > g["open"]) | (g["close"] > prev_close))
        & (g["volume"] <= g["volume_ma20"] * config.b1_volume_multiplier)
    ).fillna(False)

    g["buy_b2"] = (
        g["trend_or_startup_filter"]
        & g["break_high_20_prev"]
        & (
            (g["volume"] > g["volume_ma20"] * config.b2_volume_multiplier)
            | (g["amount"] > g["amount_ma20"] * config.b2_volume_multiplier)
        )
        & (g["close"] > g["open"])
        & (g["close_strength"] >= 0.6)
        & ~g["one_price_abnormal"]
    ).fillna(False)
    g["buy_b2_vcp"] = _vcp_breakout_signal(g, config)

    g["buy_b0"] = (
        (g["close"] > g["ma20"])
        & (g["ma10"] >= g["ma20"] * 0.98)
        & (g["ma20"] >= g["ma20"].shift(config.ma20_slope_lag) * 0.98)
        & g["break_high_20_prev"]
        & (
            (g["amount"] > g["amount_ma20"] * config.b0_breakout_multiplier)
            | (g["volume"] > g["volume_ma20"] * config.b0_breakout_multiplier)
        )
        & (g["pct_chg"] >= config.b0_min_pct_chg)
        & (g["close_strength"] >= 0.6)
        & (g["prior_5day_runup"].fillna(0) <= config.b0_max_prior_5day_runup)
        & (g["distance_to_ma20"] <= config.b0_max_distance_to_ma20)
        & ~g["one_price_abnormal"]
    ).fillna(False)

    prev_bearish_or_drop = (prev_close < prev_open) | (g["pct_chg"].shift(1) < -0.03)
    g["buy_b3"] = (
        g["trend_filter"]
        & prev_bearish_or_drop
        & (g["close"] > prev_high)
        & (g["volume"] > prev_volume)
        & (g["close"] > g["ma5"])
    ).fillna(False)

    below_ma10 = g["close"] < g["ma10"]
    g["sell_s1"] = (
        below_ma10
        & (below_ma10.shift(1, fill_value=False) | (g["volume"] > g["volume_ma20"] * config.s1_volume_break_multiplier))
    ).fillna(False)

    g["sell_s2"] = (g["close"] < g["ma20"]).fillna(False)
    g["sell_s3_base"] = (
        (g["high"] / g["close"] - 1.0 > config.s3_upper_shadow_pct)
        & (g["volume"] > g["volume_ma20"] * config.s3_volume_multiplier)
    ).fillna(False)

    g["b_point_signal"] = ""
    for signal_name, column in B_POINT_SIGNAL_COLUMNS.items():
        mask = g["b_point_signal"].eq("") & g[column]
        g.loc[mask, "b_point_signal"] = signal_name

    g["buy_signal"] = ""
    observation_only = g["b_point_signal"].isin(["B0", "B1"])
    for signal_name in config.buy_signal_priority:
        column = BUY_SIGNAL_COLUMNS.get(signal_name)
        if column is None:
            continue
        mask = g["buy_signal"].eq("") & g[column] & ~observation_only
        g.loc[mask, "buy_signal"] = signal_name

    g["signal_priority"] = g["b_point_signal"].map(_signal_priority).fillna("")
    g["position_hint"] = g["b_point_signal"].map(_position_hint).fillna("")
    g["easy_to_chase_high"] = g["b_point_signal"].map(_easy_to_chase_high).fillna("")
    g["invalid_condition"] = g["b_point_signal"].map(_invalid_condition).fillna("")
    g["no_b_point_reason"] = g.apply(_no_b_point_reason, axis=1)

    g["sell_signal"] = ""
    g.loc[g["sell_s1"], "sell_signal"] = "S1"
    g.loc[g["sell_s2"], "sell_signal"] = "S2"
    return g


def _vcp_breakout_signal(g: pd.DataFrame, config: BacktestConfig) -> pd.Series:
    """Detect a conservative VCP-style contraction breakout without future data."""
    signals = []
    for idx in range(len(g)):
        row = g.iloc[idx]
        breakout_ok = (
            bool(row.get("trend_or_startup_filter", False))
            and pd.notna(row.get("high_20_prev"))
            and bool(row.get("break_high_20_prev", False))
            and (
                row["volume"] > row["volume_ma20"] * config.vcp_breakout_volume_multiplier
                or row["amount"] > row["amount_ma20"] * config.vcp_breakout_volume_multiplier
            )
            and row["close"] > row["open"]
            and row.get("close_strength", 0) >= 0.6
            and not bool(row.get("one_price_abnormal", True))
        )
        if not breakout_ok or idx < config.vcp_lookback:
            signals.append(False)
            continue

        window = g.iloc[max(0, idx - config.vcp_lookback) : idx]
        pullbacks = _find_pullbacks(window)
        if len(pullbacks) < config.vcp_min_pullbacks:
            signals.append(False)
            continue
        recent = pullbacks[-config.vcp_min_pullbacks :]
        amplitudes = [item["amplitude"] for item in recent]
        volumes = [item["volume"] for item in recent]
        amplitudes_contract = all(later < earlier for earlier, later in zip(amplitudes, amplitudes[1:]))
        volumes_contract = all(later < earlier for earlier, later in zip(volumes, volumes[1:]))
        signals.append(bool(amplitudes_contract and volumes_contract))
    return pd.Series(signals, index=g.index).fillna(False)


def _find_pullbacks(window: pd.DataFrame) -> list[dict[str, float]]:
    """Find consecutive down-leg pullbacks in a lookback window."""
    pullbacks = []
    in_pullback = False
    start_idx = None
    previous_close = window["close"].shift(1)
    down_day = (window["close"] < previous_close) | (window["pct_chg"] < 0)

    for offset, is_down in enumerate(down_day.fillna(False).tolist()):
        if is_down and not in_pullback:
            in_pullback = True
            start_idx = offset
        elif not is_down and in_pullback:
            _append_pullback(pullbacks, window, start_idx, offset - 1)
            in_pullback = False
            start_idx = None
    if in_pullback and start_idx is not None:
        _append_pullback(pullbacks, window, start_idx, len(window) - 1)
    return pullbacks


def _append_pullback(pullbacks: list[dict[str, float]], window: pd.DataFrame, start_idx: int, end_idx: int) -> None:
    """Append one pullback leg's amplitude and average volume."""
    if start_idx is None or end_idx < start_idx:
        return
    peak_start = max(0, start_idx - 1)
    peak = float(window.iloc[peak_start : end_idx + 1]["high"].max())
    trough = float(window.iloc[start_idx : end_idx + 1]["low"].min())
    if peak <= 0:
        return
    pullbacks.append(
        {
            "amplitude": (peak - trough) / peak,
            "volume": float(window.iloc[start_idx : end_idx + 1]["volume"].mean()),
        }
    )


def _close_strength(g: pd.DataFrame) -> pd.Series:
    """Return close location inside the day's high-low range."""
    day_range = (g["high"] - g["low"]).replace(0, np.nan)
    return ((g["close"] - g["low"]) / day_range).replace([np.inf, -np.inf], np.nan)


def _no_b_point_reason(row: pd.Series) -> str:
    """Explain the first important reason why no B point fired."""
    if row.get("b_point_signal"):
        return ""
    if not bool(row.get("trend_or_startup_filter", False)):
        return "均线趋势不满足"
    if not bool(row.get("break_high_20_prev", False)):
        return "未突破前20日高点"
    if pd.isna(row.get("amount_ratio")) or row.get("amount_ratio", 0) < 1.5:
        if pd.isna(row.get("volume_ratio")) or row.get("volume_ratio", 0) < 1.5:
            return "成交额放大不足"
    if pd.isna(row.get("close_strength")) or row.get("close_strength", 0) < 0.6:
        return "收盘位置不够强"
    if pd.isna(row.get("pct_chg")) or row.get("pct_chg", 0) < 0.05:
        return "涨幅不足"
    if row.get("prior_5day_runup", 0) > 0.25:
        return "已连续加速，不属于启动买点"
    if row.get("distance_to_ma20", 0) > 0.25:
        return "距离20日线过远，追高风险"
    if bool(row.get("one_price_abnormal", False)):
        return "一字板或日内振幅异常"
    return "未满足B点组合条件"


def _signal_priority(signal: str) -> str:
    return {
        "B0": "主升启动观察信号",
        "B2_VCP": "主推荐信号",
        "B1": "优先观察信号",
        "B3": "优先观察信号",
        "B2": "激进信号",
    }.get(signal, "")


def _position_hint(signal: str) -> str:
    return {
        "B0": "B0属于启动突破信号，第一笔不超过计划仓位的30%。",
        "B2_VCP": "计划仓位的40%-50%，确认不跌回平台后分批。",
        "B1": "第一笔不超过计划仓位的30%-40%。",
        "B3": "第一笔不超过计划仓位的30%-40%。",
        "B2": "普通平台突破偏激进，第一笔不超过计划仓位的30%。",
    }.get(signal, "")


def _easy_to_chase_high(signal: str) -> str:
    return {
        "B0": "是，启动突破次日若高开过多容易追高。",
        "B2_VCP": "中等，仍需等回踩确认。",
        "B1": "否，核心是低吸观察，不追高。",
        "B3": "中等，容易情绪修复后冲高回落。",
        "B2": "是，普通突破次日容易追高。",
    }.get(signal, "")


def _invalid_condition(signal: str) -> str:
    return {
        "B0": "跌回前20日高点或平台内部，启动突破失败。",
        "B2_VCP": "跌回平台上沿或20日高点下方，且放量走弱。",
        "B1": "跌破10日线或跌破信号日低点。",
        "B3": "跌回反包阳线一半以下，或跌破5日线。",
        "B2": "跌回平台内，突破失败。",
    }.get(signal, "")
