import pandas as pd

from src.config import BacktestConfig
from src.diagnostics import (
    build_strategy_diagnostics,
    calculate_monthly_returns,
    calculate_signal_diagnostics,
    run_parameter_sensitivity,
)


def _sample_trades():
    return pd.DataFrame(
        [
            {
                "code": "000001",
                "name": "sample",
                "buy_date": pd.Timestamp("2024-01-02"),
                "buy_price": 10.0,
                "buy_signal": "B1",
                "sell_date": pd.Timestamp("2024-01-07"),
                "sell_price": 11.0,
                "sell_signal": "S1",
                "shares": 1000,
                "pnl": 1000.0,
                "pnl_pct": 0.10,
                "holding_days": 5,
            },
            {
                "code": "000002",
                "name": "sample",
                "buy_date": pd.Timestamp("2024-01-10"),
                "buy_price": 10.0,
                "buy_signal": "B1",
                "sell_date": pd.Timestamp("2024-01-13"),
                "sell_price": 9.5,
                "sell_signal": "S2",
                "shares": 1000,
                "pnl": -500.0,
                "pnl_pct": -0.05,
                "holding_days": 3,
            },
            {
                "code": "000003",
                "name": "sample",
                "buy_date": pd.Timestamp("2024-02-01"),
                "buy_price": 10.0,
                "buy_signal": "B2",
                "sell_date": pd.Timestamp("2024-02-05"),
                "sell_price": 10.2,
                "sell_signal": "S3",
                "shares": 1000,
                "pnl": 200.0,
                "pnl_pct": 0.02,
                "holding_days": 4,
            },
        ]
    )


def _sample_equity():
    return pd.DataFrame(
        {
            "date": pd.to_datetime(["2024-01-31", "2024-02-29", "2024-03-31"]),
            "cash": [200000.0, 204000.0, 202000.0],
            "market_value": [0.0, 0.0, 0.0],
            "total_asset": [200000.0, 204000.0, 202000.0],
            "daily_return": [0.0, 0.02, -0.0098],
            "drawdown": [0.0, 0.0, -0.0098],
        }
    )


def _make_backtest_frame():
    rows = []
    closes = [10 + i * 0.1 for i in range(64)] + [17.0, 17.2, 12.0, 11.8, 11.6]
    for i, close in enumerate(closes):
        rows.append(
            {
                "trade_date": pd.Timestamp("2024-01-01") + pd.Timedelta(days=i),
                "code": "000001",
                "name": "sample",
                "open": close - 0.05,
                "high": close + 0.1,
                "low": close - 0.2,
                "close": close,
                "pre_close": closes[i - 1] if i > 0 else close,
                "volume": 2200 if i == 64 else 1000,
                "amount": 1_000_000_000,
            }
        )
    return pd.DataFrame(rows)


def test_signal_diagnostics_by_buy_signal():
    diagnostics = calculate_signal_diagnostics(_sample_trades())
    b1 = diagnostics[diagnostics["买入信号"] == "B1"].iloc[0]
    b3 = diagnostics[diagnostics["买入信号"] == "B3"].iloc[0]

    assert b1["交易次数"] == 2
    assert b1["胜率"] == 0.5
    assert round(b1["平均收益"], 4) == 0.025
    assert round(b1["中位数收益"], 4) == 0.025
    assert b1["平均持仓天数"] == 4
    assert round(b1["最大回撤"], 4) == -0.05
    assert b1["盈亏比"] == 2.0
    assert b3["交易次数"] == 0


def test_parameter_sensitivity_single_combination():
    config = BacktestConfig(min_amount_ma20=0, start_date="2024-01-01", end_date="2024-03-20")

    result = run_parameter_sensitivity(
        _make_backtest_frame(),
        config,
        ma10_buffers=(0.02,),
        ret_60_thresholds=(0.20,),
        amount_ma20_thresholds=(0,),
        stop_rules={"s1_full": {"sell_mode": "full", "stop_loss_rule": "s1_full"}},
    )

    assert len(result) == 1
    assert {"参数组合", "总收益", "最大回撤", "胜率", "交易次数", "收益回撤比"}.issubset(result.columns)
    assert result.iloc[0]["交易次数"] >= 1


def test_diagnostics_outputs_are_written(tmp_path):
    outputs = build_strategy_diagnostics(
        trades=_sample_trades(),
        equity_curve=_sample_equity(),
        output_dir=tmp_path,
        run_sensitivity=False,
    )

    assert not outputs["signal_diagnostics"].empty
    assert (tmp_path / "reports" / "B点统计.csv").exists()
    assert (tmp_path / "reports" / "参数敏感性分析.csv").exists()
    assert (tmp_path / "reports" / "每月收益统计.xlsx").exists()
    assert (tmp_path / "charts" / "B点收益对比.png").exists()
    assert (tmp_path / "charts" / "参数敏感性热力图.png").exists()
    assert (tmp_path / "charts" / "每月收益柱状图.png").exists()


def test_monthly_returns_from_equity_curve():
    monthly = calculate_monthly_returns(_sample_equity())

    assert monthly["month"].tolist() == ["2024-01", "2024-02", "2024-03"]
    assert round(monthly.loc[1, "monthly_return"], 4) == 0.02
