"""
Topic classification module for Kenya News NLP Intelligence.

Uses keyword-frequency scoring against Kenya-specific topic dictionaries.
No model download required — scoring is based on lexical overlap with
curated keyword lists for each topic category.
"""

from __future__ import annotations

import logging
import re

import psycopg2
from psycopg2.extras import execute_values

from db import get_db_connection, pick_content

logger = logging.getLogger(__name__)

TOPIC_CATEGORIES = [
    "Politics",
    "Business",
    "Health",
    "Technology",
    "Sports",
    "Crime",
    "Environment",
    "Education",
]

# Kenya-specific keyword lists per topic
_TOPIC_KEYWORDS: dict[str, list[str]] = {
    "Politics": [
        "government", "parliament", "senate", "president", "minister",
        "election", "county", "governor", "mp", "mca", "legislation",
        "bill", "cabinet", "jubilee", "odm", "policy", "constitution",
        "ruto", "raila", "uhuru", "azimio", "bunge", "vote", "political",
        "opposition", "coalition", "devolution", "referendum", "budget",
        "ruling", "party", "deputy", "senator", "assembly",
    ],
    "Business": [
        "company", "market", "investment", "profit", "shares", "revenue",
        "firm", "trade", "sector", "industry", "startup", "deal",
        "merger", "nse", "bond", "stock", "equity", "million",
        "billion", "economy", "gdp", "growth", "loan", "bank", "imf",
        "commerce", "enterprise", "venture", "capital", "export", "import",
        "financial", "insurance", "microfinance", "sacco",
    ],
    "Health": [
        "hospital", "disease", "patient", "treatment", "health", "doctor",
        "malaria", "covid", "medicine", "clinic", "outbreak", "vaccination",
        "surgery", "cancer", "hiv", "aids", "nurses", "pharmaceutical",
        "pandemic", "epidemic", "ministry of health", "nhif", "universal",
        "cholera", "dengue", "tuberculosis", "maternal", "mortality",
    ],
    "Technology": [
        "technology", "tech", "digital", "internet", "mpesa", "safaricom",
        "app", "software", "innovation", "cyber", "data", "mobile",
        "smartphone", "fintech", "online", "platform", "blockchain",
        "artificial intelligence", "machine learning", "cloud", "startup",
        "airtel", "telkom", "broadband", "ict", "coding", "developer",
    ],
    "Sports": [
        "football", "soccer", "rugby", "athletics", "harambee", "gor mahia",
        "afc leopards", "kpl", "fifa", "match", "tournament", "player",
        "coach", "stadium", "goal", "marathon", "olympics", "wrc",
        "kipchoge", "team kenya", "sport", "league", "cricket", "volleyball",
        "basketball", "tennis", "swimming", "cycling", "gor", "leopards",
    ],
    "Crime": [
        "police", "arrested", "robbery", "murder", "killed", "shooting",
        "theft", "fraud", "suspect", "court", "sentence", "prison", "gang",
        "crime", "security", "convict", "dci", "detective",
        "illegal", "weapon", "attack", "kidnap", "ransom", "terrorism",
        "criminal", "jail", "bail", "prosecution", "verdict", "magistrate",
    ],
    "Environment": [
        "climate", "drought", "flood", "environment", "wildlife", "conservation",
        "rainfall", "weather", "forest", "lake", "pollution", "carbon",
        "green", "renewable", "energy", "solar", "water", "deforestation",
        "el nino", "la nina", "glacier", "emissions", "ecosystem", "national park",
        "maasai mara", "amboseli", "tsavo", "naivasha", "victoria",
    ],
    "Education": [
        "school", "university", "students", "teachers", "kcpe", "kcse",
        "exam", "curriculum", "college", "campus", "bursary", "scholarship",
        "tvet", "knec", "cbc", "education", "learning", "tuition",
        "academic", "graduation", "uon", "strathmore", "moi university",
        "kenyatta university", "daystar", "lecturers", "headteacher",
    ],
}

# Weight multiplier when a keyword appears in the title vs body
_TITLE_WEIGHT = 3
_FLUSH_EVERY = 20 * len(TOPIC_CATEGORIES)


def classify_text(text: str, title: str = "") -> list[dict]:
    """
    Score text against topic keyword lists.

    Title tokens are weighted 3× to reflect higher signal density.
    Returns a list of {topic, confidence_score} dicts sorted by score desc.
    """
    body_lower = (text or "").lower()
    title_lower = (title or "").lower()

    scores: dict[str, float] = {}
    for topic, keywords in _TOPIC_KEYWORDS.items():
        body_hits = sum(1.0 for kw in keywords if kw in body_lower)
        title_hits = sum(_TITLE_WEIGHT for kw in keywords if kw in title_lower)
        scores[topic] = body_hits + title_hits + 0.1   # epsilon avoids zero-division

    total = sum(scores.values())
    normalized = {t: round(s / total, 5) for t, s in scores.items()}

    return [
        {"topic": t, "confidence_score": s}
        for t, s in sorted(normalized.items(), key=lambda x: x[1], reverse=True)
    ]


def _fetch_unprocessed_articles(conn: psycopg2.extensions.connection) -> list[tuple[int, str, str]]:
    """Return (id, title, full_text) for articles not yet in raw_topics."""
    sql = """
        SELECT a.id, a.title, COALESCE(a.full_text, '') AS full_text
        FROM raw_articles a
        LEFT JOIN raw_topics t ON t.article_id = a.id
        WHERE t.id IS NULL
        ORDER BY a.id
    """
    with conn.cursor() as cur:
        cur.execute(sql)
        return cur.fetchall()


def _insert_topics_batch(
    conn: psycopg2.extensions.connection,
    rows: list[tuple[int, str, float]],
) -> None:
    """Bulk-insert (article_id, topic, confidence_score) into raw_topics."""
    if not rows:
        return
    sql = """
        INSERT INTO raw_topics (article_id, topic, confidence_score)
        VALUES %s
        ON CONFLICT DO NOTHING
    """
    with conn.cursor() as cur:
        execute_values(cur, sql, rows)
    conn.commit()


def run_topic_classification() -> dict:
    """
    Main entry point called by Airflow task.

    Fetches all unprocessed articles, runs keyword-based topic scoring, writes results.
    """
    conn = get_db_connection()
    unprocessed = _fetch_unprocessed_articles(conn)

    if not unprocessed:
        conn.close()
        logger.info("No unprocessed articles for topic classification")
        return {"articles_processed": 0, "topic_rows_inserted": 0}

    batch: list[tuple] = []
    articles_processed = 0
    topic_rows = 0

    for article_id, title, full_text in unprocessed:
        content = pick_content(full_text, title)
        topic_scores = classify_text(content, title=title)

        for ts in topic_scores:
            batch.append((article_id, ts["topic"], ts["confidence_score"]))

        articles_processed += 1
        topic_rows += len(topic_scores)

        if len(batch) >= _FLUSH_EVERY:
            _insert_topics_batch(conn, batch)
            batch.clear()

    if batch:
        _insert_topics_batch(conn, batch)

    conn.close()
    summary = {"articles_processed": articles_processed, "topic_rows_inserted": topic_rows}
    logger.info("Topic classification complete: %s", summary)
    return summary


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    from dotenv import load_dotenv
    load_dotenv()
    print(run_topic_classification())
