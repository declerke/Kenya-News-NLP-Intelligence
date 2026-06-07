"""
Tests for database insert/upsert logic across all pipeline modules.
Uses mocked psycopg2 connections — no live DB required.
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch, call

import pytest

# ─── Ingest DB tests ──────────────────────────────────────────────────────────

from ingest import upsert_articles, ensure_schema


class TestUpsertArticlesDb:
    def test_empty_list_does_not_execute_sql(self, mock_db_conn):
        conn, cursor = mock_db_conn
        upsert_articles(conn, [])
        cursor.execute.assert_not_called()

    def test_upsert_commits_on_success(self, mock_db_conn, sample_articles):
        conn, cursor = mock_db_conn
        cursor.rowcount = 2
        with patch("ingest.execute_values"):
            upsert_articles(conn, sample_articles)
        conn.commit.assert_called_once()

    def test_upsert_returns_non_negative_count(self, mock_db_conn, sample_articles):
        conn, cursor = mock_db_conn
        cursor.rowcount = -1  # psycopg2 returns -1 for ON CONFLICT DO NOTHING with 0 inserts
        with patch("ingest.execute_values"):
            result = upsert_articles(conn, sample_articles)
        assert result >= 0

    def test_ensure_schema_executes_ddl(self, mock_db_conn):
        conn, cursor = mock_db_conn
        ensure_schema(conn)
        cursor.execute.assert_called_once()
        # DDL should contain key table names
        ddl_call = cursor.execute.call_args[0][0]
        assert "raw_articles" in ddl_call
        assert "raw_sentiment" in ddl_call
        assert "raw_entities" in ddl_call


# ─── Sentiment DB tests ───────────────────────────────────────────────────────

from sentiment import _insert_sentiment_batch, _fetch_unprocessed_articles


class TestSentimentDb:
    def test_insert_sentiment_batch_executes_values(self, mock_db_conn):
        conn, cursor = mock_db_conn
        rows = [(1, "Positive", 0.92), (2, "Negative", 0.87)]
        with patch("sentiment.execute_values") as mock_ev:
            _insert_sentiment_batch(conn, rows)
        mock_ev.assert_called_once()
        conn.commit.assert_called_once()

    def test_fetch_unprocessed_articles_executes_query(self, mock_db_conn):
        conn, cursor = mock_db_conn
        cursor.fetchall.return_value = [(1, "Test Title", "Test body")]
        result = _fetch_unprocessed_articles(conn)
        cursor.execute.assert_called_once()
        assert result == [(1, "Test Title", "Test body")]

    def test_fetch_unprocessed_articles_returns_empty_list(self, mock_db_conn):
        conn, cursor = mock_db_conn
        cursor.fetchall.return_value = []
        result = _fetch_unprocessed_articles(conn)
        assert result == []


# ─── NER DB tests ─────────────────────────────────────────────────────────────

from ner import _insert_entities_batch, _fetch_unprocessed_articles as ner_fetch_unprocessed


class TestNerDb:
    def test_insert_entities_batch_noop_for_empty(self, mock_db_conn):
        conn, cursor = mock_db_conn
        _insert_entities_batch(conn, [])
        cursor.execute.assert_not_called()

    def test_insert_entities_batch_calls_execute_values(self, mock_db_conn):
        conn, cursor = mock_db_conn
        rows = [(1, "William Ruto", "PERSON", 0, 12), (1, "Nairobi", "GPE", 20, 27)]
        with patch("ner.execute_values") as mock_ev:
            _insert_entities_batch(conn, rows)
        mock_ev.assert_called_once()
        conn.commit.assert_called_once()


# ─── Topics DB tests ──────────────────────────────────────────────────────────

from topics import _insert_topics_batch


class TestTopicsDb:
    def test_insert_topics_batch_noop_for_empty(self, mock_db_conn):
        conn, cursor = mock_db_conn
        _insert_topics_batch(conn, [])
        cursor.execute.assert_not_called()

    def test_insert_topics_batch_calls_execute_values(self, mock_db_conn):
        conn, cursor = mock_db_conn
        rows = [(1, "Politics", 0.75), (1, "Business", 0.15)]
        with patch("topics.execute_values") as mock_ev:
            _insert_topics_batch(conn, rows)
        mock_ev.assert_called_once()
        conn.commit.assert_called_once()
