"""
RSS ingestion module for Kenya News NLP Intelligence.

Fetches articles from KBC, Capital FM, Nairobi Wire, Kenya News Agency, and
Kahawa Tungu RSS feeds and persists them to raw_articles (upsert on URL).
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any

import feedparser
import psycopg2
from psycopg2.extras import execute_values

from db import get_db_connection

logger = logging.getLogger(__name__)

# ─── RSS feed sources ─────────────────────────────────────────────────────────
RSS_FEEDS: dict[str, str] = {
    "KBC": "https://www.kbc.co.ke/feed/",
    "Capital FM": "https://www.capitalfm.co.ke/news/feed/",
    "Nairobi Wire": "https://nairobiwire.com/feed",
    "Kenya News Agency": "https://www.kenyanews.go.ke/feed/",
    "Kahawa Tungu": "https://kahawatungu.com/feed/",
}


def ensure_schema(conn: psycopg2.extensions.connection) -> None:
    """Create tables if they don't exist (idempotent)."""
    ddl = """
    CREATE TABLE IF NOT EXISTS raw_articles (
        id            SERIAL PRIMARY KEY,
        source        VARCHAR(100)  NOT NULL,
        title         TEXT          NOT NULL,
        url           TEXT          NOT NULL UNIQUE,
        published_at  TIMESTAMPTZ,
        full_text     TEXT,
        scraped_at    TIMESTAMPTZ   NOT NULL DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS raw_entities (
        id            SERIAL PRIMARY KEY,
        article_id    INTEGER       NOT NULL REFERENCES raw_articles(id) ON DELETE CASCADE,
        entity_text   TEXT          NOT NULL,
        entity_label  VARCHAR(20)   NOT NULL,
        start_char    INTEGER,
        end_char      INTEGER
    );

    CREATE TABLE IF NOT EXISTS raw_sentiment (
        id            SERIAL PRIMARY KEY,
        article_id    INTEGER       NOT NULL REFERENCES raw_articles(id) ON DELETE CASCADE,
        label         VARCHAR(20)   NOT NULL,
        score         NUMERIC(6, 5) NOT NULL,
        model_version VARCHAR(100)  NOT NULL DEFAULT 'cardiffnlp/twitter-roberta-base-sentiment-latest'
    );

    CREATE TABLE IF NOT EXISTS raw_topics (
        id               SERIAL PRIMARY KEY,
        article_id       INTEGER       NOT NULL REFERENCES raw_articles(id) ON DELETE CASCADE,
        topic            VARCHAR(50)   NOT NULL,
        confidence_score NUMERIC(6, 5) NOT NULL
    );

    CREATE SCHEMA IF NOT EXISTS analytics;
    """
    with conn.cursor() as cur:
        cur.execute(ddl)
    conn.commit()


# ─── Parsing helpers ──────────────────────────────────────────────────────────

def _parse_published(entry: Any) -> datetime | None:
    """Extract published datetime from a feedparser entry."""
    if hasattr(entry, "published_parsed") and entry.published_parsed:
        return datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
    if hasattr(entry, "updated_parsed") and entry.updated_parsed:
        return datetime(*entry.updated_parsed[:6], tzinfo=timezone.utc)
    return None


def _extract_full_text(entry: Any) -> str:
    """Best-effort extraction of article body from feed entry."""
    if hasattr(entry, "content") and entry.content:
        return entry.content[0].get("value", "")
    if hasattr(entry, "summary"):
        return entry.summary or ""
    return ""


def parse_feed(source_name: str, feed_url: str) -> list[dict]:
    """
    Fetch and parse an RSS feed.

    Returns a list of article dicts ready for DB insertion.
    """
    logger.info("Fetching feed: %s  url=%s", source_name, feed_url)
    feed = feedparser.parse(feed_url)

    if feed.bozo and not feed.entries:
        logger.warning("Feed %s returned bozo=True with no entries: %s", source_name, feed.bozo_exception)
        return []

    articles: list[dict] = []
    for entry in feed.entries:
        url = getattr(entry, "link", None)
        title = getattr(entry, "title", "").strip()
        if not url or not title:
            continue

        articles.append(
            {
                "source": source_name,
                "title": title,
                "url": url,
                "published_at": _parse_published(entry),
                "full_text": _extract_full_text(entry),
            }
        )

    logger.info("Parsed %d articles from %s", len(articles), source_name)
    return articles


# ─── Database write ───────────────────────────────────────────────────────────

def upsert_articles(conn: psycopg2.extensions.connection, articles: list[dict]) -> int:
    """
    Insert articles into raw_articles, skipping duplicates (upsert on url).

    Returns the count of newly inserted rows.
    """
    if not articles:
        return 0

    rows = [
        (
            a["source"],
            a["title"],
            a["url"],
            a["published_at"],
            a["full_text"],
        )
        for a in articles
    ]

    sql = """
        INSERT INTO raw_articles (source, title, url, published_at, full_text, scraped_at)
        VALUES %s
        ON CONFLICT (url) DO NOTHING
    """
    template = "(%s, %s, %s, %s, %s, NOW())"

    with conn.cursor() as cur:
        execute_values(cur, sql, rows, template=template)
        inserted = cur.rowcount

    conn.commit()
    logger.info("Upserted %d rows into raw_articles", inserted)
    # psycopg2 returns -1 for execute_values with ON CONFLICT DO NOTHING when 0 rows inserted
    return max(inserted, 0)


# ─── Main entry point (called by Airflow task) ────────────────────────────────

def run_ingestion() -> dict:
    """
    Fetch all feeds and persist to DB.

    Returns a summary dict for Airflow XCom.
    """
    conn = get_db_connection()
    ensure_schema(conn)

    total_fetched = 0
    total_inserted = 0
    results: dict[str, dict] = {}

    def _fetch_one(item: tuple[str, str]) -> tuple[str, list[dict]]:
        name, url = item
        return name, parse_feed(name, url)

    with ThreadPoolExecutor(max_workers=len(RSS_FEEDS)) as pool:
        feed_pairs = list(pool.map(_fetch_one, RSS_FEEDS.items()))

    for source_name, articles in feed_pairs:
        inserted = upsert_articles(conn, articles)
        total_fetched += len(articles)
        total_inserted += inserted
        results[source_name] = {"fetched": len(articles), "inserted": inserted}

    conn.close()

    summary = {
        "total_fetched": total_fetched,
        "total_inserted": total_inserted,
        "per_source": results,
        "run_at": datetime.now(timezone.utc).isoformat(),
    }
    logger.info("Ingestion complete: %s", summary)
    return summary


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    from dotenv import load_dotenv
    load_dotenv()
    print(run_ingestion())
