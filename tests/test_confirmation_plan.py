import pandas as pd

from src.config import BacktestConfig
from src.confirmation_plan import build_next_day_confirmation_plan
from src.report import generate_report


def test_b1_confirmation_plan_prices_and_text():
    row = pd.Series({"ma10": 10.0, "close": 10.5, "low": 9.9})

    plan = build_next_day_confirmation_plan(row, "B1")

    assert "10日线10.00" in plan["明日观察价"]
    assert plan["明日止损价"] == "9.80"
    assert "高开超过5%" in plan["明日不追价"]
    assert "15-30分钟" in plan["建议买入方式"]


def test_b2_confirmation_plan_uses_platform_upper():
    row = pd.Series({"high_20_prev": 20.0, "close": 21.0})

    plan = build_next_day_confirmation_plan(row, "B2")

    assert "20.00" in plan["明日观察价"]
    assert plan["明日止损价"] == "19.60"
    assert "回踩平台上沿" in plan["建议买入方式"]


def test_b0_confirmation_plan_uses_previous_high_and_lower_stop():
    row = pd.Series({"high_20_prev": 20.0, "low": 19.0, "close": 21.0})

    plan = build_next_day_confirmation_plan(row, "B0")

    assert "前20日高点/突破平台上沿20.00" in plan["明日观察价"]
    assert plan["明日止损价"] == "19.00"
    assert "不跌回前20日高点下方" in plan["明日确认买入条件"]
    assert "不超过计划仓位的30%" in plan["计划仓位说明"]


def test_b3_confirmation_plan_uses_entity_mid_and_ma5():
    row = pd.Series({"open": 10.0, "close": 12.0, "ma5": 10.5})

    plan = build_next_day_confirmation_plan(row, "B3")

    assert "阳线实体中位11.00" in plan["明日观察价"]
    assert plan["明日止损价"] == "11.00"
    assert "分时确认强于板块" in plan["建议买入方式"]


def test_b2_vcp_confirmation_plan_marks_manual_intraday_checks():
    row = pd.Series({"high_20_prev": 20.0, "close": 21.0})

    plan = build_next_day_confirmation_plan(row, "B2_VCP")

    assert "VCP突破" in plan["明日观察价"]
    assert plan["明日止损价"] == "19.60"
    assert "人工确认" in plan["是否站上分时均价线"]
    assert "40%-50%" in plan["计划仓位说明"]


def test_today_b_point_candidates_include_confirmation_plan(tmp_path):
    prepared = pd.DataFrame(
        [
            {
                "trade_date": pd.Timestamp("2024-03-05"),
                "code": "000001",
                "name": "测试股票",
                "close": 10.5,
                "low": 9.9,
                "pct_chg": 0.02,
                "amount_ma20": 1_000_000_000,
                "ret_20": 0.1,
                "ret_60": 0.3,
                "ma5": 10.4,
                "ma10": 10.0,
                "ma20": 9.5,
                "ma60": 8.0,
                "b_point_signal": "B1",
                "buy_signal": "",
                "high_20_prev": 11.0,
                "signal_priority": "优先观察信号",
                "position_hint": "第一笔不超过计划仓位的30%-40%。",
                "easy_to_chase_high": "否，核心是低吸观察，不追高。",
                "invalid_condition": "跌破10日线或跌破信号日低点。",
            }
        ]
    )
    equity = pd.DataFrame(
        [
            {
                "date": pd.Timestamp("2024-03-05"),
                "cash": 200000.0,
                "market_value": 0.0,
                "total_asset": 200000.0,
                "daily_return": 0.0,
                "drawdown": 0.0,
            }
        ]
    )
    config = BacktestConfig(output_dir=str(tmp_path))

    generate_report(pd.DataFrame(), equity, config, prepared_data=prepared, run_diagnostics=False)
    candidates = pd.read_excel(tmp_path / "reports" / "今日B点候选.xlsx")

    assert (tmp_path / "reports" / "今日B点候选.xlsx").exists()
    assert candidates.loc[0, "B点信号"] == "B1：回踩10日线不破"
    assert "明日确认买入条件" in candidates.columns
    assert "信号优先级" in candidates.columns
    assert "小仓试" in candidates.loc[0, "明日确认买入条件"]
