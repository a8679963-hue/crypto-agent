"""
database.py — لایه دسترسی به SQLite

مسئولیت: اتصال، ساخت جدول‌ها، و helperهای درج/خواندن.
"""
import sqlite3
import json
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).parent / "crypto_agent.db"


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_column(conn, table, column, col_type):
    """Add column to existing table if missing (SQLite migration)."""
    cols = [r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")


def init_db():
    """ساخت جدول‌ها اگه وجود ندارن. idempotent هست."""
    with get_conn() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS prices (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol     TEXT    NOT NULL,
            timeframe  TEXT    NOT NULL,
            timestamp  INTEGER NOT NULL,
            open       REAL    NOT NULL,
            high       REAL    NOT NULL,
            low        REAL    NOT NULL,
            close      REAL    NOT NULL,
            volume     REAL,
            UNIQUE(symbol, timeframe, timestamp)
        );

        CREATE INDEX IF NOT EXISTS idx_prices_lookup
            ON prices(symbol, timeframe, timestamp DESC);

        CREATE TABLE IF NOT EXISTS news (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            external_id     TEXT    UNIQUE,
            source          TEXT,
            title           TEXT    NOT NULL,
            url             TEXT,
            published_at    TEXT,
            sentiment       TEXT,
            sentiment_score REAL,
            raw_json        TEXT,
            fetched_at      TEXT    DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_news_published
            ON news(published_at DESC);

        CREATE TABLE IF NOT EXISTS analyses (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol           TEXT    NOT NULL,
            timeframe        TEXT    NOT NULL,
            signal           TEXT    NOT NULL,
            confidence       REAL,
            indicators_json  TEXT,
            news_ids         TEXT,
            llm_message      TEXT,
            created_at       TEXT    DEFAULT CURRENT_TIMESTAMP,
            evaluated_at     TEXT,
            actual_move      REAL,
            was_correct      INTEGER,
            strategy_json    TEXT
        );

        CREATE INDEX IF NOT EXISTS idx_analyses_pending
            ON analyses(evaluated_at) WHERE evaluated_at IS NULL;

        CREATE TABLE IF NOT EXISTS judgments (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            analysis_id      INTEGER NOT NULL,
            judge_verdict    TEXT,
            judge_confidence REAL,
            judge_reasoning  TEXT,
            created_at       TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (analysis_id) REFERENCES analyses(id)
        );

        CREATE INDEX IF NOT EXISTS idx_judgments_analysis
            ON judgments(analysis_id);
        """)

        # migration for existing DBs (before strategy_json existed)
        _ensure_column(conn, "analyses", "strategy_json", "TEXT")


# ---------- Prices ----------

def insert_price(symbol, timeframe, timestamp, o, h, l, c, volume=None):
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT OR IGNORE INTO prices
               (symbol, timeframe, timestamp, open, high, low, close, volume)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (symbol, timeframe, timestamp, o, h, l, c, volume),
        )
        return cur.rowcount > 0


def get_recent_prices(symbol, timeframe, limit=100):
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT * FROM prices
               WHERE symbol = ? AND timeframe = ?
               ORDER BY timestamp DESC LIMIT ?""",
            (symbol, timeframe, limit),
        ).fetchall()
    return list(reversed(rows))


def get_price_at_or_before(symbol: str, timeframe: str, ts_ms: int):
    with get_conn() as conn:
        row = conn.execute(
            """SELECT close FROM prices
               WHERE symbol = ? AND timeframe = ? AND timestamp <= ?
               ORDER BY timestamp DESC LIMIT 1""",
            (symbol, timeframe, ts_ms),
        ).fetchone()
        return row["close"] if row else None


def get_price_at_or_after(symbol: str, timeframe: str, ts_ms: int):
    with get_conn() as conn:
        row = conn.execute(
            """SELECT close FROM prices
               WHERE symbol = ? AND timeframe = ? AND timestamp >= ?
               ORDER BY timestamp ASC LIMIT 1""",
            (symbol, timeframe, ts_ms),
        ).fetchone()
        return row["close"] if row else None


# ---------- News ----------

def insert_news(external_id, source, title, url=None, published_at=None,
                sentiment=None, sentiment_score=None, raw_json=None):
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT OR IGNORE INTO news
               (external_id, source, title, url, published_at,
                sentiment, sentiment_score, raw_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (external_id, source, title, url, published_at,
             sentiment, sentiment_score, raw_json),
        )
        return cur.rowcount > 0


def get_recent_news(limit=20, only_with_sentiment=False):
    query = "SELECT * FROM news"
    if only_with_sentiment:
        query += " WHERE sentiment IS NOT NULL"
    query += " ORDER BY COALESCE(published_at, fetched_at) DESC LIMIT ?"
    with get_conn() as conn:
        return conn.execute(query, (limit,)).fetchall()


# ---------- Analyses ----------

def insert_analysis(symbol, timeframe, signal, confidence=None,
                    indicators=None, news_ids=None, llm_message=None,
                    strategy=None):
    """درج تحلیل. indicators، news_ids و strategy اگه دیکشنری/لیست باشن، JSON می‌شن."""
    ind_json = json.dumps(indicators, ensure_ascii=False) if indicators else None
    news_json = json.dumps(news_ids) if news_ids else None
    strat_json = json.dumps(strategy, ensure_ascii=False) if strategy else None
    with get_conn() as conn:
        cur = conn.execute(
            """INSERT INTO analyses
               (symbol, timeframe, signal, confidence,
                indicators_json, news_ids, llm_message, strategy_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (symbol, timeframe, signal, confidence,
             ind_json, news_json, llm_message, strat_json),
        )
        return cur.lastrowid


def get_pending_evaluations():
    with get_conn() as conn:
        return conn.execute(
            "SELECT * FROM analyses WHERE evaluated_at IS NULL ORDER BY created_at"
        ).fetchall()


def update_evaluation(analysis_id, actual_move, was_correct):
    with get_conn() as conn:
        conn.execute(
            """UPDATE analyses
               SET evaluated_at = CURRENT_TIMESTAMP,
                   actual_move = ?, was_correct = ?
               WHERE id = ?""",
            (actual_move, int(was_correct), analysis_id),
        )


# ---------- تست سریع ----------

if __name__ == "__main__":
    init_db()
    print(f"✅Database created: {DB_PATH}")

    inserted = insert_price("BTC/USDT", "1h", 1700000000000,
                            50000, 51000, 49000, 50500, 1234.5)
    print(f"   Price Listing: {'✅' if inserted else '⚠️ It was a repeat.'}")

    inserted_again = insert_price("BTC/USDT", "1h", 1700000000000,
                                  50000, 51000, 49000, 50500, 1234.5)
    print(f" Duplicate entry: {'⚠️ It must be False.' if inserted_again else '✅Correct, duplicates were not saved.'}")

    insert_news("test-123", "CoinDesk", "BTC hits ATH",
                url="https://example.com/1",
                published_at="2026-12-20T10:00:00Z",
                sentiment="positive", sentiment_score=0.8,
                raw_json='{"test": true}')
    print(" News Item: ✅")

    aid = insert_analysis("BTC/USDT", "1h", "bullish", 0.75,
                          indicators={"rsi": 65, "macd": 100},
                          news_ids=[1], llm_message="Message testing")
    print(f"  Include analysis: ✅ (id={aid})")

    rows = get_recent_prices("BTC/USDT", "1h", limit=10)
    print(f"   Reading the prices: ✅ ({len(rows)} Row)")
    print(f"   Reading the news: ✅ ({len(get_recent_news(10))} Row)")

    p_before = get_price_at_or_before("BTC/USDT", "1h", 1797771600000)
    p_after = get_price_at_or_after("BTC/USDT", "1h", 1797771600000)
    print(f"   get_price_at_or_before: {p_before}")
    print(f"   get_price_at_or_after: {p_after}")