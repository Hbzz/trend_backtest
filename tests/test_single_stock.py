import pandas as pd

from src.config import BacktestConfig
from src.single_stock import load_single_stock_data, run_single_stock_analysis


def _single_stock_rows():
    rows = []
    closes = [10 + i * 0.1 for i in range(64)] + [17.0, 17.2, 12.0, 11.8, 11.6, 12.0]
    for i, close in enumerate(closes):
        rows.append(
            {
                "交易日期": (pd.Timestamp("2024-01-01") + pd.Timedelta(days=i)).strftime("%Y-%m-%d"),
                "股票代码": "000001",
                "股票名称": "测试股票",
                "开盘价": close - 0.05,
                "最高价": close + 0.1,
                "最低价": close - 0.2,
                "收盘价": close,
                "昨收价": closes[i - 1] if i > 0 else close,
                "成交量": 2200 if i == 64 else 1000,
                "成交额": 1_000_000_000,
                "涨跌幅": 0.01,
            }
        )
    return pd.DataFrame(rows)


def test_load_single_stock_data_detects_name_from_local_csv(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    _single_stock_rows().to_csv(data_dir / "000001.csv", index=False, encoding="utf-8-sig")

    data, name = load_single_stock_data("000001", None, data_dir=data_dir)

    assert name == "测试股票"
    assert data.iloc[0]["code"] == "000001"
    assert {"trade_date", "open", "close", "amount"}.issubset(data.columns)


def test_run_single_stock_analysis_exports_core_files(tmp_path):
    data_dir = tmp_path / "data"
    output_root = tmp_path / "outputs"
    data_dir.mkdir()
    _single_stock_rows().to_csv(data_dir / "000001.csv", index=False, encoding="utf-8-sig")
    config = BacktestConfig(
        initial_cash=200_000,
        max_position_pct=1.0,
        max_holdings=1,
        min_amount_ma20=0,
        sell_mode="full",
        start_date="2024-01-01",
        end_date="2024-03-20",
    )

    result = run_single_stock_analysis(
        code="000001",
        name=None,
        start="2024-01-01",
        end="2024-03-20",
        data_dir=data_dir,
        output_root=output_root,
        config=config,
        debug_date="2024-03-05",
    )

    assert result.name == "测试股票"
    assert not result.trades.empty
    assert (result.output_dir / "测试股票_策略总览.xlsx").exists()
    assert (result.output_dir / "测试股票_交易明细.xlsx").exists()
    assert (result.output_dir / "测试股票_B点统计.xlsx").exists()
    assert (result.output_dir / "测试股票_当前状态.xlsx").exists()
    assert (result.output_dir / "测试股票_历史信号明细.xlsx").exists()
    assert (result.output_dir / "测试股票_指定日期信号诊断.xlsx").exists()
    assert (result.output_dir / "测试股票_BS点图.png").exists()
    assert not result.debug_diagnostics.empty

    current_status = pd.read_excel(result.output_dir / "测试股票_当前状态.xlsx")
    historical_signals = pd.read_excel(result.output_dir / "测试股票_历史信号明细.xlsx")
    for column in ["明日观察价", "明日不追价", "明日止损价", "明日确认买入条件", "明日放弃条件", "建议买入方式", "计划仓位说明"]:
        assert column in current_status.columns
        assert column in historical_signals.columns
    assert historical_signals["明日确认买入条件"].astype(str).str.contains("小仓试").any()
