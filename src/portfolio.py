"""Portfolio accounting for A-share daily backtests."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

import pandas as pd

from .config import BacktestConfig


@dataclass
class Position:
    """Open position state for one stock."""

    code: str
    name: str
    buy_date: pd.Timestamp
    buy_price: float
    buy_signal: str
    shares: int
    cost_per_share: float
    last_price: float

    @property
    def market_value(self) -> float:
        """Current marked value using the latest available close/open."""
        return self.shares * self.last_price


class Portfolio:
    """Cash, positions, fees and completed trade records."""

    def __init__(self, config: BacktestConfig):
        self.config = config
        self.cash = float(config.initial_cash)
        self.positions: Dict[str, Position] = {}
        self.trades: list[dict] = []

    def total_asset(self) -> float:
        """Return current total account value."""
        return self.cash + self.market_value()

    def market_value(self) -> float:
        """Return total market value of all open positions."""
        return sum(position.market_value for position in self.positions.values())

    def update_prices(self, rows: pd.DataFrame, price_col: str = "close") -> None:
        """Mark existing positions with prices available on the current date."""
        if rows.empty or price_col not in rows.columns:
            return
        indexed = rows.set_index("code", drop=False)
        for code, position in self.positions.items():
            if code in indexed.index:
                price = float(indexed.loc[code, price_col])
                if price > 0:
                    position.last_price = price

    def buy(self, row: pd.Series, signal: str, trade_date: pd.Timestamp) -> Optional[dict]:
        """Buy one stock at the current open price with slippage and lot rounding."""
        code = str(row["code"])
        if code in self.positions:
            return None
        if len(self.positions) >= self.config.max_holdings:
            return None
        if not self._can_buy(row):
            return None

        raw_open = float(row["open"])
        if raw_open <= 0:
            return None
        price = raw_open * (1.0 + self.config.slippage_rate)

        budget = min(self.cash, self.total_asset() * self.config.max_position_pct)
        shares = self._round_lot(budget / (price * (1.0 + self.config.commission_rate)))
        if shares <= 0:
            return None

        trade_value = shares * price
        commission = trade_value * self.config.commission_rate
        total_cost = trade_value + commission
        if total_cost > self.cash:
            return None

        self.cash -= total_cost
        self.positions[code] = Position(
            code=code,
            name=str(row["name"]),
            buy_date=pd.Timestamp(trade_date),
            buy_price=price,
            buy_signal=signal,
            shares=int(shares),
            cost_per_share=total_cost / shares,
            last_price=float(row.get("close", raw_open)),
        )
        return {"code": code, "signal": signal, "shares": int(shares), "price": price}

    def sell(self, code: str, row: pd.Series, signal: str, pct: float, trade_date: pd.Timestamp) -> Optional[dict]:
        """Sell a position at the current open price and record a completed trade."""
        position = self.positions.get(code)
        if position is None:
            return None
        if pd.Timestamp(trade_date) <= position.buy_date:
            return None
        if not self._can_sell(row):
            return None

        raw_open = float(row["open"])
        if raw_open <= 0:
            return None
        price = raw_open * (1.0 - self.config.slippage_rate)
        shares = self._sell_shares(position.shares, pct)
        if shares <= 0:
            return None

        trade_value = shares * price
        commission = trade_value * self.config.commission_rate
        stamp_tax = trade_value * self.config.stamp_tax_rate
        net_cash = trade_value - commission - stamp_tax

        entry_cost = position.cost_per_share * shares
        pnl = net_cash - entry_cost
        pnl_pct = pnl / entry_cost if entry_cost > 0 else 0.0
        self.cash += net_cash

        record = {
            "code": position.code,
            "name": position.name,
            "buy_date": position.buy_date,
            "buy_price": position.buy_price,
            "buy_signal": position.buy_signal,
            "sell_date": pd.Timestamp(trade_date),
            "sell_price": price,
            "sell_signal": signal,
            "shares": int(shares),
            "pnl": pnl,
            "pnl_pct": pnl_pct,
            "holding_days": int((pd.Timestamp(trade_date) - position.buy_date).days),
            "buy_cost_per_share": position.cost_per_share,
            "sell_commission": commission,
            "stamp_tax": stamp_tax,
        }
        self.trades.append(record)

        position.shares -= shares
        if position.shares <= 0:
            del self.positions[code]
        return record

    def _round_lot(self, shares: float) -> int:
        """Round down to A-share board lot size."""
        return int(shares // self.config.lot_size) * self.config.lot_size

    def _sell_shares(self, current_shares: int, pct: float) -> int:
        """Calculate sell shares, respecting board lot for partial exits."""
        if pct >= 0.999:
            return current_shares
        shares = self._round_lot(current_shares * pct)
        if shares <= 0 and current_shares > 0:
            shares = min(current_shares, self.config.lot_size)
        return min(shares, current_shares)

    def _can_buy(self, row: pd.Series) -> bool:
        """Reserved limit-up interface; disabled by default if fields are absent."""
        if not self.config.enforce_price_limits or "limit_up" not in row:
            return True
        limit_up = row.get("limit_up")
        return pd.isna(limit_up) or float(row["open"]) < float(limit_up)

    def _can_sell(self, row: pd.Series) -> bool:
        """Reserved limit-down interface; disabled by default if fields are absent."""
        if not self.config.enforce_price_limits or "limit_down" not in row:
            return True
        limit_down = row.get("limit_down")
        return pd.isna(limit_down) or float(row["open"]) > float(limit_down)

