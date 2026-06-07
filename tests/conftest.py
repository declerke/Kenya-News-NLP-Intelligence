"""
Shared pytest fixtures for Kenya News NLP Intelligence tests.
"""

from __future__ import annotations

import sys
import os
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

# ─── Ensure src/ is on the path ───────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))


# ─── Sample RSS feed data ─────────────────────────────────────────────────────

@pytest.fixture
def sample_feed_entry():
    """A mock feedparser entry object."""
    entry = MagicMock()
    entry.title = "  Kenya Parliament Passes New Finance Bill  "
    entry.link = "https://nation.africa/kenya/news/parliament-finance-bill"
    entry.published_parsed = (2025, 6, 10, 9, 30, 0, 0, 0, 0)
    entry.updated_parsed = None
    entry.summary = "Parliament passed the Finance Bill 2025 amid public protests in Nairobi."
    entry.content = [{"value": "Detailed content about the Finance Bill passed by Parliament."}]
    return entry


@pytest.fixture
def sample_feed_entry_no_content():
    """A mock feedparser entry with only a summary."""
    entry = MagicMock()
    entry.title = "Business Daily Market Update"
    entry.link = "https://businessdailyafrica.com/markets/update-20250610"
    entry.published_parsed = (2025, 6, 10, 14, 0, 0, 0, 0, 0)
    entry.updated_parsed = None
    entry.summary = "NSE closed higher with gains in financial stocks."
    entry.content = []
    return entry


@pytest.fixture
def mock_feed_result(sample_feed_entry):
    """A mock feedparser.parse() result."""
    feed = MagicMock()
    feed.bozo = False
    feed.entries = [sample_feed_entry]
    return feed


@pytest.fixture
def sample_articles():
    """Pre-parsed article dicts ready for DB insertion."""
    from datetime import datetime, timezone
    return [
        {
            "source": "Nation",
            "title": "Kenya Economy Grows 5% in Q1",
            "url": "https://nation.africa/economy/q1-growth",
            "published_at": datetime(2025, 6, 10, 8, 0, 0, tzinfo=timezone.utc),
            "full_text": "Kenya's economy expanded by 5 percent in Q1 2025.",
        },
        {
            "source": "Standard",
            "title": "Nairobi County Budget Approved",
            "url": "https://standardmedia.co.ke/nairobi-budget",
            "published_at": datetime(2025, 6, 9, 12, 0, 0, tzinfo=timezone.utc),
            "full_text": "Nairobi County Assembly approved the 2025/2026 budget.",
        },
    ]


@pytest.fixture
def mock_db_conn():
    """A mock psycopg2 connection and cursor."""
    mock_cursor = MagicMock()
    mock_cursor.__enter__ = MagicMock(return_value=mock_cursor)
    mock_cursor.__exit__ = MagicMock(return_value=False)
    mock_cursor.fetchall = MagicMock(return_value=[])
    mock_cursor.rowcount = 2

    mock_conn = MagicMock()
    mock_conn.cursor = MagicMock(return_value=mock_cursor)
    mock_conn.commit = MagicMock()
    mock_conn.close = MagicMock()
    return mock_conn, mock_cursor
