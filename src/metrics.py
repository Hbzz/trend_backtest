"""Performance metrics for completed backtests."""

from __future__ import annotations

from typing import Any

import pandas as pd

from .config import BacktestConfig
from .utils import to_builtin


def calculate_summary(trades: pd.DataFrame, equity_curve: pd.DataFrame, config: BacktestConfig) -> dict[str, Any]:
    """Calculate headline account and trade statistics."""
    if equity_curve.empty:
        return _empty_summary(config)

    initial_asset = float(config.initial_cash)
    final_asset = float(equity_curve["total_asset"].iloc[-1])
    total_return = final_asset / initial_asset - 1.0
    periods = len(equity_curve)
    annual_return = (final_asset / initial_asset) ** (252 / periods) - 1.0 if periods > 0 and final_asset > 0 else None
    max_drawdown = float(equity_curve["drawdown"].min()) if "drawdown" in equity_curve else 0.0

    trade_stats = _trade_stats(trades)
    summary = {
        "initial_cash": initial_asset,
        "final_asset": final_asset,
        "total_return": total_return,
        "annual_return": annual_return,
        "max_drawdown": max_drawdown,
        **trade_stats,
    }
    return {key: to_builtin(value) for key, value in summary.items()}


def _trade_stats(trades: pd.DataFrame) -> dict[str, Any]:
    """Calculate trade-level metrics."""
    if trades.empty:
        return {
            "trade_count": 0,
            "win_rate": None,
            "profit_loss_ratio": None,
            "profit_factor": None,
            "avg_holding_days": None,
            "max_trade_profit": None,
            "max_trade_loss": None,
            "max_trade_profit_pct": None,
            "max_trade_loss_pct": None,
            "signal_stats": _empty_signal_stats(),
        }

    wins = trades[trades["pnl"] > 0]
    losses = trades[trades["pnl"] < 0]
    avg_win = wins["pnl"].mean() if not wins.empty else None
    avg_loss = losses["pnl"].mean() if not losses.empty else None
    profit_loss_ratio = None
    if avg_win is not None and avg_loss is not None and avg_loss != 0:
        profit_loss_ratio = avg_win / abs(avg_loss)
    gross_profit = wins["pnl"].sum() if not wins.empty else 0.0
    gross_loss = losses["pnl"].sum() if not losses.empty else 0.0
    profit_factor = gross_profit / abs(gross_loss) if gross_loss != 0 else None

    return {
        "trade_count": int(len(trades)),
        "win_rate": float((trades["pnl"] > 0).mean()),
        "profit_loss_ratio": profit_loss_ratio,
        "profit_factor": profit_factor,
        "avg_holding_days": float(trades["holding_days"].mean()),
        "max_trade_profit": float(trades["pnl"].max()),
        "max_trade_loss": float(trades["pnl"].min()),
        "max_trade_profit_pct": float(trades["pnl_pct"].max()),
        "max_trade_loss_pct": float(trades["pnl_pct"].min()),
        "signal_stats": _signal_stats(trades),
    }


def _signal_stats(trades: pd.DataFrame) -> dict[str, dict[str, Any]]:
    """Calculate B1/B2/B3 win rate and return contribution."""
    stats = _empty_signal_stats()
    for signal_name, group in trades.groupby("buy_signal"):
        if signal_name not in stats:
            continue
        stats[signal_name] = {
            "trade_count": int(len(group)),
            "win_rate": float((group["pnl"] > 0).mean()),
            "avg_pnl_pct": float(group["pnl_pct"].mean()),
            "total_pnl": float(group["pnl"].sum()),
        }
    return stats


def _empty_signal_stats() -> dict[str, dict[str, Any]]:
    """Return empty per-buy-signal stats."""
    return {
        "B0": {"trade_count": 0, "win_rate": None, "avg_pnl_pct": None, "total_pnl": 0.0},
        "B1": {"trade_count": 0, "win_rate": None, "avg_pnl_pct": None, "total_pnl": 0.0},
        "B2": {"trade_count": 0, "win_rate": None, "avg_pnl_pct": None, "total_pnl": 0.0},
        "B2_VCP": {"trade_count": 0, "win_rate": None, "avg_pnl_pct": None, "total_pnl": 0.0},
        "B3": {"trade_count": 0, "win_rate": None, "avg_pnl_pct": None, "total_pnl": 0.0},
    }


def _empty_summary(config: BacktestConfig) -> dict[str, Any]:
    """Return a summary for an empty backtest result."""
    return {
        "initial_cash": config.initial_cash,
        "final_asset": config.initial_cash,
        "total_return": 0.0,
        "annual_return": None,
        "max_drawdown": 0.0,
        **_trade_stats(pd.DataFrame()),
    }
