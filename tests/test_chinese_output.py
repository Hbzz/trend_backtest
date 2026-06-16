import json

import pandas as pd

from src.chinese_output import (
    export_chinese_csv,
    export_chinese_excel,
    make_chinese_summary,
    rename_columns_to_chinese,
    translate_signal_value,
)


def test_rename_columns_and_translate_signal_value():
    df = pd.DataFrame(
        {
            "trade_date": ["2024-01-01"],
            "code": ["000001"],
            "buy_signal": ["B2"],
            "sell_signal": ["S3"],
        }
    )

    renamed = rename_columns_to_chinese(df)

    assert "交易日期" in renamed.columns
    assert "股票代码" in renamed.columns
    assert translate_signal_value("B2") == "B2：平台放量突破"
    assert translate_signal_value("B2_VCP") == "B2增强：VCP缩量突破"
    assert translate_signal_value("S3") == "S3：高位放量长上影止盈"


def test_export_chinese_csv_and_excel(tmp_path):
    df = pd.DataFrame({"code": ["000001"], "buy_signal": ["B1"], "pnl_pct": [0.1]})
    csv_path = tmp_path / "交易明细.csv"
    xlsx_path = tmp_path / "交易明细.xlsx"

    export_chinese_csv(df, csv_path)
    export_chinese_excel(df, xlsx_path)
    loaded = pd.read_csv(csv_path, encoding="utf-8-sig")

    assert csv_path.exists()
    assert xlsx_path.exists()
    assert loaded.loc[0, "买入信号"] == "B1：回踩10日线不破"
    assert "盈亏比例" in loaded.columns


def test_make_chinese_summary_has_chinese_keys(tmp_path):
    summary = make_chinese_summary(
        {
            "initial_cash": 200000,
            "final_asset": 235000,
            "total_return": 0.175,
            "annual_return": 0.123,
            "max_drawdown": -0.082,
            "win_rate": 0.52,
            "profit_factor": 1.45,
            "trade_count": 58,
            "avg_holding_days": 12.6,
            "max_trade_profit_pct": 0.182,
            "max_trade_loss_pct": -0.065,
        }
    )
    json_path = tmp_path / "策略总览.json"

    json_path.write_text(json.dumps(summary, ensure_ascii=False), encoding="utf-8")

    assert summary["总收益率"] == "17.50%"
    assert summary["最大回撤"] == "-8.20%"
    assert summary["交易次数"] == 58
    assert "initial_cash" not in summary
