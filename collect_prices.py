"""
collect_prices.py -- Fetch OHLCV candles with exchange fallback.

Tries exchanges in order: toobit -> bybit -> okx -> kucoin.
Stores candles into the `prices` table.
"""
import sys
from loguru import logger
import ccxt

from database import init_db, insert_price

# --- Config ---
SYMBOLS = ["BTC/USDT", "ETH/USDT", "XRP/USDT", "SOL/USDT", "DOT/USDT"]
TIMEFRAMES = ["1h", "4h", "1d"]
LIMIT = 500
EXCHANGES = ["toobit", "bybit", "okx", "kucoin"]


def _make_exchange(name):
    cls = getattr(ccxt, name)
    return cls({"enableRateLimit": True, "timeout": 15000})


def fetch_with_fallback(symbol, timeframe, limit=LIMIT):
    """Try exchanges in order. Returns (ohlcv, exchange_name) or (None, None)."""
    for name in EXCHANGES:
        try:
            ex = _make_exchange(name)
            ohlcv = ex.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
            if ohlcv:
                return ohlcv, name
            logger.warning(f"{name}: empty for {symbol} {timeframe}")
        except Exception as e:
            logger.warning(f"{name} failed for {symbol} {timeframe}: {type(e).__name__}: {e}")
            continue
    return None, None


def fetch_and_store(symbol, timeframe):
    """Fetch one (symbol, timeframe) with fallback, store new candles."""
    ohlcv, ex_name = fetch_with_fallback(symbol, timeframe)
    if not ohlcv:
        logger.error(f"{symbol} {timeframe}: all exchanges failed")
        return 0

    inserted = 0
    for ts, o, h, l, c, v in ohlcv:
        if insert_price(symbol, timeframe, ts, o, h, l, c, v):
            inserted += 1
    logger.info(f"{symbol} {timeframe} [{ex_name}]: fetched {len(ohlcv)}, inserted {inserted}")
    return inserted


def collect_all():
    init_db()
    total = 0
    for symbol in SYMBOLS:
        for tf in TIMEFRAMES:
            total += fetch_and_store(symbol, tf)
    logger.success(f"Done. Total new rows: {total}")
    return total


if __name__ == "__main__":
    collect_all()