"""
Tests for topic classification module (src/topics.py).
Covers keyword-based output structure, scoring behaviour, and constant validation.
"""

from __future__ import annotations

import pytest

from topics import (
    classify_text,
    TOPIC_CATEGORIES,
)


class TestClassifyText:
    def test_returns_list_of_dicts(self):
        result = classify_text("Parliament debates new education policy.")
        assert isinstance(result, list)
        assert all(isinstance(r, dict) for r in result)

    def test_result_has_correct_keys(self):
        result = classify_text("Health workers strike in Mombasa.")
        assert "topic" in result[0]
        assert "confidence_score" in result[0]

    def test_result_count_matches_categories(self):
        """One result per topic category."""
        result = classify_text("Some news article text.")
        assert len(result) == len(TOPIC_CATEGORIES)

    def test_all_topics_appear_in_result(self):
        result = classify_text("Political news from Nairobi.")
        result_topics = {r["topic"] for r in result}
        assert result_topics == set(TOPIC_CATEGORIES)

    def test_confidence_scores_are_floats(self):
        result = classify_text("Technology startup launches in Nairobi.")
        for r in result:
            assert isinstance(r["confidence_score"], float)

    def test_scores_sum_to_one(self):
        result = classify_text("Parliament discusses health budget in Nairobi.")
        total = sum(r["confidence_score"] for r in result)
        assert abs(total - 1.0) < 0.001

    def test_results_sorted_descending(self):
        result = classify_text("Election results announced by IEBC.")
        scores = [r["confidence_score"] for r in result]
        assert scores == sorted(scores, reverse=True)

    def test_empty_text_returns_uniform_scores(self):
        """Empty text: all topics get only epsilon → uniform distribution."""
        result = classify_text("")
        assert len(result) == len(TOPIC_CATEGORIES)
        scores = [r["confidence_score"] for r in result]
        assert max(scores) - min(scores) < 0.001

    def test_title_weighting_boosts_matching_topic(self):
        """Title keywords should outweigh body keywords (3× weight)."""
        result_with_title = classify_text(
            "Some generic text with no sports keywords",
            title="Gor Mahia football match results",
        )
        result_no_title = classify_text(
            "Some generic text with no sports keywords",
        )
        sports_with = next(r["confidence_score"] for r in result_with_title if r["topic"] == "Sports")
        sports_without = next(r["confidence_score"] for r in result_no_title if r["topic"] == "Sports")
        assert sports_with > sports_without

    def test_topic_categories_count(self):
        """Exactly 8 topic categories are defined."""
        assert len(TOPIC_CATEGORIES) == 8

    def test_topic_categories_contains_expected(self):
        expected = {"Politics", "Business", "Health", "Technology", "Sports", "Crime", "Environment", "Education"}
        assert set(TOPIC_CATEGORIES) == expected
