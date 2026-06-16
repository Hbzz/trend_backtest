"""Load and normalize local CSV market data."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Union

import pandas as pd

from .config import BacktestConfig


REQUIRED_COLUMNS = {
    "trade_date",
    "code",
    "name",
    "open",
    "high",
    "low",
    "close",
    "pre_close",
    "volume",
    "amount",
}

NUMERIC_COLUMNS = [
    "open",
    "high",
    "low",
    "close",
    "pre_close",
    "volume",
    "amount",
    "adj_factor",
    "limit_up",
    "limit_down",
]

COLUMN_ALIASES = {
    "date": "trade_date",
    "datetime": "trade_date",
    "tradedate": "trade_date",
    "ts_code": "code",
    "symbol": "code",
    "stock_code": "code",
    "stock_name": "name",
    "vol": "volume",
    "turnover": "amount",
}


def load_market_data(data_dir: Union[str, Path], config: Optional[BacktestConfig] = None) -> pd.DataFrame:
    """Read every CSV under data_dir and return one normalized market DataFrame."""
    config = config or BacktestConfig()
    paths = sorted(Path(data_dir).glob("*.csv"))
    if not paths:
        raise FileNotFoundError(f"No CSV files found under {data_dir}")

    frames = [_read_one_csv(path) for path in paths]
    data = pd.concat(frames, ignore_index=True)
    data = _normalize_data(data)
    data = _filter_rows(data, config)
    data = adjust_prices(data, config.adjust_mode)
    return data.sort_values(["code", "trade_date"]).reset_index(drop=True)


def adjust_prices(data: pd.DataFrame, mode: str = "none") -> pd.DataFrame:
    """Apply a simple qfq/hfq adjustment interface, defaulting to raw CSV prices."""
    if mode == "none":
        return data.copy()
    if "adj_factor" not in data.columns:
        raise ValueError("adj_factor is required when adjust_mode is qfq or hfq")

    adjusted = data.copy()
    price_columns = [
        column
        for column in ("open", "high", "low", "close", "pre_close", "limit_up", "limit_down")
        if column in adjusted.columns
    ]
    pieces = []
    for _, group in adjusted.groupby("code", sort=False):
        group = group.sort_values("trade_date").copy()
        factor = group["adj_factor"].astype(float)
        if mode == "qfq":
            scale = factor / factor.iloc[-1]
        elif mode == "hfq":
            scale = factor / factor.iloc[0]
        else:
            raise ValueError("mode must be 'none', 'qfq' or 'hfq'")
        group.loc[:, price_columns] = group[price_columns].mul(scale, axis=0)
        pieces.append(group)
    return pd.concat(pieces, ignore_index=True)


def _read_one_csv(path: Path) -> pd.DataFrame:
    """Read a CSV as strings first so stock codes keep leading zeroes."""
    try:
        frame = pd.read_csv(path, dtype=str)
    except Exception as exc:
        raise ValueError(f"Failed to read CSV file {path}: {exc}") from exc
    frame["source_file"] = path.name
    return frame


def _normalize_data(data: pd.DataFrame) -> pd.DataFrame:
    """Standardize column names, types and required fields."""
    normalized = data.copy()
    normalized.columns = [str(column).strip().lower() for column in normalized.columns]
    normalized = normalized.rename(columns={key: value for key, value in COLUMN_ALIASES.items() if key in normalized})

    missing = REQUIRED_COLUMNS - set(normalized.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")

    normalized["trade_date"] = pd.to_datetime(normalized["trade_date"], errors="coerce")
    normalized = normalized.dropna(subset=["trade_date", "code"])
    normalized["code"] = normalized["code"].astype(str).str.strip()
    normalized["name"] = normalized["name"].astype(str).str.strip()

    for column in NUMERIC_COLUMNS:
        if column in normalized.columns:
            normalized[column] = pd.to_numeric(normalized[column], errors="coerce")
    normalized = normalized.dropna(subset=["open", "high", "low", "close", "pre_close", "volume", "amount"])
    return normalized


def _filter_rows(data: pd.DataFrame, config: BacktestConfig) -> pd.DataFrame:
    """Filter ST, suspended and too-small amount rows when the columns exist."""
    filtered = data.copy()
    if "is_st" in filtered.columns:
        filtered = filtered[~filtered["is_st"].map(_truthy)]
    if "is_suspended" in filtered.columns:
        filtered = filtered[~filtered["is_suspended"].map(_truthy)]
    if config.min_daily_amount > 0:
        filtered = filtered[filtered["amount"] >= config.min_daily_amount]
    return filtered.reset_index(drop=True)


def _truthy(value: object) -> bool:
    """Interpret common CSV boolean encodings."""
    if pd.isna(value):
        return False
    text = str(value).strip().lower()
    return text in {"1", "true", "t", "yes", "y", "st", "是"}
