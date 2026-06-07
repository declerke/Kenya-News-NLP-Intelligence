"""
Named Entity Recognition module for Kenya News NLP Intelligence.

Uses spaCy en_core_web_sm to extract PERSON, ORG, and GPE entities
from article text and stores them in raw_entities.
"""

from __future__ import annotations

import logging
from typing import Any

import psycopg2
from psycopg2.extras import execute_values

from db import get_db_connection, pick_content

logger = logging.getLogger(__name__)

ENTITY_LABELS_OF_INTEREST = {"PERSON", "ORG", "GPE", "FAC", "LOC", "NORP"}


def load_nlp_model():
    """Lazy-load the spaCy model."""
    import spacy
    logger.info("Loading spaCy model: en_core_web_sm")
    return spacy.load("en_core_web_sm")


def extract_entities(nlp: Any, text: str) -> list[dict]:
    """
    Run spaCy NER on text.

    Returns a list of dicts: {entity_text, entity_label, start_char, end_char}.
    Only PERSON, ORG, GPE (and related) entity types are returned.
    Deduplication is NOT done here — the DB stores all occurrences.
    """
    text = (text or "").strip()
    if not text:
        return []

    try:
        doc = nlp(text[:100_000])  # spaCy has a practical limit on very long texts
        entities = []
        seen: set[tuple[str, str]] = set()

        for ent in doc.ents:
            if ent.label_ not in ENTITY_LABELS_OF_INTEREST:
                continue
            # Skip very short or purely numeric entities
            entity_text = ent.text.strip()
            if len(entity_text) < 2 or entity_text.isdigit():
                continue
            key = (entity_text.lower(), ent.label_)
            if key in seen:
                continue
            seen.add(key)
            entities.append(
                {
                    "entity_text": entity_text,
                    "entity_label": ent.label_,
                    "start_char": ent.start_char,
                    "end_char": ent.end_char,
                }
            )
        return entities

    except Exception as exc:
        logger.warning("NER failed for text snippet: %s — %s", text[:80], exc)
        return []


def _fetch_unprocessed_articles(conn: psycopg2.extensions.connection) -> list[tuple[int, str, str]]:
    """Return (id, title, full_text) for articles not yet in raw_entities."""
    sql = """
        SELECT a.id, a.title, COALESCE(a.full_text, '') AS full_text
        FROM raw_articles a
        LEFT JOIN raw_entities e ON e.article_id = a.id
        WHERE e.id IS NULL
        ORDER BY a.id
    """
    with conn.cursor() as cur:
        cur.execute(sql)
        return cur.fetchall()


def _insert_entities_batch(
    conn: psycopg2.extensions.connection,
    rows: list[tuple[int, str, str, int, int]],
) -> None:
    """Bulk-insert (article_id, entity_text, entity_label, start_char, end_char)."""
    if not rows:
        return
    sql = """
        INSERT INTO raw_entities (article_id, entity_text, entity_label, start_char, end_char)
        VALUES %s
    """
    with conn.cursor() as cur:
        execute_values(cur, sql, rows)
    conn.commit()


def run_ner_extraction() -> dict:
    """
    Main entry point called by Airflow task.

    Fetches all unprocessed articles, runs NER, writes results.
    """
    conn = get_db_connection()
    unprocessed = _fetch_unprocessed_articles(conn)

    if not unprocessed:
        conn.close()
        logger.info("No unprocessed articles for NER extraction")
        return {"articles_processed": 0, "entities_extracted": 0}

    nlp = load_nlp_model()
    batch: list[tuple] = []
    articles_processed = 0
    entities_total = 0

    for article_id, title, full_text in unprocessed:
        content = pick_content(full_text, title)
        entities = extract_entities(nlp, content)

        for ent in entities:
            batch.append(
                (
                    article_id,
                    ent["entity_text"],
                    ent["entity_label"],
                    ent["start_char"],
                    ent["end_char"],
                )
            )

        articles_processed += 1
        entities_total += len(entities)

        if len(batch) >= 200:
            _insert_entities_batch(conn, batch)
            batch.clear()

    if batch:
        _insert_entities_batch(conn, batch)

    conn.close()
    summary = {"articles_processed": articles_processed, "entities_extracted": entities_total}
    logger.info("NER extraction complete: %s", summary)
    return summary


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    from dotenv import load_dotenv
    load_dotenv()
    print(run_ner_extraction())
