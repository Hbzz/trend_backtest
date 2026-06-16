import pandas as pd

from src.config import BacktestConfig
from src.watchlist import analyze_watchlist, load_watchlist


def _single_stock_rows():
    rows = []
    closes = [10 + i * 0.1 for i in range(64)] + [17.0, 17.2, 12.0, 11.8, 11.6, 12.0]
    for i, close in enumerate(closes):
        rows.append(
            {
                "trade_date": (pd.Timestamp("2024-01-01") + pd.Timedelta(days=i)).strftime("%Y-%m-%d"),
                "code": "000001",
                "name": "测试股票",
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


def test_load_watchlist_normalizes_code_and_name(tmp_path):
    path = tmp_path / "watchlist.xlsx"
    pd.DataFrame({"代码": ["1"], "名称": ["测试股票"], "所属板块": ["机器人"]}).to_excel(path, index=False)

    result = load_watchlist(path)

    assert result.loc[0, "股票代码"] == "000001"
    assert result.loc[0, "股票名称"] == "测试股票"


def test_analyze_watchlist_uses_local_csv_and_exports_outputs(tmp_path):
    data_dir = tmp_path / "data"
    output_dir = tmp_path / "outputs"
    data_dir.mkdir()
    _single_stock_rows().to_csv(data_dir / "000001.csv", index=False, encoding="utf-8-sig")
    watchlist = pd.DataFrame(
        {
            "股票代码": ["000001"],
            "股票名称": ["测试股票"],
            "所属板块": ["机器人"],
            "关注原因": ["测试热板块"],
        }
    )
    config = BacktestConfig(min_amount_ma20=0, start_date="2024-01-01", end_date="2024-03-20", sell_mode="full")

    result = analyze_watchlist(
        watchlist=watchlist,
        data_dir=data_dir,
        output_dir=output_dir,
        start="2024-01-01",
        end="2024-03-20",
        config=config,
        allow_download=False,
    )

    assert len(result.summary) == 1
    assert result.errors.empty
    assert (output_dir / "自选池汇总.xlsx").exists()
    assert (output_dir / "今日B点候选.xlsx").exists()
    assert (output_dir / "今日S点预警.xlsx").exists()
