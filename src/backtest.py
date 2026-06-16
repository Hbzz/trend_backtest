"""Market-wide daily backtest loop."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from .config import BacktestConfig
from .indicators import add_indicators
from .portfolio import Portfolio
from .signals import add_signal_columns, get_buy_signal, s3_take_profit_signal
from .utils import parse_optional_date


@dataclass
class BacktestResult:
    """Backtest outputs returned to reporting and tests."""

    trades: pd.DataFrame
    equity_curve: pd.DataFrame
    prepared_data: pd.DataFrame


def run_backtest(raw_data: pd.DataFrame, config: BacktestConfig) -> BacktestResult:
    """Run a full-market backtest with next-open execution for confirmed signals."""
    if raw_data.empty:
        raise ValueError("raw_data is empty")

    data = add_signal_columns(add_indicators(raw_data), config)
    data = data.sort_values(["trade_date", "code"]).reset_index(drop=True)

    rows_by_date = {
        pd.Timestamp(date): group.reset_index(drop=True)
        for date, group in data.groupby("trade_date", sort=True)
    }
    dates = sorted(rows_by_date)
    start_date = parse_optional_date(config.start_date) or dates[0]
    end_date = parse_optional_date(config.end_date) or dates[-1]
    if start_date > end_date:
        raise ValueError("start_date must be before or equal to end_date")

    portfolio = Portfolio(config)
    equity_records: list[dict] = []
    previous_date = None
    previous_total_asset = None
    peak_asset = config.initial_cash

    for current_date in dates:
        if current_date > end_date:
            break

        current_rows = rows_by_date[current_date]
        portfolio.update_prices(current_rows, "open")

        # Signals are confirmed at previous close and executed at today's open.
        if previous_date is not None and current_date >= start_date:
            previous_rows = rows_by_date[previous_date]
            _execute_sell_orders(portfolio, previous_rows, current_rows, current_date, config)
            _execute_buy_orders(portfolio, previous_rows, current_rows, current_date, config)

        portfolio.update_prices(current_rows, "close")
        if current_date >= start_date:
            total_asset = portfolio.total_asset()
            daily_return = 0.0 if previous_total_asset is None else total_asset / previous_total_asset - 1.0
            peak_asset = max(peak_asset, total_asset)
            drawdown = total_asset / peak_asset - 1.0 if peak_asset > 0 else 0.0
            equity_records.append(
                {
                    "date": current_date,
                    "cash": portfolio.cash,
                    "market_value": portfolio.market_value(),
                    "total_asset": total_asset,
                    "daily_return": daily_return,
                    "drawdown": drawdown,
                }
            )
            previous_total_asset = total_asset

        previous_date = current_date

    return BacktestResult(
        trades=pd.DataFrame(portfolio.trades),
        equity_curve=pd.DataFrame(equity_records),
        prepared_data=data,
    )


def _execute_sell_orders(
    portfolio: Portfolio,
    signal_rows: pd.DataFrame,
    execution_rows: pd.DataFrame,
    trade_date: pd.Timestamp,
    config: BacktestConfig,
) -> None:
    """Process sell signals before buys on the same execution date."""
    signal_index = signal_rows.set_index("code", drop=False)
    execution_index = execution_rows.set_index("code", drop=False)

    for code, position in list(portfolio.positions.items()):
        if code not in signal_index.index or code not in execution_index.index:
            continue
        signal_row = signal_index.loc[code]
        execution_row = execution_index.loc[code]

        # Risk exits take priority over profit-taking exits.
        if bool(signal_row.get("sell_s2", False)):
            portfolio.sell(code, execution_row, "S2", 1.0, trade_date)
        elif config.stop_loss_rule != "s2_full" and bool(signal_row.get("sell_s1", False)):
            portfolio.sell(code, execution_row, "S1", config.s1_sell_pct, trade_date)
        elif s3_take_profit_signal(signal_row, position.cost_per_share, config):
            portfolio.sell(code, execution_row, "S3", config.s3_sell_pct, trade_date)


def _execute_buy_orders(
    portfolio: Portfolio,
    signal_rows: pd.DataFrame,
    execution_rows: pd.DataFrame,
    trade_date: pd.Timestamp,
    config: BacktestConfig,
) -> None:
    """Process buy signals after sells, sorted by liquidity and trend strength."""
    execution_index = execution_rows.set_index("code", drop=False)
    candidates = []
    for _, row in signal_rows.iterrows():
        signal = get_buy_signal(row, config)
        if signal is None or row["code"] not in execution_index.index:
            continue
        candidates.append((row, signal))

    candidates.sort(
        key=lambda item: (
            float(item[0].get("amount_ma20", 0.0) or 0.0),
            float(item[0].get("ret_60", 0.0) or 0.0),
        ),
        reverse=True,
    )

    for signal_row, signal in candidates:
        code = signal_row["code"]
        portfolio.buy(execution_index.loc[code], signal, trade_date)
