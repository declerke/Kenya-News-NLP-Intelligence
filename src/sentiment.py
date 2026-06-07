"""
Sentiment analysis module for Kenya News NLP Intelligence.

Uses cardiffnlp/twitter-roberta-base-sentiment-latest via HuggingFace Transformers.
Label mapping: LABEL_0 → Negative, LABEL_1 → Neutral, LABEL_2 → Positive
"""

from __future__ import annotations

import logging
from typing import Any

import psycopg2
from psycopg2.extras import execute_values

from db import get_db_connection, pick_content

logger = logging.getLogger(__name__)

MODEL_NAME = "cardiffnlp/twitter-roberta-base-sentiment-latest"

# HuggingFace label → human-readable label
LABEL_MAP: dict[str, str] = {
    "LABEL_0": "Negative",
    "LABEL_1": "Neutral",
    "LABEL_2": "Positive",
    # Some versions of this model return these directly
    "negative": "Negative",
    "neutral": "Neutral",
    "positive": "Positive",
}


def load_pipeline():
    """Lazy-load the HuggingFace sentiment pipeline."""
    from transformers import pipeline  # heavy import — keep lazy

    logger.info("Loading sentiment model: %s", MODEL_NAME)
    return pipeline(
        "sentiment-analysis",
        model=MODEL_NAME,
        tokenizer=MODEL_NAME,
        truncation=True,
        max_length=512,
        top_k=1,
    )


def normalise_label(raw_label: str) -> str:
    """
    Normalise a raw HuggingFace label to Positive / Neutral / Negative.

    Raises ValueError for unrecognised labels so callers can handle gracefully.
    """
    normalised = LABEL_MAP.get(raw_label) or LABEL_MAP.get(raw_label.lower())
    if normalised is None:
        raise ValueError(f"Unknown sentiment label: {raw_label!r}")
    return normalised


def analyse_text(pipe: Any, text: str) -> dict:
    """
    Run sentiment analysis on a single piece of text.

    Returns dict with 'label' (Positive/Neutral/Negative) and 'score' (float).
    Falls back to Neutral / 0.333 if inference fails.
    """
    text = (text or "").strip()
    if not text:
        return {"label": "Neutral", "score": 0.333}

    try:
        result = pipe(text)
        # pipeline returns [[{label, score}]] or [{label, score}]
        if isinstance(result, list) and isinstance(result[0], list):
            result = result[0]
        top = result[0]
        label = normalise_label(top["label"])
        score = float(top["score"])
        return {"label": label, "score": score}
    except Exception as exc:
        logger.warning("Sentiment inference failed for text snippet: %s — %s", text[:80], exc)
        return {"label": "Neutral", "score": 0.333}


def _fetch_unprocessed_articles(conn: psycopg2.extensions.connection) -> list[tuple[int, str, str]]:
    """Return (id, title, full_text) for articles not yet in raw_sentiment."""
    sql = """
        SELECT a.id, a.title, COALESCE(a.full_text, '') AS full_text
        FROM raw_articles a
        LEFT JOIN raw_sentiment s ON s.article_id = a.id
        WHERE s.id IS NULL
        ORDER BY a.id
    """
    with conn.cursor() as cur:
        cur.execute(sql)
        return cur.fetchall()


def _insert_sentiment_batch(
    conn: psycopg2.extensions.connection,
    rows: list[tuple[int, str, float, str]],
) -> None:
    """Bulk-insert (article_id, label, score, model_version) into raw_sentiment."""
    sql = """
        INSERT INTO raw_sentiment (article_id, label, score, model_version)
        VALUES %s
        ON CONFLICT DO NOTHING
    """
    with conn.cursor() as cur:
        execute_values(cur, sql, rows)
    conn.commit()


def run_sentiment_analysis() -> dict:
    """
    Main entry point called by Airflow task.

    Fetches all unprocessed articles, runs sentiment, writes results.
    """
    conn = get_db_connection()
    unprocessed = _fetch_unprocessed_articles(conn)

    if not unprocessed:
        conn.close()
        logger.info("No unprocessed articles for sentiment analysis")
        return {"processed": 0, "skipped": 0}

    pipe = load_pipeline()
    batch: list[tuple[int, str, float, str]] = []
    processed = 0

    for article_id, title, full_text in unprocessed:
        content = pick_content(full_text, title)
        result = analyse_text(pipe, content)
        batch.append((article_id, result["label"], result["score"], MODEL_NAME))
        processed += 1

        # Flush every 50 rows to avoid large transactions
        if len(batch) >= 50:
            _insert_sentiment_batch(conn, batch)
            batch.clear()

    if batch:
        _insert_sentiment_batch(conn, batch)

    conn.close()
    summary = {"processed": processed}
    logger.info("Sentiment analysis complete: %s", summary)
    return summary


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    from dotenv import load_dotenv
    load_dotenv()
    print(run_sentiment_analysis())
