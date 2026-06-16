"""Next-day intraday confirmation plans for B point candidates."""

from __future__ import annotations

from typing import Optional

import pandas as pd


CONFIRMATION_COLUMNS = [
    "是否不破10日线",
    "是否不破前一日低点",
    "是否站上分时均价线",
    "明日观察价",
    "明日不追价",
    "明日止损价",
    "明日确认买入条件",
    "明日放弃条件",
    "建议买入方式",
    "计划仓位说明",
]


def build_next_day_confirmation_plan(row: pd.Series, buy_signal: Optional[str]) -> dict[str, str]:
    """Build a Chinese next-day confirmation plan for a B1/B2/B3 signal."""
    if buy_signal == "B0":
        return _b0_plan(row)
    if buy_signal == "B1":
        return _b1_plan(row)
    if buy_signal == "B2":
        return _b2_plan(row)
    if buy_signal == "B2_VCP":
        return _b2_vcp_plan(row)
    if buy_signal == "B3":
        return _b3_plan(row)
    return _empty_plan()


def _b0_plan(row: pd.Series) -> dict[str, str]:
    platform = _value(row, "high_20_prev")
    low = _value(row, "low")
    stop_price = min(platform * 0.98, low) if pd.notna(platform) and pd.notna(low) else None
    return {
        "是否不破10日线": "辅助确认：启动突破后不应快速跌破10日线。",
        "是否不破前一日低点": "待明日盘中确认：不跌破信号日低点，说明启动承接较强。",
        "是否站上分时均价线": "日线系统无法判断，需人工确认是否站上分时均价线。",
        "明日观察价": f"前20日高点/突破平台上沿{_fmt(platform)}。",
        "明日不追价": "若明日高开超过5%：高开过多，不追，等待回踩突破位或分时承接。",
        "明日止损价": _fmt(stop_price),
        "明日确认买入条件": "次日不跌回前20日高点下方，回踩突破位有承接，分时重新站上均价线，板块不弱时，可小仓试。",
        "明日放弃条件": "次日跌回平台内部，低开低走，或者放量冲高回落，则放弃。",
        "建议买入方式": "不要竞价追，优先等待开盘15-30分钟确认承接。",
        "计划仓位说明": "B0属于启动突破信号，第一笔不超过计划仓位的30%。",
    }


def append_confirmation_plan(df: pd.DataFrame, signal_col: str = "buy_signal") -> pd.DataFrame:
    """Append next-day confirmation columns to a DataFrame with B signal values."""
    result = df.copy()
    plans = [
        build_next_day_confirmation_plan(row, _normalize_signal(row.get(signal_col)))
        for _, row in result.iterrows()
    ]
    plan_df = pd.DataFrame(plans, index=result.index)
    for column in CONFIRMATION_COLUMNS:
        result[column] = plan_df[column] if column in plan_df else ""
    return result


def _b1_plan(row: pd.Series) -> dict[str, str]:
    ma10 = _value(row, "ma10")
    close = _value(row, "close")
    low = _value(row, "low")
    stop_price = min(low, ma10 * 0.98) if pd.notna(low) and pd.notna(ma10) else None
    return {
        "是否不破10日线": "待明日盘中确认：不跌破10日线才成立。",
        "是否不破前一日低点": "待明日盘中确认：不跌破信号日低点才成立。",
        "是否站上分时均价线": "日线系统无法判断，需人工确认是否站上分时均价线。",
        "明日观察价": f"10日线{_fmt(ma10)}，今日收盘{_fmt(close)}，今日低点{_fmt(low)}。重点观察是否守住10日线，10日线附近为核心观察区。",
        "明日不追价": "若明日开盘价高于今日收盘价5%以上：高开超过5%，不追，等待回踩。",
        "明日止损价": _fmt(stop_price),
        "明日确认买入条件": "明日不跌破10日线，不跌破今日低点，盘中站上分时均价线，且板块不弱时，可小仓试。",
        "明日放弃条件": "明日跌破10日线，跌破今日低点，或者开盘冲高回落且板块走弱，则放弃。",
        "建议买入方式": "不要开盘直接买，先观察15-30分钟，确认承接后再小仓。",
        "计划仓位说明": "第一笔不超过计划仓位的30%-40%。",
    }


def _b2_plan(row: pd.Series) -> dict[str, str]:
    platform = _value(row, "high_20_prev")
    if pd.isna(platform):
        platform = _value(row, "high_20")
    stop_price = platform * 0.98 if pd.notna(platform) else None
    return {
        "是否不破10日线": "辅助确认：不跌破10日线更好，核心是守住平台上沿。",
        "是否不破前一日低点": "待明日盘中确认：不跌破信号日低点更稳。",
        "是否站上分时均价线": "日线系统无法判断，需人工确认是否站上分时均价线。",
        "明日观察价": f"平台上沿/前20日高点{_fmt(platform)}。重点观察突破后是否仍站在平台上沿之上。",
        "明日不追价": "若明日开盘价高于今日收盘价5%以上：高开过多，不追，等待回踩平台上沿。",
        "明日止损价": _fmt(stop_price),
        "明日确认买入条件": "明日不跌回平台上沿，回踩平台不破，分时重新走强，板块继续强时，可小仓试。",
        "明日放弃条件": "明日跌回平台内，突破失败，或者板块退潮，则放弃。",
        "建议买入方式": "突破次日只做确认买，不追高，优先等回踩平台上沿。",
        "计划仓位说明": "B2属于偏激进买点，第一笔不超过计划仓位的30%。",
    }


def _b2_vcp_plan(row: pd.Series) -> dict[str, str]:
    platform = _value(row, "high_20_prev")
    if pd.isna(platform):
        platform = _value(row, "high_20")
    stop_price = platform * 0.98 if pd.notna(platform) else None
    return {
        "是否不破10日线": "辅助确认：缩量收敛突破后不应快速跌破10日线。",
        "是否不破前一日低点": "待明日盘中确认：不跌破信号日低点，说明突破承接较强。",
        "是否站上分时均价线": "日线系统无法判断，需人工确认是否站上分时均价线。",
        "明日观察价": f"VCP突破观察平台上沿/前20日高点{_fmt(platform)}，重点观察是否缩量回踩不破后再转强。",
        "明日不追价": "若明日开盘价高于今日收盘价5%以上：高开过多，不追，等待回踩平台上沿。",
        "明日止损价": _fmt(stop_price),
        "明日确认买入条件": "明日不跌回平台上沿，回踩缩量不破，分时重新走强，板块继续强时，可分批小仓试。",
        "明日放弃条件": "明日跌回平台内，突破失败，或者放量杀跌且板块退潮，则放弃。",
        "建议买入方式": "优先等回踩平台上沿或分时二次走强，不做高开追涨。",
        "计划仓位说明": "VCP属于增强买点，第一笔可用计划仓位的40%-50%，仍需分批。",
    }


def _b3_plan(row: pd.Series) -> dict[str, str]:
    open_price = _value(row, "open")
    close = _value(row, "close")
    ma5 = _value(row, "ma5")
    entity_mid = (open_price + close) / 2 if pd.notna(open_price) and pd.notna(close) else None
    stop_price = max(ma5 * 0.98, entity_mid) if pd.notna(ma5) and entity_mid is not None else None
    return {
        "是否不破10日线": "辅助确认：不跌破10日线更好，核心是守住5日线和反包阳线。",
        "是否不破前一日低点": "待明日盘中确认：不跌破信号日低点更稳。",
        "是否站上分时均价线": "日线系统无法判断，需人工确认是否站上分时均价线。",
        "明日观察价": f"阳线实体中位{_fmt(entity_mid)}，5日线{_fmt(ma5)}，今日收盘{_fmt(close)}。重点观察反包阳线是否被守住。",
        "明日不追价": "若明日开盘价高于今日收盘价5%以上：高开过多，不追，等待分时回踩。",
        "明日止损价": _fmt(stop_price),
        "明日确认买入条件": "明日不跌回反包阳线一半以下，站稳5日线，分时有承接，板块同步修复时，可小仓试。",
        "明日放弃条件": "明日低开低走，跌回昨日反包阳线内部，或者板块没有修复，则放弃。",
        "建议买入方式": "不要竞价追，等待分时确认强于板块后再考虑。",
        "计划仓位说明": "第一笔不超过计划仓位的30%-40%。",
    }


def _empty_plan() -> dict[str, str]:
    return {
        "是否不破10日线": "无B点，不需要确认。",
        "是否不破前一日低点": "无B点，不需要确认。",
        "是否站上分时均价线": "无B点，不需要人工确认分时均价线。",
        "明日观察价": "无B点。",
        "明日不追价": "无B点，不制定追价条件。",
        "明日止损价": "无B点。",
        "明日确认买入条件": "无B点，不执行买入计划。",
        "明日放弃条件": "无B点，继续等待新的B点信号。",
        "建议买入方式": "无B点，不建议主动买入。",
        "计划仓位说明": "无B点，计划仓位为0。",
    }


def _normalize_signal(value: object) -> Optional[str]:
    if not isinstance(value, str):
        return None
    signal = value.strip()
    return signal if signal in {"B0", "B1", "B2", "B2_VCP", "B3"} else None


def _value(row: pd.Series, column: str) -> float:
    value = row.get(column)
    return float(value) if pd.notna(value) else float("nan")


def _fmt(value: object) -> str:
    if value is None or pd.isna(value):
        return "无数据"
    return f"{float(value):.2f}"
