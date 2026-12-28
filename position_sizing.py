"""
position_sizing.py -- Risk & position management.

Given an analysis (signal, confidence) and its indicators (ATR),
compute a suggested position size, stop-loss, and take-profit.
"""
DEFAULT_ACCOUNT_RISK_PCT = 2.0
DEFAULT_MAX_POSITION_PCT = 50.0
DEFAULT_ATR_MULTIPLIER = 1.5
DEFAULT_RISK_REWARD = 2.0


def compute_position(indicators, signal, confidence,
                     account_risk_pct=DEFAULT_ACCOUNT_RISK_PCT,
                     max_position_pct=DEFAULT_MAX_POSITION_PCT):
    """Return a dict with position info, or None if no trade should be taken."""
    if signal not in ("bullish", "bearish"):
        return None

    vol = indicators.get("volatility") or {}
    atr = vol.get("atr_14")
    if not atr or atr <= 0:
        return None

    last_close = indicators.get("last_close")
    if not last_close:
        return None

    # Stop distance = ATR * multiplier
    stop_distance = DEFAULT_ATR_MULTIPLIER * atr
    stop_distance_pct = stop_distance / last_close * 100
    if stop_distance_pct <= 0:
        return None

    # Take profit = R:R * stop distance
    tp_distance = DEFAULT_RISK_REWARD * stop_distance

    if signal == "bullish":
        stop_loss = last_close - stop_distance
        take_profit = last_close + tp_distance
    else:
        stop_loss = last_close + stop_distance
        take_profit = last_close - tp_distance

    # Position size: to risk `account_risk_pct` of account,
    # position_pct = (account_risk_pct / stop_distance_pct) * 100
    position_pct = (account_risk_pct / stop_distance_pct) * 100
    position_pct *= max(0.0, min(1.0, float(confidence or 0.0)))
    position_pct = min(position_pct, max_position_pct)

    return {
        "position_size_pct": round(position_pct, 2),
        "stop_loss": round(stop_loss, 6),
        "take_profit": round(take_profit, 6),
        "stop_distance_pct": round(stop_distance_pct, 2),
        "risk_reward_ratio": DEFAULT_RISK_REWARD,
        "account_risk_pct": account_risk_pct,
    }