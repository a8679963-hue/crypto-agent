"""
evaluator.py -- Numeric evaluation of past analyses.

For each analysis older than its evaluation horizon:
  - find price at analysis time
  - find price at horizon
  - compute actual_move (%)
  - decide was_correct based on signal
  - update the analyses row
"""
import time
from datetime import datetime, timezone
from loguru import logger

from database import (
    get_conn,
    get_pending_evaluations,
    get_price_at_or_before,
    get_price_at_or_after,
    update_evaluation,
)

# How long after an analysis to evaluate, per timeframe (ms)
HORIZONS_MS = {
    "1h": 6 * 3600 * 1000,       # 6 hours
    "4h": 24 * 3600 * 1000,      # 24 hours
    "1d": 72 * 3600 * 1000,      # 3 days
}

# For neutral signals: correct if |move| < this band (%)
NEUTRAL_BAND_PCT = 2.0


def _now_ms() -> int:
    return int(time.time() * 1000)


def _text_ts_to_ms(s: str) -> int:
    """Convert SQLite CURRENT_TIMESTAMP ('YYYY-MM-DD HH:MM:SS' UTC) to ms."""
    dt = datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


def _was_correct(signal: str, move_pct: float):
    if signal == "bullish":
        return move_pct > 0
    if signal == "bearish":
        return move_pct < 0
    if signal == "neutral":
        return abs(move_pct) < NEUTRAL_BAND_PCT
    return None


def evaluate_one(row) -> bool:
    """Evaluate one pending analysis. Returns True if it was updated."""
    symbol = row["symbol"]
    tf = row["timeframe"]
    signal = row["signal"]
    created_at = row["created_at"]

    if tf not in HORIZONS_MS:
        logger.warning(f"unknown timeframe {tf}, id={row['id']}")
        return False

    try:
        created_ms = _text_ts_to_ms(created_at)
    except Exception as e:
        logger.warning(f"bad created_at '{created_at}': {e}")
        return False

    mature_at_ms = created_ms + HORIZONS_MS[tf]
    if _now_ms() < mature_at_ms:
        return False  # not mature yet

    price_start = get_price_at_or_before(symbol, tf, created_ms)
    price_end = get_price_at_or_after(symbol, tf, mature_at_ms)

    if not price_start or not price_end:
        logger.warning(
            f"missing prices id={row['id']} {symbol} {tf} "
            f"(start={price_start}, end={price_end})"
        )
        return False

    move_pct = (price_end - price_start) / price_start * 100.0
    correct = _was_correct(signal, move_pct)
    if correct is None:
        logger.warning(f"unknown signal '{signal}' id={row['id']}")
        return False

    update_evaluation(row["id"], round(move_pct, 4), correct)
    logger.info(
        f"id={row['id']} {symbol} {tf} {signal} -> "
        f"move={move_pct:+.2f}% {'CORRECT' if correct else 'WRONG'}"
    )
    return True


def print_report():
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT signal, COUNT(*) AS n,
                      SUM(CASE WHEN was_correct = 1 THEN 1 ELSE 0 END) AS correct
               FROM analyses
               WHERE evaluated_at IS NOT NULL
               GROUP BY signal"""
        ).fetchall()

    if not rows:
        print("\nNo evaluated analyses yet.")
        return

    print("\n=== Accuracy by signal ===")
    for r in rows:
        n = r["n"]
        c = r["correct"] or 0
        acc = c / n * 100 if n else 0
        print(f"  {r['signal']:8s}  {c}/{n}  ({acc:.1f}%)")


def evaluate_all() -> int:
    pending = get_pending_evaluations()
    logger.info(f"pending analyses: {len(pending)}")

    evaluated = 0
    for row in pending:
        try:
            if evaluate_one(row):
                evaluated += 1
        except Exception as e:
            logger.error(f"id={row['id']}: {e}")

    logger.success(f"Evaluated {evaluated}/{len(pending)} analyses")
    print_report()
    return evaluated


if __name__ == "__main__":
    evaluate_all()