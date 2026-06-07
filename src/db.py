"""Shared database utilities for Kenya News NLP Intelligence."""

from __future__ import annotations

import os

import psycopg2


def get_db_connection() -> psycopg2.extensions.connection:
    return psycopg2.connect(
        host=os.environ.get("APP_DB_HOST", "localhost"),
        port=int(os.environ.get("APP_DB_PORT", 5432)),
        dbname=os.environ.get("APP_DB_NAME", "news_nlp"),
        user=os.environ.get("APP_DB_USER", "newsuser"),
        password=os.environ.get("APP_DB_PASSWORD", "newspassword"),
    )


def pick_content(full_text: str, title: str) -> str:
    """Return stripped full_text if non-empty, else title."""
    s = full_text.strip()
    return s if s else title
