"""Small shared helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional, Union

import numpy as np
import pandas as pd


def ensure_dir(path: Union[str, Path]) -> Path:
    """Create a directory if it does not exist and return it as a Path."""
    target = Path(path)
    target.mkdir(parents=True, exist_ok=True)
    return target


def parse_optional_date(value: Optional[str]) -> Optional[pd.Timestamp]:
    """Parse a CLI date string into a normalized pandas Timestamp."""
    if value in (None, ""):
        return None
    return pd.Timestamp(value).normalize()


def to_builtin(value: Any) -> Any:
    """Convert numpy/pandas scalar values into JSON-friendly Python values."""
    if value is None:
        return None
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        if np.isnan(value) or np.isinf(value):
            return None
        return float(value)
    if isinstance(value, (pd.Timestamp,)):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float) and (np.isnan(value) or np.isinf(value)):
        return None
    return value


def frame_dates_to_str(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with common date columns formatted as YYYY-MM-DD strings."""
    result = df.copy()
    for column in ("date", "trade_date", "buy_date", "sell_date"):
        if column in result.columns:
            result[column] = pd.to_datetime(result[column]).dt.strftime("%Y-%m-%d")
    return result
