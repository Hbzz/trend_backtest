"""Configuration objects for the trend backtest system."""

from dataclasses import dataclass, field
from typing import Optional, Tuple


@dataclass
class BacktestConfig:
    """Runtime parameters shared by data loading, signals and portfolio logic."""

    initial_cash: float = 200_000.0
    max_position_pct: float = 0.25
    max_holdings: int = 3
    commission_rate: float = 0.0003
    stamp_tax_rate: float = 0.001
    slippage_rate: float = 0.001
    lot_size: int = 100

    min_amount_ma20: float = 500_000_000.0
    min_daily_amount: float = 0.0
    adjust_mode: str = "none"

    sell_mode: str = "half"
    stop_loss_rule: Optional[str] = None
    s1_partial_sell_pct: float = 0.5
    s3_sell_pct: float = 0.5
    s3_profit_threshold: float = 0.15

    b1_touch_ma10_buffer: float = 1.02
    b1_volume_multiplier: float = 1.3
    b2_volume_multiplier: float = 1.5
    b0_breakout_multiplier: float = 1.5
    b0_min_pct_chg: float = 0.05
    b0_max_prior_5day_runup: float = 0.25
    b0_max_distance_to_ma20: float = 0.25
    vcp_lookback: int = 20
    vcp_min_pullbacks: int = 2
    vcp_breakout_volume_multiplier: float = 1.5
    s1_volume_break_multiplier: float = 1.3
    s3_upper_shadow_pct: float = 0.05
    s3_volume_multiplier: float = 1.8
    trend_ret_60_threshold: float = 0.20
    ma20_slope_lag: int = 5

    enforce_price_limits: bool = False
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    output_dir: str = "outputs"

    buy_signal_priority: Tuple[str, ...] = field(default=("B2_VCP", "B3", "B2"))

    def __post_init__(self) -> None:
        """Validate common parameter mistakes early."""
        if self.initial_cash <= 0:
            raise ValueError("initial_cash must be positive")
        if not 0 < self.max_position_pct <= 1:
            raise ValueError("max_position_pct must be in (0, 1]")
        if self.max_holdings <= 0:
            raise ValueError("max_holdings must be positive")
        if self.lot_size <= 0:
            raise ValueError("lot_size must be positive")
        if self.sell_mode not in {"half", "full"}:
            raise ValueError("sell_mode must be 'half' or 'full'")
        if self.stop_loss_rule is None:
            self.stop_loss_rule = "s1_full" if self.sell_mode == "full" else "s1_half"
        if self.stop_loss_rule not in {"s1_half", "s1_full", "s2_full"}:
            raise ValueError("stop_loss_rule must be 's1_half', 's1_full' or 's2_full'")
        if self.adjust_mode not in {"none", "qfq", "hfq"}:
            raise ValueError("adjust_mode must be 'none', 'qfq' or 'hfq'")

    @property
    def s1_sell_pct(self) -> float:
        """Return the S1 sell ratio controlled by sell_mode."""
        return 1.0 if self.stop_loss_rule == "s1_full" else self.s1_partial_sell_pct
