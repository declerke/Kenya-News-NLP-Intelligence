"""
Integration-style tests for full pipeline flows.
Mocks all external I/O (DB, models, feeds) to verify orchestration logic.
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest


class TestIngestionPipeline:
    def test_run_ingestion_calls_each_feed(self):
        """run_ingestion fetches all 3 configured RSS feeds."""
        from ingest import run_ingestion, RSS_FEEDS

        mock_articles = [
            {
                "source": "Nation",
                "title": "Test Article",
                "url": "https://nation.africa/test",
                "published_at": datetime(2025, 6, 10, tzinfo=timezone.utc),
                "full_text": "Test content",
            }
        ]

        with patch("ingest.get_db_connection") as mock_db, \
             patch("ingest.ensure_schema"), \
             patch("ingest.parse_feed", return_value=mock_articles) as mock_parse, \
             patch("ingest.upsert_articles", return_value=1):

            mock_db.return_value = MagicMock()
            result = run_ingestion()

        assert mock_parse.call_count == len(RSS_FEEDS)
        assert result["total_fetched"] == len(RSS_FEEDS) * len(mock_articles)

    def test_run_ingestion_returns_correct_structure(self):
        """run_ingestion summary has expected keys."""
        from ingest import run_ingestion

        with patch("ingest.get_db_connection") as mock_db, \
             patch("ingest.ensure_schema"), \
             patch("ingest.parse_feed", return_value=[]), \
             patch("ingest.upsert_articles", return_value=0):

            mock_db.return_value = MagicMock()
            result = run_ingestion()

        assert "total_fetched" in result
        assert "total_inserted" in result
        assert "per_source" in result
        assert "run_at" in result


class TestSentimentPipeline:
    def test_run_sentiment_analysis_skips_when_no_articles(self):
        """run_sentiment_analysis returns early when no unprocessed articles."""
        from sentiment import run_sentiment_analysis

        with patch("sentiment.get_db_connection") as mock_db, \
             patch("sentiment._fetch_unprocessed_articles", return_value=[]):

            mock_db.return_value = MagicMock()
            result = run_sentiment_analysis()

        assert result["processed"] == 0

    def test_run_sentiment_analysis_processes_articles(self):
        """run_sentiment_analysis runs the pipeline on returned articles."""
        from sentiment import run_sentiment_analysis

        unprocessed = [(1, "Kenya Economy Grows", "GDP expanded 5%")]

        with patch("sentiment.get_db_connection") as mock_db, \
             patch("sentiment._fetch_unprocessed_articles", return_value=unprocessed), \
             patch("sentiment.load_pipeline") as mock_load, \
             patch("sentiment._insert_sentiment_batch"):

            mock_db.return_value = MagicMock()
            mock_pipe = MagicMock()
            mock_pipe.return_value = [[{"label": "LABEL_2", "score": 0.9}]]
            mock_load.return_value = mock_pipe

            result = run_sentiment_analysis()

        assert result["processed"] == 1


class TestNerPipeline:
    def test_run_ner_extraction_skips_when_no_articles(self):
        """run_ner_extraction returns early when no unprocessed articles."""
        from ner import run_ner_extraction

        with patch("ner.get_db_connection") as mock_db, \
             patch("ner._fetch_unprocessed_articles", return_value=[]):

            mock_db.return_value = MagicMock()
            result = run_ner_extraction()

        assert result["articles_processed"] == 0
        assert result["entities_extracted"] == 0


class TestTopicsPipeline:
    def test_run_topic_classification_skips_when_no_articles(self):
        """run_topic_classification returns early when no unprocessed articles."""
        from topics import run_topic_classification

        with patch("topics.get_db_connection") as mock_db, \
             patch("topics._fetch_unprocessed_articles", return_value=[]):

            mock_db.return_value = MagicMock()
            result = run_topic_classification()

        assert result["articles_processed"] == 0
        assert result["topic_rows_inserted"] == 0

    def test_run_topic_classification_inserts_one_row_per_category(self):
        """Each article produces one row per TOPIC_CATEGORIES item."""
        from topics import run_topic_classification, TOPIC_CATEGORIES

        unprocessed = [(1, "Health workers protest", "Nurses in Mombasa went on strike.")]

        with patch("topics.get_db_connection") as mock_db, \
             patch("topics._fetch_unprocessed_articles", return_value=unprocessed), \
             patch("topics._insert_topics_batch") as mock_insert:

            mock_db.return_value = MagicMock()
            result = run_topic_classification()

        assert result["topic_rows_inserted"] == len(TOPIC_CATEGORIES)
