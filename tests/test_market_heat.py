import pandas as pd

from src.market_heat import (
    MarketHeatConfig,
    ProxyApiProvider,
    build_market_heat_report,
    export_market_heat_report,
)


class FakeMarketDataClient:
    def fetch_boards(self, board_type: str) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {
                    "板块名称": "机器人",
                    "板块代码": "BK001",
                    "涨跌幅": 3.5,
                    "换手率": 4.0,
                    "上涨家数": 80,
                    "下跌家数": 20,
                    "领涨股票": "强势科技",
                    "领涨股票-涨跌幅": 10.0,
                },
                {
                    "板块名称": "低位冷门",
                    "板块代码": "BK002",
                    "涨跌幅": 0.5,
                    "换手率": 1.0,
                    "上涨家数": 20,
                    "下跌家数": 80,
                    "领涨股票": "冷门股份",
                    "领涨股票-涨跌幅": 2.0,
                },
            ]
        )

    def fetch_constituents(self, board_type: str, board_name: str) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {"代码": "1", "名称": "强势科技", "最新价": 10.0, "涨跌幅": 8.0, "成交额": 900_000_000, "换手率": 6.0},
                {"代码": "2", "名称": "趋势电子", "最新价": 12.0, "涨跌幅": 5.0, "成交额": 700_000_000, "换手率": 4.0},
                {"代码": "3", "名称": "小成交", "最新价": 8.0, "涨跌幅": 6.0, "成交额": 100_000_000, "换手率": 3.0},
            ]
        )


class FailingBoardClient:
    def fetch_boards(self, board_type: str) -> pd.DataFrame:
        raise RuntimeError("eastmoney board failed")

    def fetch_constituents(self, board_type: str, board_name: str) -> pd.DataFrame:
        raise RuntimeError("should not be called")

    def fetch_hot_rank(self) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {"当前排名": 1, "代码": "SZ000630", "股票名称": "铜陵有色", "最新价": 7.49, "涨跌幅": 5.49},
                {"当前排名": 2, "代码": "SH601958", "股票名称": "金钼股份", "最新价": 28.05, "涨跌幅": 9.91},
            ]
        )


class OneDayRiskClient:
    def fetch_boards(self, board_type: str) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {
                    "板块名称": "主线制造",
                    "板块代码": "BK101",
                    "涨跌幅": 2.5,
                    "换手率": 3.0,
                    "上涨家数": 70,
                    "下跌家数": 30,
                    "领涨股票": "趋势核心",
                    "领涨股票-涨跌幅": 6.0,
                },
                {
                    "板块名称": "独苗题材",
                    "板块代码": "BK102",
                    "涨跌幅": 4.0,
                    "换手率": 2.0,
                    "上涨家数": 10,
                    "下跌家数": 90,
                    "领涨股票": "情绪冲高",
                    "领涨股票-涨跌幅": 10.0,
                },
            ]
        )

    def fetch_constituents(self, board_type: str, board_name: str) -> pd.DataFrame:
        if board_name == "BK101":
            return pd.DataFrame(
                [
                    {"代码": "111", "名称": "趋势核心", "最新价": 20.0, "涨跌幅": 5.0, "成交额": 800_000_000, "换手率": 5.0},
                ]
            )
        return pd.DataFrame(
            [
                {"代码": "222", "名称": "情绪冲高", "最新价": 10.0, "涨跌幅": 10.0, "成交额": 800_000_000, "换手率": 20.0},
            ]
        )


class FakeProxyResponse:
    def json(self):
        return {
            "ret": 200,
            "ip": "1.2.3.4",
            "port": "8080",
            "user": "user name",
            "pwd": "pass@word",
        }

    def raise_for_status(self):
        return None


class FakeProxySession:
    def __init__(self):
        self.called_url = None
        self.called_timeout = None

    def get(self, url, timeout):
        self.called_url = url
        self.called_timeout = timeout
        return FakeProxyResponse()


def test_build_market_heat_report_generates_watchlist():
    config = MarketHeatConfig(
        board_types=("concept",),
        top_boards=1,
        top_stocks_per_board=2,
        max_watchlist_size=5,
        min_stock_amount=500_000_000,
    )

    report = build_market_heat_report(FakeMarketDataClient(), config)

    assert report["boards"].iloc[0]["板块名称"] == "机器人"
    assert report["watchlist"]["股票代码"].tolist() == ["000001", "000002"]
    assert "机器人" in report["watchlist"].iloc[0]["所属板块"]
    assert report["constituents"]["股票代码"].tolist() == ["000001", "000002"]
    assert "主线可信度分" in report["boards"].columns
    assert "趋势核心初筛分" in report["watchlist"].columns
    assert report["sentiment"].iloc[0]["市场情绪状态"] in {"主线较清晰", "局部有主线", "一日游风险偏高", "主线不清"}


def test_one_day_spike_is_ranked_below_mainline_trend_candidate():
    config = MarketHeatConfig(
        board_types=("concept",),
        top_boards=2,
        top_stocks_per_board=1,
        max_watchlist_size=5,
        min_stock_amount=0,
    )

    report = build_market_heat_report(OneDayRiskClient(), config)

    assert report["watchlist"].iloc[0]["股票代码"] == "000111"
    assert report["watchlist"].iloc[0]["候选类型"] in {"趋势核心候选", "趋势备选"}
    risk_row = report["watchlist"][report["watchlist"]["股票代码"] == "000222"].iloc[0]
    assert "谨慎" in risk_row["候选类型"]
    assert risk_row["一日游风险分"] > report["watchlist"].iloc[0]["一日游风险分"]


def test_build_market_heat_report_falls_back_to_hot_rank():
    config = MarketHeatConfig(board_types=("concept", "industry"), max_watchlist_size=5)

    report = build_market_heat_report(FailingBoardClient(), config)

    assert report["boards"].iloc[0]["板块类型"] == "热度榜兜底"
    assert report["watchlist"]["股票代码"].tolist() == ["000630", "601958"]
    assert "人气榜兜底" in report["watchlist"].iloc[0]["数据来源"]
    assert len(report["errors"]) == 2


def test_proxy_api_provider_parses_json_result():
    session = FakeProxySession()
    provider = ProxyApiProvider("https://proxy.example/api", session=session)

    proxies = provider.get_proxies()

    assert session.called_url == "https://proxy.example/api"
    assert proxies["http"] == "http://user%20name:pass%40word@1.2.3.4:8080"
    assert proxies["https"] == proxies["http"]


def test_export_market_heat_report_writes_chinese_files(tmp_path):
    config = MarketHeatConfig(board_types=("concept",), top_boards=1, top_stocks_per_board=1, min_stock_amount=0)
    report = build_market_heat_report(FakeMarketDataClient(), config)

    export_market_heat_report(report, tmp_path)

    assert (tmp_path / "市场情绪温度计.xlsx").exists()
    assert (tmp_path / "今日板块热度.xlsx").exists()
    assert (tmp_path / "热门板块成份股.csv").exists()
    assert (tmp_path / "今日自选池.xlsx").exists()
