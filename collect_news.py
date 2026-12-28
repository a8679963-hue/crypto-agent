"""
collect_news.py -- Fetch crypto news from cryptocurrency.cv and store in SQLite.

Responsibility: only collection. Sentiment analysis is left NULL here;
it will be filled later by analyzer.py using the local LLM.
"""
import json
import time
from loguru import logger
import requests

from database import init_db, insert_news

# --- Config ---
API_URL = "https://cryptocurrency.cv/api/news"
PAGES_TO_FETCH = 10         # 10 pages x 3 articles = up to 30 news per run
TIMEOUT = 20
SLEEP_BETWEEN_PAGES = 0.5   # seconds, to be polite to the API


def fetch_articles(page: int = 1) -> list[dict]:
    """Fetch one page of articles. Returns list of article dicts or [] on error."""
    try:
        r = requests.get(API_URL, params={"page": page}, timeout=TIMEOUT)
        r.raise_for_status()
        data = r.json()
    except requests.RequestException as e:
        logger.error(f"news API failed (page={page}): {type(e).__name__}: {e}")
        return []
    except ValueError as e:
        logger.error(f"news API returned invalid JSON (page={page}): {e}")
        return []

    articles = data.get("articles", [])
    if not isinstance(articles, list):
        logger.warning(f"unexpected 'articles' type (page={page}): {type(articles).__name__}")
        return []
    return articles


def store_article(article: dict) -> bool:
    """Store one article. Returns True if it was NEW (not a duplicate)."""
    link = article.get("link")
    title = article.get("title")
    if not link or not title:
        return False

    return insert_news(
        external_id=link,
        source=article.get("source"),
        title=title,
        url=link,
        published_at=article.get("pubDate"),
        sentiment=None,
        sentiment_score=None,
        raw_json=json.dumps(article, ensure_ascii=False),
    )


def collect_all(pages: int = PAGES_TO_FETCH) -> int:
    """Fetch multiple pages and store news. Returns number of NEW rows inserted."""
    init_db()
    total_inserted = 0
    total_seen = 0

    for page in range(1, pages + 1):
        articles = fetch_articles(page=page)
        if not articles:
            logger.info(f"page={page}: empty, stopping")
            break

        total_seen += len(articles)
        page_new = 0
        for article in articles:
            if store_article(article):
                page_new += 1
                total_inserted += 1

        logger.info(f"page={page}: {len(articles)} fetched, {page_new} new")

        if page < pages:
            time.sleep(SLEEP_BETWEEN_PAGES)

    logger.success(f"Done. Inserted {total_inserted} new / {total_seen - total_inserted} duplicate")
    return total_inserted


if __name__ == "__main__":
    collect_all()