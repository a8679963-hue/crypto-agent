"""
rules.py -- Define when the analyzer should run.

Each rule is a function that takes context (indicators, recent prices, news)
and returns (triggered: bool, reason: str). Rules are checked by watchdog.py.

Cooldown is enforced by watchdog.py via the `triggers` table.
"""
import os
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv

load_dotenv()


def _env_float(name, default):
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _env_int(name, default):
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _env_bool(name, default):
    v = os.getenv(name)
    if v is None:
        return default
    return v.lower() in ("1", "true", "yes", "on")


DEFAULT_RULES = {
    "price_move": {
        "enabled": True,
        "thresholds_by_tf": {"1h": 3.0, "4h": 5.0, "1d": 8.0},
        "cooldown_minutes": 60,
    },
    "rsi_extreme": {
        "enabled": True,
        "overbought": 70,
        "oversold": 30,
        "cooldown_minutes": 120,
    },
    "bollinger_breakout": {
        "enabled": True,
        "percent_b_high": 1.0,
        "percent_b_low": 0.0,
        "cooldown_minutes": 60,
    },
    "news_spike": {
        "enabled": True,
        "min_articles": 5,
        "window_hours": 6,
        "cooldown_minutes": 120,
    },
}


def load_rules():
    """Load rules from defaults + .env overrides."""
    return {
        "price_move": {
            "enabled": _env_bool("RULE_PRICE_MOVE_ENABLED", DEFAULT_RULES["price_move"]["enabled"]),
            "thresholds_by_tf": DEFAULT_RULES["price_move"]["thresholds_by_tf"],
            "cooldown_minutes": _env_int("RULE_PRICE_MOVE_COOLDOWN", DEFAULT_RULES["price_move"]["cooldown_minutes"]),
        },
        "rsi_extreme": {
            "enabled": _env_bool("RULE_RSI_EXTREME_ENABLED", DEFAULT_RULES["rsi_extreme"]["enabled"]),
            "overbought": _env_float("RULE_RSI_OVERBOUGHT", DEFAULT_RULES["rsi_extreme"]["overbought"]),
            "oversold": _env_float("RULE_RSI_OVERSOLD", DEFAULT_RULES["rsi_extreme"]["oversold"]),
            "cooldown_minutes": _env_int("RULE_RSI_EXTREME_COOLDOWN", DEFAULT_RULES["rsi_extreme"]["cooldown_minutes"]),
        },
        "bollinger_breakout": {
            "enabled": _env_bool("RULE_BOLLINGER_BREAKOUT_ENABLED", DEFAULT_RULES["bollinger_breakout"]["enabled"]),
            "percent_b_high": _env_float("RULE_BOLLINGER_HIGH", DEFAULT_RULES["bollinger_breakout"]["percent_b_high"]),
            "percent_b_low": _env_float("RULE_BOLLINGER_LOW", DEFAULT_RULES["bollinger_breakout"]["percent_b_low"]),
            "cooldown_minutes": _env_int("RULE_BOLLINGER_COOLDOWN", DEFAULT_RULES["bollinger_breakout"]["cooldown_minutes"]),
        },
        "news_spike": {
            "enabled": _env_bool("RULE_NEWS_SPIKE_ENABLED", DEFAULT_RULES["news_spike"]["enabled"]),
            "min_articles": _env_int("RULE_NEWS_MIN_ARTICLES", DEFAULT_RULES["news_spike"]["min_articles"]),
            "window_hours": _env_int("RULE_NEWS_WINDOW_HOURS", DEFAULT_RULES["news_spike"]["window_hours"]),
            "cooldown_minutes": _env_int("RULE_NEWS_SPIKE_COOLDOWN", DEFAULT_RULES["news_spike"]["cooldown_minutes"]),
        },
    }


# ---------- Rule checks ----------

def check_price_move(indicators, recent_prices, rule):
    tf = indicators.get("timeframe")
    threshold = rule["thresholds_by_tf"].get(tf)
    if threshold is None:
        return False, f"no threshold for {tf}"
    if len(recent_prices) < 2:
        return False, "not enough prices"
    prev_close = recent_prices[-2]["close"]
    last_close = recent_prices[-1]["close"]
    if not prev_close:
        return False, "invalid prev_close"
    move_pct = (last_close - prev_close) / prev_close * 100
    if abs(move_pct) >= threshold:
        return True, f"move {move_pct:+.2f}% >= {threshold}%"
    return False, f"move {move_pct:+.2f}% < {threshold}%"


def check_rsi_extreme(indicators, recent_prices, rule):
    rsi = indicators.get("rsi")
    if rsi is None:
        return False, "no rsi"
    if rsi >= rule["overbought"]:
        return True, f"RSI {rsi:.1f} >= {rule['overbought']}"
    if rsi <= rule["oversold"]:
        return True, f"RSI {rsi:.1f} <= {rule['oversold']}"
    return False, f"RSI {rsi:.1f} normal"


def check_bollinger_breakout(indicators, recent_prices, rule):
    bb = indicators.get("bollinger") or {}
    pb = bb.get("percent_b")
    if pb is None:
        return False, "no percent_b"
    if pb >= rule["percent_b_high"]:
        return True, f"percent_b {pb:.2f} >= {rule['percent_b_high']}"
    if pb <= rule["percent_b_low"]:
        return True, f"percent_b {pb:.2f} <= {rule['percent_b_low']}"
    return False, f"percent_b {pb:.2f} normal"


def check_news_spike(indicators, recent_prices, rule, news_rows=None):
    if not news_rows:
        return False, "no news"
    cutoff = datetime.now(timezone.utc) - timedelta(hours=rule["window_hours"])
    count = 0
    for r in news_rows:
        pub = r["published_at"]
        if not pub:
            continue
        try:
            dt = datetime.fromisoformat(pub.replace("Z", "+00:00"))
            if dt >= cutoff:
                count += 1
        except (ValueError, AttributeError):
            continue
    if count >= rule["min_articles"]:
        return True, f"{count} articles in last {rule['window_hours']}h"
    return False, f"only {count} articles in last {rule['window_hours']}h"


def evaluate_rules(indicators, recent_prices, news_rows=None):
    """Check all enabled rules for one (symbol, timeframe).
    Returns list of dicts: {rule, reason, cooldown_minutes}."""
    rules = load_rules()
    triggered = []

    for name, rule in rules.items():
        if not rule["enabled"]:
            continue

        if name == "price_move":
            ok, reason = check_price_move(indicators, recent_prices, rule)
        elif name == "rsi_extreme":
            ok, reason = check_rsi_extreme(indicators, recent_prices, rule)
        elif name == "bollinger_breakout":
            ok, reason = check_bollinger_breakout(indicators, recent_prices, rule)
        elif name == "news_spike":
            ok, reason = check_news_spike(indicators, recent_prices, rule, news_rows)
        else:
            continue

        if ok:
            triggered.append({
                "rule": name,
                "reason": reason,
                "cooldown_minutes": rule["cooldown_minutes"],
            })

    return triggered