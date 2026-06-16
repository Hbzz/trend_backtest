import pandas as pd

from src.indicators import add_indicators


def test_add_indicators_calculates_moving_average_and_returns():
    close = list(range(1, 66))
    data = pd.DataFrame(
        {
            "trade_date": pd.date_range("2024-01-01", periods=len(close), freq="D"),
            "code": "000001",
            "name": "样例",
            "open": close,
            "high": [value + 1 for value in close],
            "low": [value - 1 for value in close],
            "close": close,
            "pre_close": [close[0]] + close[:-1],
            "volume": 1000,
            "amount": 1_000_000_000,
        }
    )

    result = add_indicators(data)

    assert result.loc[4, "ma5"] == 3
    assert result.loc[19, "amount_ma20"] == 1_000_000_000
    assert result.loc[60, "ret_60"] == 60
    assert result.loc[20, "high_20_prev"] == 21


def test_high_20_prev_excludes_current_day_high():
    close = list(range(1, 31))
    highs = [value + 1 for value in close]
    highs[20] = 999
    data = pd.DataFrame(
        {
            "trade_date": pd.date_range("2024-01-01", periods=len(close), freq="D"),
            "code": "000001",
            "name": "样例",
            "open": close,
            "high": highs,
            "low": [value - 1 for value in close],
            "close": close,
            "pre_close": [close[0]] + close[:-1],
            "volume": 1000,
            "amount": 1_000_000_000,
        }
    )

    result = add_indicators(data)

    assert result.loc[20, "high_20_prev"] == max(highs[:20])
    assert result.loc[20, "high_20_prev"] != result.loc[20, "high"]
