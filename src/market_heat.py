"""Market heat and watchlist generation helpers.

This module is an optional automation layer. It can call AkShare when invoked
by the user, but the backtest core remains local-CSV based and deterministic.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import time
from typing import Iterable, Optional, Protocol, Union
from urllib.parse import quote

import pandas as pd

from .chinese_output import export_chinese_csv, export_chinese_excel
from .utils import ensure_dir


BOARD_OUTPUT_FILES = {
    "sentiment": "市场情绪温度计",
    "boards": "今日板块热度",
    "constituents": "热门板块成份股",
    "watchlist": "今日自选池",
    "errors": "市场热度错误日志",
}


@dataclass
class MarketHeatConfig:
    """Parameters for generating a market heat driven watchlist."""

    board_types: tuple[str, ...] = ("concept", "industry")
    top_boards: int = 10
    top_stocks_per_board: int = 10
    max_watchlist_size: int = 80
    min_stock_amount: float = 500_000_000.0
    output_dir: str = "outputs/市场热度"
    exclude_st: bool = True
    data_source: str = "AkShare-东方财富"
    bypass_system_proxy: bool = True
    eastmoney_page_size: int = 50
    proxy_api_url: Optional[str] = None
    request_delay_seconds: float = 1.0

    def __post_init__(self) -> None:
        """Validate market heat parameters."""
        valid_types = {"concept", "industry"}
        invalid = set(self.board_types) - valid_types
        if invalid:
            raise ValueError(f"board_types only supports {sorted(valid_types)}, got {sorted(invalid)}")
        if self.top_boards <= 0:
            raise ValueError("top_boards must be positive")
        if self.top_stocks_per_board <= 0:
            raise ValueError("top_stocks_per_board must be positive")
        if self.max_watchlist_size <= 0:
            raise ValueError("max_watchlist_size must be positive")
        if self.min_stock_amount < 0:
            raise ValueError("min_stock_amount must be non-negative")
        if self.eastmoney_page_size <= 0:
            raise ValueError("eastmoney_page_size must be positive")
        if self.request_delay_seconds < 0:
            raise ValueError("request_delay_seconds must be non-negative")


class MarketDataClient(Protocol):
    """Small interface used by the market heat builder and tests."""

    def fetch_boards(self, board_type: str) -> pd.DataFrame:
        """Fetch concept or industry board quote data."""

    def fetch_constituents(self, board_type: str, board_name: str) -> pd.DataFrame:
        """Fetch constituent stocks for one board."""


class AkshareMarketDataClient:
    """AkShare-backed market data client used by run_market_heat.py."""

    def __init__(
        self,
        bypass_system_proxy: bool = True,
        page_size: int = 50,
        proxy_api_url: Optional[str] = None,
        request_delay_seconds: float = 1.0,
    ) -> None:
        """Import AkShare lazily so tests do not require network access."""
        try:
            import akshare as ak
        except ImportError as exc:
            raise RuntimeError("未安装 akshare，无法生成市场热度自选池") from exc
        self.ak = ak
        self.bypass_system_proxy = bypass_system_proxy
        self.page_size = page_size
        self.proxy_provider = ProxyApiProvider(proxy_api_url) if proxy_api_url else None
        self.request_delay_seconds = request_delay_seconds

    def fetch_boards(self, board_type: str) -> pd.DataFrame:
        """Fetch concept or industry board quote data from Eastmoney via AkShare."""
        with eastmoney_request_context(
            self.bypass_system_proxy,
            self.page_size,
            proxy_provider=self.proxy_provider,
            request_delay_seconds=self.request_delay_seconds,
        ):
            if board_type == "concept":
                return self.ak.stock_board_concept_name_em()
            if board_type == "industry":
                return self.ak.stock_board_industry_name_em()
        raise ValueError(f"Unsupported board_type: {board_type}")

    def fetch_constituents(self, board_type: str, board_name: str) -> pd.DataFrame:
        """Fetch board constituents from Eastmoney via AkShare."""
        with eastmoney_request_context(
            self.bypass_system_proxy,
            self.page_size,
            proxy_provider=self.proxy_provider,
            request_delay_seconds=self.request_delay_seconds,
        ):
            if board_type == "concept":
                return self.ak.stock_board_concept_cons_em(symbol=board_name)
            if board_type == "industry":
                return self.ak.stock_board_industry_cons_em(symbol=board_name)
        raise ValueError(f"Unsupported board_type: {board_type}")

    def fetch_hot_rank(self) -> pd.DataFrame:
        """Fetch Eastmoney stock hot rank as a fallback watchlist source."""
        with eastmoney_request_context(
            self.bypass_system_proxy,
            self.page_size,
            proxy_provider=self.proxy_provider,
            request_delay_seconds=self.request_delay_seconds,
        ):
            return self.ak.stock_hot_rank_em()


class ProxyApiProvider:
    """Fetch one HTTP proxy from a proxy API URL."""

    def __init__(self, api_url: str, timeout: int = 10, session: object = None) -> None:
        """Store proxy API settings without logging credentials."""
        self.api_url = api_url
        self.timeout = timeout
        if session is None:
            import requests

            session = requests.Session()
            session.trust_env = False
        self.session = session

    def get_proxies(self) -> dict[str, str]:
        """Return requests-compatible proxies fetched from the API."""
        response = self.session.get(self.api_url, timeout=self.timeout)
        if hasattr(response, "raise_for_status"):
            response.raise_for_status()
        payload = _response_json_or_text(response)
        proxy_url = _proxy_url_from_payload(payload)
        return {"http": proxy_url, "https": proxy_url}


def build_market_heat_report(
    client: Optional[MarketDataClient] = None,
    config: Optional[MarketHeatConfig] = None,
) -> dict[str, pd.DataFrame]:
    """Build board heat, constituent and watchlist tables."""
    config = config or MarketHeatConfig()
    client = client or AkshareMarketDataClient(
        bypass_system_proxy=config.bypass_system_proxy,
        page_size=config.eastmoney_page_size,
        proxy_api_url=config.proxy_api_url,
        request_delay_seconds=config.request_delay_seconds,
    )

    board_frames = []
    constituent_frames = []
    errors = []
    for board_type in config.board_types:
        try:
            raw_boards = client.fetch_boards(board_type)
            boards = normalize_board_quotes(raw_boards, board_type, config)
            board_frames.append(boards)
        except Exception as exc:
            errors.append({"板块类型": board_type, "板块名称": "", "错误": str(exc)})
            continue

        for _, board in boards.head(config.top_boards).iterrows():
            board_name = str(board["板块名称"])
            board_symbol = str(board.get("板块代码") or board_name)
            try:
                raw_constituents = client.fetch_constituents(board_type, board_symbol)
                constituents = normalize_constituents(raw_constituents, board, config)
                constituent_frames.append(constituents)
            except Exception as exc:
                errors.append({"板块类型": _board_type_label(board_type), "板块名称": board_name, "错误": str(exc)})

    boards_out = _concat_or_empty(board_frames, _board_columns())
    constituents_out = _concat_or_empty(constituent_frames, _constituent_columns())
    if boards_out.empty and constituents_out.empty and hasattr(client, "fetch_hot_rank"):
        try:
            hot_rank = getattr(client, "fetch_hot_rank")()
            boards_out, constituents_out = normalize_hot_rank_fallback(hot_rank, config)
        except Exception as exc:
            errors.append({"板块类型": "热度榜兜底", "板块名称": "东方财富股票人气榜", "错误": str(exc)})
    watchlist = build_watchlist_from_constituents(constituents_out, config)
    sentiment = build_market_sentiment_summary(boards_out, constituents_out, watchlist)
    return {
        "sentiment": sentiment,
        "boards": boards_out,
        "constituents": constituents_out,
        "watchlist": watchlist,
        "errors": pd.DataFrame(errors, columns=["板块类型", "板块名称", "错误"]),
    }


def normalize_board_quotes(raw: pd.DataFrame, board_type: str, config: MarketHeatConfig) -> pd.DataFrame:
    """Normalize AkShare board quote columns into a stable Chinese table."""
    data = raw.copy()
    name_col = _pick_column(data, ["板块名称", "名称"])
    if name_col is None:
        raise ValueError("板块行情缺少板块名称字段")

    result = pd.DataFrame(
        {
            "板块类型": _board_type_label(board_type),
            "板块名称": data[name_col].astype(str).str.strip(),
            "板块代码": _series_or_default(data, ["板块代码", "代码"], ""),
            "板块涨跌幅": _numeric_series(data, ["涨跌幅"]),
            "板块换手率": _numeric_series(data, ["换手率"]),
            "上涨家数": _numeric_series(data, ["上涨家数"]),
            "下跌家数": _numeric_series(data, ["下跌家数"]),
            "领涨股票": _series_or_default(data, ["领涨股票", "领涨股"], ""),
            "领涨股涨跌幅": _numeric_series(data, ["领涨股票-涨跌幅", "领涨股涨跌幅", "领涨股票涨跌幅"]),
            "数据来源": config.data_source,
        }
    )
    result["上涨占比"] = _up_ratio(result["上涨家数"], result["下跌家数"])
    result["板块热度分"] = _board_heat_score(result)
    result["板块参与度分"] = _board_participation_score(result)
    result["主线可信度分"] = _board_mainline_score(result)
    result["一日游风险分"] = _board_one_day_risk_score(result)
    result["主线判断"] = result.apply(_board_mainline_label, axis=1)
    result = result.sort_values(["主线可信度分", "板块热度分", "板块涨跌幅"], ascending=False).reset_index(drop=True)
    result = result.drop_duplicates(subset=["板块代码", "板块名称"], keep="first").reset_index(drop=True)
    result["板块热度排名"] = result.index + 1
    return result[_board_columns()]


def normalize_constituents(raw: pd.DataFrame, board: pd.Series, config: MarketHeatConfig) -> pd.DataFrame:
    """Normalize one board constituent table and keep its strongest members."""
    data = raw.copy()
    code_col = _pick_column(data, ["代码", "股票代码", "code"])
    name_col = _pick_column(data, ["名称", "股票名称", "name"])
    if code_col is None or name_col is None:
        raise ValueError("成份股数据缺少代码或名称字段")

    result = pd.DataFrame(
        {
            "股票代码": data[code_col].map(_normalize_code),
            "股票名称": data[name_col].astype(str).str.strip(),
            "所属板块": str(board["板块名称"]),
            "板块类型": str(board["板块类型"]),
            "板块热度排名": board["板块热度排名"],
            "板块热度分": board["板块热度分"],
            "主线可信度分": board.get("主线可信度分", 0),
            "板块一日游风险分": board.get("一日游风险分", 50),
            "主线判断": board.get("主线判断", "观察板块"),
            "板块涨跌幅": board["板块涨跌幅"],
            "最新价": _numeric_series(data, ["最新价", "收盘价"]),
            "涨跌幅": _numeric_series(data, ["涨跌幅"]),
            "成交额": _numeric_series(data, ["成交额"]),
            "换手率": _numeric_series(data, ["换手率"]),
            "数据来源": config.data_source,
        }
    )
    if config.exclude_st:
        result = result[~result["股票名称"].str.upper().str.contains("ST", na=False)]
    if config.min_stock_amount > 0:
        result = result[result["成交额"].fillna(0) >= config.min_stock_amount]

    result["个股热度分"] = _stock_heat_score(result)
    result["流动性分"] = _stock_liquidity_score(result)
    result["个股强度分"] = _stock_strength_score(result)
    result["换手质量分"] = _stock_turnover_quality_score(result)
    result["主线共振分"] = result["主线可信度分"].fillna(0)
    result["一日游风险分"] = _stock_one_day_risk_score(result)
    result["趋势核心初筛分"] = _trend_core_score(result)
    result["候选类型"] = result.apply(_stock_candidate_label, axis=1)
    result["一日游风险提示"] = result.apply(_stock_risk_note, axis=1)
    result["入选原因"] = result.apply(_stock_reason, axis=1)
    result = result.sort_values(["趋势核心初筛分", "主线可信度分", "成交额"], ascending=False).head(config.top_stocks_per_board)
    return result[_constituent_columns()]


def normalize_hot_rank_fallback(raw: pd.DataFrame, config: MarketHeatConfig) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build board and constituent tables from Eastmoney hot rank fallback data."""
    data = raw.copy()
    code_col = _pick_column(data, ["代码", "股票代码", "code"])
    name_col = _pick_column(data, ["股票名称", "名称", "name"])
    rank_col = _pick_column(data, ["当前排名", "排名"])
    if code_col is None or name_col is None:
        raise ValueError("人气榜兜底数据缺少代码或股票名称字段")

    board = pd.DataFrame(
        [
            {
                "板块热度排名": 1,
                "板块类型": "热度榜兜底",
                "板块名称": "东方财富股票人气榜",
                "板块代码": "",
                "板块涨跌幅": pd.NA,
                "板块换手率": pd.NA,
                "上涨家数": pd.NA,
                "下跌家数": pd.NA,
                "上涨占比": pd.NA,
                "领涨股票": "",
                "领涨股涨跌幅": pd.NA,
                "板块热度分": 0.0,
                "板块参与度分": pd.NA,
                "主线可信度分": 0.0,
                "一日游风险分": 80.0,
                "主线判断": "人气榜兜底，需二次确认",
                "数据来源": f"{config.data_source}-人气榜兜底",
            }
        ],
        columns=_board_columns(),
    )
    rank = _numeric_series(data, [rank_col]) if rank_col else pd.Series(range(1, len(data) + 1), index=data.index)
    result = pd.DataFrame(
        {
            "股票代码": data[code_col].map(_normalize_code),
            "股票名称": data[name_col].astype(str).str.strip(),
            "所属板块": "东方财富股票人气榜",
            "板块类型": "热度榜兜底",
            "板块热度排名": 1,
            "板块热度分": 0.0,
            "主线可信度分": 0.0,
            "板块一日游风险分": 80.0,
            "主线判断": "人气榜兜底，需二次确认",
            "板块涨跌幅": pd.NA,
            "最新价": _numeric_series(data, ["最新价"]),
            "涨跌幅": _numeric_series(data, ["涨跌幅"]),
            "成交额": pd.NA,
            "换手率": pd.NA,
            "个股热度分": 1000.0 - rank.fillna(999),
            "流动性分": 0.0,
            "个股强度分": _numeric_series(data, ["涨跌幅"]).fillna(0).clip(lower=0, upper=8) * 4.0,
            "换手质量分": 0.0,
            "主线共振分": 0.0,
            "一日游风险分": 85.0,
            "趋势核心初筛分": 0.0,
            "候选类型": "人气兜底，需二次确认",
            "一日游风险提示": "仅来自人气榜兜底，没有板块广度和主线可信度验证。",
            "入选原因": rank.fillna(0).map(lambda value: f"板块接口失败时启用人气榜兜底；当前人气排名第{int(value)}"),
            "数据来源": f"{config.data_source}-人气榜兜底",
        }
    )
    if config.exclude_st:
        result = result[~result["股票名称"].str.upper().str.contains("ST", na=False)]
    result = result.sort_values("个股热度分", ascending=False).head(config.max_watchlist_size)
    return board, result[_constituent_columns()]


def build_watchlist_from_constituents(constituents: pd.DataFrame, config: MarketHeatConfig) -> pd.DataFrame:
    """Deduplicate constituent stocks into a watchlist sorted by heat."""
    if constituents.empty:
        return pd.DataFrame(columns=_watchlist_columns())

    rows = []
    for code, group in constituents.groupby("股票代码", sort=False):
        group = group.sort_values(["趋势核心初筛分", "主线可信度分", "个股热度分"], ascending=False)
        first = group.iloc[0]
        boards = "、".join(_unique_strings(group["所属板块"]))
        board_types = "、".join(_unique_strings(group["板块类型"]))
        board_count = len(_unique_strings(group["所属板块"]))
        trend_core_score = _safe_float(group["趋势核心初筛分"].max())
        mainline_score = _safe_float(group["主线可信度分"].max())
        risk_score = _safe_float(group["一日游风险分"].min(), default=60.0)
        resonance_bonus = min(max(board_count - 1, 0) * 4.0, 12.0)
        comprehensive_score = max(0.0, min(100.0, trend_core_score + resonance_bonus - max(risk_score - 65.0, 0) * 0.25))
        rows.append(
            {
                "股票代码": code,
                "股票名称": first["股票名称"],
                "所属板块": boards,
                "板块类型": board_types,
                "最高板块热度排名": int(group["板块热度排名"].min()),
                "板块热度分": _safe_float(group["板块热度分"].max()),
                "主线可信度分": mainline_score,
                "趋势核心初筛分": trend_core_score,
                "综合观察分": comprehensive_score,
                "一日游风险分": risk_score,
                "同属热点数量": board_count,
                "候选类型": _watchlist_candidate_label(comprehensive_score, risk_score, board_count),
                "一日游风险提示": first["一日游风险提示"],
                "个股热度分": _safe_float(group["个股热度分"].max()),
                "最新价": first["最新价"],
                "涨跌幅": first["涨跌幅"],
                "成交额": first["成交额"],
                "换手率": first["换手率"],
                "关注原因": (
                    f"来自热板块：{boards}；主线可信度{mainline_score:.1f}；"
                    f"趋势核心初筛{trend_core_score:.1f}；{first['入选原因']}"
                ),
                "数据来源": first["数据来源"],
            }
        )

    watchlist = pd.DataFrame(rows)
    watchlist = watchlist.sort_values(
        ["综合观察分", "主线可信度分", "趋势核心初筛分", "成交额"], ascending=False
    ).head(config.max_watchlist_size)
    watchlist = watchlist.reset_index(drop=True)
    watchlist["自选池排名"] = watchlist.index + 1
    return watchlist[_watchlist_columns()]


def build_market_sentiment_summary(
    boards: pd.DataFrame, constituents: pd.DataFrame, watchlist: pd.DataFrame
) -> pd.DataFrame:
    """Build a one-row market thermometer table for daily decision making."""
    columns = [
        "观察日期",
        "市场情绪状态",
        "操作建议",
        "主线候选板块数",
        "强势板块数",
        "高一日游风险板块数",
        "平均上涨占比",
        "平均主线可信度分",
        "自选池股票数",
        "趋势核心候选数",
    ]
    if boards.empty:
        return pd.DataFrame(
            [
                {
                    "观察日期": pd.Timestamp.today().strftime("%Y-%m-%d"),
                    "市场情绪状态": "数据不足",
                    "操作建议": "板块数据为空，不能据此选股。",
                    "主线候选板块数": 0,
                    "强势板块数": 0,
                    "高一日游风险板块数": 0,
                    "平均上涨占比": pd.NA,
                    "平均主线可信度分": pd.NA,
                    "自选池股票数": len(watchlist),
                    "趋势核心候选数": 0,
                }
            ],
            columns=columns,
        )

    mainline_count = int((boards["主线判断"] == "主线候选").sum())
    strong_count = int(boards["主线判断"].isin(["主线候选", "强势板块"]).sum())
    risk_count = int((boards["一日游风险分"].fillna(0) >= 65).sum())
    avg_up_ratio = _safe_float(boards["上涨占比"].mean())
    avg_mainline_score = _safe_float(boards["主线可信度分"].mean())
    core_count = int((watchlist.get("候选类型", pd.Series(dtype=str)).astype(str).str.contains("核心", na=False)).sum())
    status, advice = _market_sentiment_text(mainline_count, strong_count, risk_count, avg_up_ratio, avg_mainline_score)
    return pd.DataFrame(
        [
            {
                "观察日期": pd.Timestamp.today().strftime("%Y-%m-%d"),
                "市场情绪状态": status,
                "操作建议": advice,
                "主线候选板块数": mainline_count,
                "强势板块数": strong_count,
                "高一日游风险板块数": risk_count,
                "平均上涨占比": avg_up_ratio,
                "平均主线可信度分": avg_mainline_score,
                "自选池股票数": len(watchlist),
                "趋势核心候选数": core_count,
            }
        ],
        columns=columns,
    )


def export_market_heat_report(report: dict[str, pd.DataFrame], output_dir: Union[str, Path]) -> dict[str, Path]:
    """Export market heat report tables as CSV and XLSX."""
    target_dir = ensure_dir(output_dir)
    written: dict[str, Path] = {}
    for key, stem in BOARD_OUTPUT_FILES.items():
        frame = report.get(key, pd.DataFrame())
        csv_path = target_dir / f"{stem}.csv"
        xlsx_path = target_dir / f"{stem}.xlsx"
        if key != "errors" and frame.empty and _existing_excel_has_rows(xlsx_path):
            written[f"{key}_csv"] = csv_path
            written[f"{key}_xlsx"] = xlsx_path
            continue
        export_chinese_csv(frame, csv_path)
        export_chinese_excel(frame, xlsx_path)
        written[f"{key}_csv"] = csv_path
        written[f"{key}_xlsx"] = xlsx_path
    return written


@contextmanager
def eastmoney_request_context(
    bypass_system_proxy: bool = True,
    page_size: int = 50,
    proxy_provider: Optional[ProxyApiProvider] = None,
    request_delay_seconds: float = 1.0,
):
    """Patch requests.get for AkShare Eastmoney calls with stable headers.

    AkShare's Eastmoney functions call ``requests.get`` directly. On some
    Windows machines, requests picks up the system proxy automatically; when
    that local proxy refuses Eastmoney push2 traffic, AkShare raises
    ProxyError. This context keeps the change local to market-heat fetching.
    """
    import requests

    original_get = requests.get
    session = requests.Session()
    session.trust_env = not bypass_system_proxy
    default_headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/126.0 Safari/537.36"
        ),
        "Referer": "https://quote.eastmoney.com/",
        "Accept": "application/json,text/plain,*/*",
    }

    def patched_get(url, *args, **kwargs):
        headers = default_headers.copy()
        headers.update(kwargs.pop("headers", {}) or {})
        is_eastmoney = "eastmoney.com" in str(url)
        params = kwargs.get("params")
        if isinstance(params, dict) and "push2.eastmoney.com" in str(url):
            adjusted = params.copy()
            try:
                if int(adjusted.get("pz", 0)) > page_size:
                    adjusted["pz"] = page_size
            except (TypeError, ValueError):
                pass
            kwargs["params"] = adjusted
        last_exc = None
        for attempt in range(5):
            try:
                request_kwargs = kwargs.copy()
                if is_eastmoney and proxy_provider is not None:
                    request_kwargs["proxies"] = proxy_provider.get_proxies()
                if is_eastmoney and request_delay_seconds > 0:
                    time.sleep(request_delay_seconds)
                return session.get(url, *args, headers=headers, **request_kwargs)
            except Exception as exc:
                last_exc = exc
                params = kwargs.get("params")
                if isinstance(params, dict) and "push2.eastmoney.com" in str(url):
                    adjusted = params.copy()
                    try:
                        current_pz = int(adjusted.get("pz", page_size))
                        adjusted["pz"] = max(20, min(current_pz, page_size) // 2)
                        kwargs["params"] = adjusted
                    except (TypeError, ValueError):
                        pass
                if attempt < 4:
                    time.sleep(1.0 * (attempt + 1))
        raise last_exc

    requests.get = patched_get
    try:
        yield
    finally:
        requests.get = original_get
        session.close()


def _response_json_or_text(response: object) -> object:
    """Return JSON payload when available, otherwise response text."""
    try:
        return response.json()
    except Exception:
        return getattr(response, "text", "")


def _proxy_url_from_payload(payload: object) -> str:
    """Parse common proxy API responses into a proxy URL."""
    if isinstance(payload, list) and payload:
        payload = payload[0]
    if isinstance(payload, dict):
        if "data" in payload and payload["data"]:
            return _proxy_url_from_payload(payload["data"])
        ret = payload.get("ret")
        if ret is not None and str(ret) != "200":
            raise ValueError(f"代理提取失败: {payload.get('msg', ret)}")
        ip = payload.get("ip")
        port = payload.get("port")
        if not ip or not port:
            raise ValueError("代理提取结果缺少 ip 或 port")
        user = payload.get("user")
        pwd = payload.get("pwd")
        auth = f"{quote(str(user))}:{quote(str(pwd))}@" if user and pwd else ""
        return f"http://{auth}{ip}:{port}"

    text = str(payload).strip()
    if "://" in text:
        return text
    if ":" in text:
        return f"http://{text}"
    raise ValueError("无法解析代理提取结果")


def _existing_excel_has_rows(path: Path) -> bool:
    """Return True when a previous exported Excel table has user rows."""
    if not path.exists():
        return False
    try:
        return not pd.read_excel(path).empty
    except Exception:
        return False


def _board_heat_score(data: pd.DataFrame) -> pd.Series:
    """Score boards using trend strength, breadth and turnover."""
    return (
        data["板块涨跌幅"].fillna(0) * 2.0
        + data["上涨占比"].fillna(0) * 8.0
        + data["板块换手率"].fillna(0) * 0.3
        + data["领涨股涨跌幅"].fillna(0) * 0.5
    )


def _board_participation_score(data: pd.DataFrame) -> pd.Series:
    """Score whether a board is broadly rising instead of led by one stock."""
    return (data["上涨占比"].fillna(0) * 100.0).clip(lower=0, upper=100)


def _board_mainline_score(data: pd.DataFrame) -> pd.Series:
    """Score board quality as a mainline candidate, with breadth preferred."""
    pct = data["板块涨跌幅"].fillna(0)
    turnover = data["板块换手率"].fillna(0)
    up_ratio = data["上涨占比"].fillna(0)
    leader_pct = data["领涨股涨跌幅"].fillna(0)
    leader_gap = (leader_pct - pct).clip(lower=0)
    concentration_penalty = ((up_ratio < 0.45).astype(float) * leader_gap * 3.0).clip(upper=25)
    score = (
        pct.clip(lower=-3, upper=8) * 6.0
        + up_ratio.clip(lower=0, upper=1) * 45.0
        + turnover.clip(lower=0, upper=8) * 2.0
        + leader_pct.clip(lower=0, upper=10) * 1.2
        - concentration_penalty
    )
    return score.clip(lower=0, upper=100)


def _board_one_day_risk_score(data: pd.DataFrame) -> pd.Series:
    """Estimate one-day theme risk from poor breadth and leader concentration."""
    pct = data["板块涨跌幅"].fillna(0)
    up_ratio = data["上涨占比"].fillna(0)
    leader_pct = data["领涨股涨跌幅"].fillna(0)
    breadth_risk = (1.0 - up_ratio.clip(lower=0, upper=1)) * 35.0
    weak_breadth_penalty = ((up_ratio < 0.45).astype(float) * (0.45 - up_ratio).clip(lower=0) * 80.0)
    leader_concentration = (leader_pct - pct - 5.0).clip(lower=0) * 5.0
    overheat = (pct > 5.0).astype(float) * 10.0
    return (breadth_risk + weak_breadth_penalty + leader_concentration + overheat).clip(lower=0, upper=100)


def _board_mainline_label(row: pd.Series) -> str:
    """Translate board score and risk into a Chinese daily-use label."""
    score = _safe_float(row.get("主线可信度分"))
    risk = _safe_float(row.get("一日游风险分"), default=60.0)
    up_ratio = _safe_float(row.get("上涨占比"))
    if score >= 70 and up_ratio >= 0.55 and risk < 50:
        return "主线候选"
    if score >= 55 and risk < 60:
        return "强势板块"
    if risk >= 65:
        return "一日游风险高"
    if score >= 45:
        return "观察板块"
    return "暂不优先"


def _stock_heat_score(data: pd.DataFrame) -> pd.Series:
    """Score stocks inside hot boards."""
    amount_score = data["成交额"].fillna(0).clip(lower=0) / 100_000_000
    return data["涨跌幅"].fillna(0) * 1.5 + data["换手率"].fillna(0) * 0.3 + amount_score * 0.15


def _stock_liquidity_score(data: pd.DataFrame) -> pd.Series:
    """Score stock liquidity with enough turnover but no unlimited reward."""
    return (data["成交额"].fillna(0).clip(lower=0) / 100_000_000 * 3.0).clip(lower=0, upper=30)


def _stock_strength_score(data: pd.DataFrame) -> pd.Series:
    """Score same-day strength while capping very large moves."""
    return (data["涨跌幅"].fillna(0).clip(lower=0, upper=8) * 4.0).clip(lower=0, upper=32)


def _stock_turnover_quality_score(data: pd.DataFrame) -> pd.Series:
    """Prefer active but not overheated turnover."""
    turnover = data["换手率"].fillna(0)
    return (20.0 - (turnover - 8.0).abs() * 1.2).clip(lower=0, upper=20)


def _stock_one_day_risk_score(data: pd.DataFrame) -> pd.Series:
    """Estimate whether a candidate looks like an isolated one-day spike."""
    pct = data["涨跌幅"].fillna(0)
    turnover = data["换手率"].fillna(0)
    mainline = data["主线可信度分"].fillna(0)
    board_risk = data["板块一日游风险分"].fillna(60)
    amount = data["成交额"].fillna(0)
    risk = board_risk * 0.45
    isolated_jump = (pct >= 8) & ((mainline < 55) | (board_risk >= 55))
    risk += isolated_jump.astype(float) * 15.0
    risk += (pct >= 9.5).astype(float) * 10.0
    risk += (turnover >= 18).astype(float) * 15.0
    risk += (mainline < 45).astype(float) * 10.0
    risk += (amount < 500_000_000).astype(float) * 10.0
    return risk.clip(lower=0, upper=100)


def _trend_core_score(data: pd.DataFrame) -> pd.Series:
    """Combine mainline, liquidity and strength into a trend-core prefilter."""
    score = (
        data["主线共振分"].fillna(0) * 0.45
        + data["流动性分"].fillna(0) * 0.25
        + data["个股强度分"].fillna(0) * 0.20
        + data["换手质量分"].fillna(0) * 0.10
        - data["一日游风险分"].fillna(60) * 0.35
    )
    return score.clip(lower=0, upper=100)


def _stock_candidate_label(row: pd.Series) -> str:
    """Label constituent candidates for human review."""
    core = _safe_float(row.get("趋势核心初筛分"))
    risk = _safe_float(row.get("一日游风险分"), default=60.0)
    mainline = _safe_float(row.get("主线可信度分"))
    if core >= 45 and mainline >= 55 and risk < 55:
        return "趋势核心候选"
    if core >= 30 and risk < 65:
        return "趋势备选"
    if risk >= 65:
        return "短线过热谨慎"
    return "暂不优先"


def _stock_risk_note(row: pd.Series) -> str:
    """Explain why a stock may be a one-day risk."""
    notes = []
    if _safe_float(row.get("主线可信度分")) < 45:
        notes.append("所属板块主线可信度不足")
    if _safe_float(row.get("板块一日游风险分"), default=0) >= 65:
        notes.append("板块上涨广度不足或领涨股过度集中")
    if _safe_float(row.get("涨跌幅")) >= 8:
        notes.append("个股当日涨幅偏大")
    if _safe_float(row.get("换手率")) >= 18:
        notes.append("换手过高，次日容易分歧")
    if not notes:
        return "暂无明显一日游风险，仍需结合日线B/S点确认。"
    return "；".join(notes)


def _watchlist_candidate_label(score: float, risk: float, board_count: int) -> str:
    """Label deduplicated watchlist rows by comprehensive quality."""
    if score >= 45 and risk < 55 and board_count >= 2:
        return "多主线共振核心候选"
    if score >= 40 and risk < 60:
        return "趋势核心候选"
    if score >= 28 and risk < 70:
        return "趋势备选"
    if risk >= 65:
        return "短线过热谨慎"
    return "暂不优先"


def _market_sentiment_text(
    mainline_count: int, strong_count: int, risk_count: int, avg_up_ratio: float, avg_mainline_score: float
) -> tuple[str, str]:
    """Translate market summary numbers into a practical operation guide."""
    if mainline_count >= 3 and avg_up_ratio >= 0.5:
        return "主线较清晰", "可重点观察主线核心股的B0/B1/B3机会，仍按次日确认计划小仓试。"
    if strong_count >= 3 and avg_mainline_score >= 45:
        return "局部有主线", "只做前排趋势核心，普通B2和高开过多的票降低优先级。"
    if risk_count > strong_count:
        return "一日游风险偏高", "减少出手，只看成交额充足且回踩不破关键均线的优先观察信号。"
    return "主线不清", "控制仓位，先等板块持续性和个股日线结构走出来。"


def _stock_reason(row: pd.Series) -> str:
    amount_yi = row.get("成交额", 0)
    amount_text = f"{amount_yi / 100_000_000:.1f}亿" if pd.notna(amount_yi) else "未知"
    pct = row.get("涨跌幅")
    pct_text = f"{pct:.2f}%" if pd.notna(pct) else "未知"
    return (
        f"板块排名第{int(row['板块热度排名'])}；个股涨跌幅{pct_text}；成交额{amount_text}；"
        f"候选类型：{row.get('候选类型', '未分类')}"
    )


def _up_ratio(up: pd.Series, down: pd.Series) -> pd.Series:
    total = up.fillna(0) + down.fillna(0)
    return up.fillna(0).div(total.where(total > 0))


def _numeric_series(data: pd.DataFrame, candidates: Iterable[str]) -> pd.Series:
    column = _pick_column(data, candidates)
    if column is None:
        return pd.Series([pd.NA] * len(data), index=data.index, dtype="Float64")
    return pd.to_numeric(data[column], errors="coerce")


def _series_or_default(data: pd.DataFrame, candidates: Iterable[str], default: object) -> pd.Series:
    column = _pick_column(data, candidates)
    if column is None:
        return pd.Series([default] * len(data), index=data.index)
    return data[column]


def _pick_column(data: pd.DataFrame, candidates: Iterable[str]) -> Optional[str]:
    normalized = {_normalize_label(column): column for column in data.columns}
    for candidate in candidates:
        found = normalized.get(_normalize_label(candidate))
        if found is not None:
            return found
    return None


def _normalize_label(value: object) -> str:
    return str(value).strip().lower().replace(" ", "").replace("_", "").replace("-", "")


def _normalize_code(value: object) -> str:
    text = str(value).strip()
    upper = text.upper()
    for prefix in ("SH", "SZ", "BJ"):
        if upper.startswith(prefix):
            text = text[2:]
            break
    if "." in text:
        text = text.split(".")[0]
    return text.zfill(6)


def _board_type_label(board_type: str) -> str:
    return {"concept": "概念板块", "industry": "行业板块"}.get(board_type, board_type)


def _unique_strings(values: pd.Series) -> list[str]:
    seen = []
    for value in values.dropna().astype(str):
        if value and value not in seen:
            seen.append(value)
    return seen


def _concat_or_empty(frames: list[pd.DataFrame], columns: list[str]) -> pd.DataFrame:
    if not frames:
        return pd.DataFrame(columns=columns)
    return pd.concat(frames, ignore_index=True)[columns]


def _safe_float(value: object, default: float = 0.0) -> float:
    """Convert nullable pandas values into a regular float."""
    try:
        if pd.isna(value):
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _board_columns() -> list[str]:
    return [
        "板块热度排名",
        "板块类型",
        "板块名称",
        "板块代码",
        "板块涨跌幅",
        "板块换手率",
        "上涨家数",
        "下跌家数",
        "上涨占比",
        "板块参与度分",
        "领涨股票",
        "领涨股涨跌幅",
        "板块热度分",
        "主线可信度分",
        "一日游风险分",
        "主线判断",
        "数据来源",
    ]


def _constituent_columns() -> list[str]:
    return [
        "股票代码",
        "股票名称",
        "所属板块",
        "板块类型",
        "板块热度排名",
        "板块热度分",
        "主线可信度分",
        "板块一日游风险分",
        "主线判断",
        "板块涨跌幅",
        "最新价",
        "涨跌幅",
        "成交额",
        "换手率",
        "个股热度分",
        "流动性分",
        "个股强度分",
        "换手质量分",
        "主线共振分",
        "趋势核心初筛分",
        "一日游风险分",
        "候选类型",
        "一日游风险提示",
        "入选原因",
        "数据来源",
    ]


def _watchlist_columns() -> list[str]:
    return [
        "自选池排名",
        "股票代码",
        "股票名称",
        "所属板块",
        "板块类型",
        "最高板块热度排名",
        "板块热度分",
        "主线可信度分",
        "趋势核心初筛分",
        "综合观察分",
        "一日游风险分",
        "同属热点数量",
        "候选类型",
        "一日游风险提示",
        "个股热度分",
        "最新价",
        "涨跌幅",
        "成交额",
        "换手率",
        "关注原因",
        "数据来源",
    ]
