import pandas as pd

from src.config import BacktestConfig
from src.signals import add_signal_columns, get_buy_signal, s3_take_profit_signal


def _base_signal_frame():
    rows = []
    for i in range(70):
        ma20 = 10 + i * 0.1
        ma10 = ma20 + 1
        ma5 = ma10 + 1
        close = ma5 + 0.5
        rows.append(
            {
                "trade_date": pd.Timestamp("2024-01-01") + pd.Timedelta(days=i),
                "code": "000001",
                "name": "样例",
                "open": close - 0.2,
                "high": close + 0.3,
                "low": close - 0.3,
                "close": close,
                "pre_close": close - 0.1,
                "volume": 1000,
                "amount": 1_000_000_000,
                "ma5": ma5,
                "ma10": ma10,
                "ma20": ma20,
                "ma60": ma20 - 1,
                "amount_ma20": 1_000_000_000,
                "volume_ma5": 1000,
                "volume_ma20": 1000,
                "pct_chg": 0.01,
                "ret_20": 0.2,
                "ret_60": 0.3,
                "high_20": close + 1,
                "high_60": close + 1,
                "high_20_prev": close + 1,
                "atr20": 1.0,
                "volatility_20": 0.02,
            }
        )
    return pd.DataFrame(rows)


def test_b1_pullback_signal():
    data = _base_signal_frame()
    idx = data.index[-1]
    data.loc[idx, "low"] = data.loc[idx, "ma10"] * 1.01
    data.loc[idx, "close"] = data.loc[idx, "ma10"] * 1.02
    data.loc[idx, "open"] = data.loc[idx, "close"] - 0.1
    data.loc[idx, "high_20_prev"] = data.loc[idx, "close"] + 5

    result = add_signal_columns(data, BacktestConfig(min_amount_ma20=0))

    assert bool(result.loc[result.index[-1], "buy_b1"])
    assert result.loc[result.index[-1], "b_point_signal"] == "B1"
    assert result.loc[result.index[-1], "buy_signal"] == ""
    assert result.loc[result.index[-1], "signal_priority"] == "优先观察信号"


def test_b2_platform_breakout_signal():
    data = _base_signal_frame()
    idx = data.index[-1]
    data.loc[idx, "high_20_prev"] = 20
    data.loc[idx, "close"] = 21
    data.loc[idx, "open"] = 20.5
    data.loc[idx, "high"] = 21.2
    data.loc[idx, "low"] = 20.3
    data.loc[idx, "volume"] = 2000

    result = add_signal_columns(data, BacktestConfig(min_amount_ma20=0))

    assert bool(result.loc[result.index[-1], "buy_b2"])
    assert result.loc[result.index[-1], "buy_signal"] == "B2"
    assert result.loc[result.index[-1], "signal_priority"] == "激进信号"


def test_b0_startup_breakout_signal():
    data = _base_signal_frame()
    idx = data.index[-1]
    data.loc[idx, "ma20"] = 20.0
    data.loc[idx, "ma10"] = 19.8
    data.loc[idx, "ma5"] = 20.2
    data.loc[idx - 5, "ma20"] = 20.1
    data.loc[idx, "high_20_prev"] = 20.0
    data.loc[idx, "open"] = 20.2
    data.loc[idx, "low"] = 20.0
    data.loc[idx, "high"] = 22.0
    data.loc[idx, "close"] = 21.5
    data.loc[idx, "pre_close"] = 20.0
    data.loc[idx, "pct_chg"] = 0.075
    data.loc[idx, "amount"] = 1_800_000_000
    data.loc[idx, "amount_ma20"] = 1_000_000_000
    data.loc[idx, "volume"] = 1800
    data.loc[idx, "volume_ma20"] = 1000
    data.loc[idx - 1, "close"] = 20.0
    data.loc[idx - 6, "close"] = 19.0

    result = add_signal_columns(data, BacktestConfig(min_amount_ma20=0))
    latest = result.loc[result.index[-1]]

    assert bool(latest["buy_b0"])
    assert latest["b_point_signal"] == "B0"
    assert latest["signal_priority"] == "主升启动观察信号"
    assert latest["buy_signal"] == ""
    assert get_buy_signal(latest, BacktestConfig(min_amount_ma20=0)) is None


def test_b2_vcp_contraction_breakout_signal():
    data = _base_signal_frame()
    idx = data.index[-1]

    # Create two pullbacks inside the prior 20 days: the second is shallower and lower-volume.
    first = [idx - 18, idx - 17, idx - 16]
    second = [idx - 9, idx - 8]
    data.loc[first, "close"] = [21.0, 19.8, 19.2]
    data.loc[first, "low"] = [20.7, 19.5, 19.0]
    data.loc[first, "high"] = [21.2, 20.2, 19.8]
    data.loc[first, "volume"] = [1500, 1400, 1300]
    data.loc[first, "pct_chg"] = [-0.02, -0.04, -0.03]
    data.loc[second, "close"] = [21.0, 20.4]
    data.loc[second, "low"] = [20.8, 20.1]
    data.loc[second, "high"] = [21.2, 20.9]
    data.loc[second, "volume"] = [900, 850]
    data.loc[second, "pct_chg"] = [-0.01, -0.015]

    data.loc[idx, "high_20_prev"] = 22.0
    data.loc[idx, "close"] = 23.0
    data.loc[idx, "open"] = 22.2
    data.loc[idx, "high"] = 23.2
    data.loc[idx, "volume"] = 1800

    result = add_signal_columns(data, BacktestConfig(min_amount_ma20=0))

    assert bool(result.loc[result.index[-1], "buy_b2_vcp"])
    assert result.loc[result.index[-1], "b_point_signal"] == "B2_VCP"
    assert result.loc[result.index[-1], "buy_signal"] == "B2_VCP"
    assert result.loc[result.index[-1], "signal_priority"] == "主推荐信号"


def test_b3_reversal_signal():
    data = _base_signal_frame()
    prev_idx = data.index[-2]
    idx = data.index[-1]
    data.loc[prev_idx, "open"] = 20
    data.loc[prev_idx, "close"] = 19
    data.loc[prev_idx, "high"] = 19.5
    data.loc[prev_idx, "pct_chg"] = -0.04
    data.loc[idx, "low"] = data.loc[idx, "ma10"] * 1.5
    data.loc[idx, "high_20_prev"] = 25
    data.loc[idx, "close"] = 20.2
    data.loc[idx, "open"] = 19.8
    data.loc[idx, "volume"] = 1500

    result = add_signal_columns(data, BacktestConfig(min_amount_ma20=0))

    assert bool(result.loc[result.index[-1], "buy_b3"])
    assert result.loc[result.index[-1], "buy_signal"] == "B3"


def test_s1_effective_break_ma10_signal():
    data = _base_signal_frame()
    prev_idx = data.index[-2]
    idx = data.index[-1]
    data.loc[prev_idx, "close"] = data.loc[prev_idx, "ma10"] - 0.2
    data.loc[idx, "close"] = data.loc[idx, "ma10"] - 0.2

    result = add_signal_columns(data, BacktestConfig(min_amount_ma20=0))

    assert bool(result.loc[result.index[-1], "sell_s1"])


def test_s2_break_ma20_signal():
    data = _base_signal_frame()
    idx = data.index[-1]
    data.loc[idx, "close"] = data.loc[idx, "ma20"] - 0.1

    result = add_signal_columns(data, BacktestConfig(min_amount_ma20=0))

    assert bool(result.loc[result.index[-1], "sell_s2"])
    assert result.loc[result.index[-1], "sell_signal"] == "S2"


def test_s3_take_profit_signal_uses_position_cost():
    row = pd.Series({"close": 12.0, "high": 12.8, "volume": 2000, "volume_ma20": 1000})

    assert s3_take_profit_signal(row, cost_price=10.0, config=BacktestConfig())
    assert not s3_take_profit_signal(row, cost_price=11.5, config=BacktestConfig())
