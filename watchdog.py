"""
watchdog.py -- Check rules and trigger analyzer only when needed.

Usage:
  python watchdog.py --once                        # check once and exit
  python watchdog.py --once --collect              # collect prices+news, then check
  python watchdog.py --loop                        # loop every 300s
  python watchdog.py --loop --collect --interval 300
"""
import sys
import time
from datetime import datetime, timezone, timedelta
from loguru import logger

from database import init_db, get_conn, get_recent_prices, get_recent_news
from indicators import compute_for_symbol
from analyzer import analyze_one, _sanitize_news, SYMBOLS, TIMEFRAMES, NEWS_LIMIT
from notifier import send_message, format_analysis, is_configured
from rules import evaluate_rules


def _ensure_triggers_table():
    with get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS triggers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                symbol TEXT NOT NULL,
                timeframe TEXT NOT NULL,
                rule TEXT NOT NULL,
                triggered_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_triggers_lookup
                ON triggers(symbol, timeframe, rule, triggered_at DESC)
        """)


def _in_cooldown(symbol, timeframe, rule, cooldown_minutes):
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=cooldown_minutes)).strftime("%Y-%m-%d %H:%M:%S")
    with get_conn() as conn:
        row = conn.execute(
            """SELECT id FROM triggers
               WHERE symbol=? AND timeframe=? AND rule=? AND triggered_at >= ?
               LIMIT 1""",
            (symbol, timeframe, rule, cutoff),
        ).fetchone()
        return row is not None


def _record_trigger(symbol, timeframe, rule):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO triggers (symbol, timeframe, rule) VALUES (?, ?, ?)",
            (symbol, timeframe, rule),
        )


def check_once(do_collect=False):
    if do_collect:
        from collect_prices import collect_all as collect_prices_all
        from collect_news import collect_all as collect_news_all
        logger.info("watchdog: collecting prices...")
        collect_prices_all()
        logger.info("watchdog: collecting news...")
        collect_news_all()

    init_db()
    _ensure_triggers_table()

    news_cache = _sanitize_news(get_recent_news(limit=NEWS_LIMIT))
    logger.info(f"watchdog: checking rules (news={len(news_cache)})")

    triggered_count = 0
    analyzed_count = 0

    for symbol in SYMBOLS:
        for tf in TIMEFRAMES:
            try:
                indicators = compute_for_symbol(symbol, tf)
            except Exception as e:
                logger.warning(f"{symbol} {tf}: indicators failed: {e}")
                continue

            recent_prices = get_recent_prices(symbol, tf, limit=50)
            triggers = evaluate_rules(indicators, recent_prices, news_cache)

            if not triggers:
                continue

            fired = []
            for t in triggers:
                if _in_cooldown(symbol, tf, t["rule"], t["cooldown_minutes"]):
                    logger.debug(f"{symbol} {tf} {t['rule']}: cooldown")
                    continue
                _record_trigger(symbol, tf, t["rule"])
                fired.append(f"{t['rule']}: {t['reason']}")

            if not fired:
                continue

            triggered_count += 1
            logger.info(f"{symbol} {tf} TRIGGERED -> {' | '.join(fired)}")

            res = analyze_one(symbol, tf, news_cache)
            if not res:
                continue
            analyzed_count += 1

            if is_configured():
                if send_message(format_analysis(res)):
                    logger.info(f"{symbol} {tf}: telegram sent")

    logger.success(
        f"watchdog done: {triggered_count} combos triggered, "
        f"{analyzed_count} analyses stored"
    )
    return triggered_count, analyzed_count


def main():
    args = sys.argv[1:]
    do_collect = "--collect" in args

    if "--loop" in args:
        interval = 300
        if "--interval" in args:
            try:
                idx = args.index("--interval")
                interval = int(args[idx + 1])
            except (IndexError, ValueError):
                pass
        logger.info(f"watchdog: loop every {interval}s (collect={do_collect})")
        while True:
            try:
                check_once(do_collect=do_collect)
            except Exception as e:
                logger.error(f"watchdog loop error: {e}")
            time.sleep(interval)
    else:
        check_once(do_collect=do_collect)


if __name__ == "__main__":
    main()