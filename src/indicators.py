"""Technical indicator calculations used by the strategy."""

from __future__ import annotations

import pandas as pd


def add_indicators(data: pd.DataFrame) -> pd.DataFrame:
    """Add moving averages, turnover averages, returns and volatility columns."""
    required = {"code", "trade_date", "open", "high", "low", "close", "pre_close", "volume", "amount"}
    missing = required - set(data.columns)
    if missing:
        raise ValueError(f"Missing required columns for indicators: {sorted(missing)}")

    pieces = []
    for _, group in data.groupby("code", sort=False):
        pieces.append(_add_group_indicators(group))
    return pd.concat(pieces, ignore_index=True).sort_values(["code", "trade_date"]).reset_index(drop=True)


def _add_group_indicators(group: pd.DataFrame) -> pd.DataFrame:
    """Calculate indicators for one stock sorted by trade date."""
    g = group.sort_values("trade_date").copy()

    for window in (5, 10, 20, 60):
        g[f"ma{window}"] = g["close"].rolling(window, min_periods=window).mean()

    g["amount_ma20"] = g["amount"].rolling(20, min_periods=20).mean()
    g["volume_ma5"] = g["volume"].rolling(5, min_periods=5).mean()
    g["volume_ma20"] = g["volume"].rolling(20, min_periods=20).mean()

    pre_close = g["pre_close"].replace(0, pd.NA)
    g["pct_chg"] = g["close"].div(pre_close).sub(1.0)
    g["pct_chg"] = g["pct_chg"].fillna(g["close"].pct_change())

    g["ret_20"] = g["close"].div(g["close"].shift(20)).sub(1.0)
    g["ret_60"] = g["close"].div(g["close"].shift(60)).sub(1.0)
    g["high_20"] = g["high"].rolling(20, min_periods=20).max()
    g["high_60"] = g["high"].rolling(60, min_periods=60).max()
    g["high_20_prev"] = g["high"].shift(1).rolling(20, min_periods=20).max()

    prev_close = g["close"].shift(1)
    true_range = pd.concat(
        [
            g["high"] - g["low"],
            (g["high"] - prev_close).abs(),
            (g["low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    g["atr20"] = true_range.rolling(20, min_periods=20).mean()
    g["volatility_20"] = g["close"].pct_change().rolling(20, min_periods=20).std()
    return g

