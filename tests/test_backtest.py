import pandas as pd

from src.backtest import run_backtest
from src.config import BacktestConfig


def _make_backtest_frame():
    rows = []
    closes = [10 + i * 0.1 for i in range(64)] + [17.0, 17.2, 12.0, 11.8, 11.6]
    for i, close in enumerate(closes):
        volume = 1000
        if i == 64:
            volume = 2200
        rows.append(
            {
                "trade_date": pd.Timestamp("2024-01-01") + pd.Timedelta(days=i),
                "code": "000001",
                "name": "样例",
                "open": close - 0.05,
                "high": close + 0.1,
                "low": close - 0.2,
                "close": close,
                "pre_close": closes[i - 1] if i > 0 else close,
                "volume": volume,
                "amount": 1_000_000_000,
            }
        )
    return pd.DataFrame(rows)


def test_simple_backtest_creates_trade_and_equity_curve():
    config = BacktestConfig(
        initial_cash=200_000,
        max_position_pct=0.25,
        max_holdings=3,
        min_amount_ma20=0,
        start_date="2024-01-01",
        end_date="2024-03-20",
        sell_mode="full",
    )

    result = run_backtest(_make_backtest_frame(), config)

    assert not result.equity_curve.empty
    assert not result.trades.empty
    trade = result.trades.iloc[0]
    assert trade["buy_signal"] == "B2"
    assert trade["sell_signal"] == "S2"
    assert trade["sell_date"] > trade["buy_date"]
    assert result.equity_curve.iloc[-1]["total_asset"] != config.initial_cash
