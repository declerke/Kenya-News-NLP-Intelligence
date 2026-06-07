"""
Tests for RSS ingestion logic (src/ingest.py).
Covers feed parsing, text extraction, and DB upsert logic.
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch, call

import pytest


# ─── Import module under test ─────────────────────────────────────────────────
from ingest import (
    parse_feed,
    upsert_articles,
    _parse_published,
    _extract_full_text,
    RSS_FEEDS,
)


class TestParseFeed:
    def test_parse_feed_returns_list(self, mock_feed_result):
        """parse_feed returns a list of article dicts."""
        with patch("ingest.feedparser.parse", return_value=mock_feed_result):
            result = parse_feed("Nation", "https://nation.africa/rss")
        assert isinstance(result, list)

    def test_parse_feed_extracts_title(self, mock_feed_result):
        """parse_feed strips whitespace from article titles."""
        with patch("ingest.feedparser.parse", return_value=mock_feed_result):
            result = parse_feed("Nation", "https://nation.africa/rss")
        assert len(result) == 1
        assert result[0]["title"] == "Kenya Parliament Passes New Finance Bill"

    def test_parse_feed_sets_source(self, mock_feed_result):
        """parse_feed correctly assigns source name to each article."""
        with patch("ingest.feedparser.parse", return_value=mock_feed_result):
            result = parse_feed("Business Daily", "https://businessdailyafrica.com/rss/")
        assert result[0]["source"] == "Business Daily"

    def test_parse_feed_skips_entries_without_url(self, mock_feed_result):
        """Entries without a link are skipped."""
        mock_feed_result.entries[0].link = None
        with patch("ingest.feedparser.parse", return_value=mock_feed_result):
            result = parse_feed("Nation", "https://nation.africa/rss")
        assert len(result) == 0

    def test_parse_feed_handles_bozo_with_no_entries(self):
        """A bozo feed with no entries returns empty list without raising."""
        bozo_feed = MagicMock()
        bozo_feed.bozo = True
        bozo_feed.entries = []
        bozo_feed.bozo_exception = Exception("bad feed")
        with patch("ingest.feedparser.parse", return_value=bozo_feed):
            result = parse_feed("Standard", "https://standardmedia.co.ke/rss/")
        assert result == []

    def test_parse_feed_url_included(self, mock_feed_result):
        """The article url field is the entry link."""
        with patch("ingest.feedparser.parse", return_value=mock_feed_result):
            result = parse_feed("Nation", "https://nation.africa/rss")
        assert result[0]["url"] == "https://nation.africa/kenya/news/parliament-finance-bill"


class TestParsePublished:
    def test_parse_published_from_published_parsed(self, sample_feed_entry):
        """Extracts datetime from published_parsed."""
        dt = _parse_published(sample_feed_entry)
        assert isinstance(dt, datetime)
        assert dt.year == 2025
        assert dt.month == 6
        assert dt.day == 10

    def test_parse_published_falls_back_to_updated_parsed(self, sample_feed_entry):
        """Falls back to updated_parsed when published_parsed is None."""
        sample_feed_entry.published_parsed = None
        sample_feed_entry.updated_parsed = (2025, 6, 11, 8, 0, 0, 0, 0, 0)
        dt = _parse_published(sample_feed_entry)
        assert dt is not None
        assert dt.day == 11

    def test_parse_published_returns_none_when_both_missing(self, sample_feed_entry):
        """Returns None when no date fields are available."""
        sample_feed_entry.published_parsed = None
        sample_feed_entry.updated_parsed = None
        assert _parse_published(sample_feed_entry) is None


class TestExtractFullText:
    def test_extract_prefers_content_over_summary(self, sample_feed_entry):
        """Uses content[0].value when available."""
        text = _extract_full_text(sample_feed_entry)
        assert "Detailed content" in text

    def test_extract_falls_back_to_summary(self, sample_feed_entry_no_content):
        """Falls back to summary when content is empty."""
        text = _extract_full_text(sample_feed_entry_no_content)
        assert "NSE closed" in text

    def test_extract_returns_empty_string_on_missing(self):
        """Returns empty string when neither content nor summary exists."""
        entry = MagicMock(spec=[])  # no attributes at all
        text = _extract_full_text(entry)
        assert text == ""


class TestUpsertArticles:
    def test_upsert_articles_returns_zero_for_empty_list(self, mock_db_conn):
        """upsert_articles returns 0 when given an empty list."""
        conn, _ = mock_db_conn
        result = upsert_articles(conn, [])
        assert result == 0

    def test_upsert_articles_calls_commit(self, mock_db_conn, sample_articles):
        """upsert_articles commits the transaction after inserting."""
        conn, cursor = mock_db_conn
        cursor.rowcount = len(sample_articles)
        with patch("ingest.execute_values"):
            upsert_articles(conn, sample_articles)
        conn.commit.assert_called_once()

    def test_rss_feeds_has_five_sources(self):
        """RSS_FEEDS constant contains exactly 5 working sources."""
        assert len(RSS_FEEDS) == 5
        assert "KBC" in RSS_FEEDS
        assert "Capital FM" in RSS_FEEDS
        assert "Nairobi Wire" in RSS_FEEDS
        assert "Kenya News Agency" in RSS_FEEDS
        assert "Kahawa Tungu" in RSS_FEEDS
