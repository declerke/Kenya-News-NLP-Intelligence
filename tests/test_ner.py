"""
Tests for Named Entity Recognition module (src/ner.py).
Covers entity extraction, label filtering, and deduplication.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from ner import (
    extract_entities,
    ENTITY_LABELS_OF_INTEREST,
)


def _make_nlp_with_entities(entity_list: list[tuple[str, str, int, int]]):
    """
    Build a mock spaCy nlp object that returns the given entities.

    entity_list: list of (text, label_, start_char, end_char)
    """
    mock_ent_objects = []
    for text, label, start, end in entity_list:
        ent = MagicMock()
        ent.text = text
        ent.label_ = label
        ent.start_char = start
        ent.end_char = end
        mock_ent_objects.append(ent)

    mock_doc = MagicMock()
    mock_doc.ents = mock_ent_objects

    mock_nlp = MagicMock()
    mock_nlp.return_value = mock_doc
    return mock_nlp


class TestExtractEntities:
    def test_extracts_person_entity(self):
        nlp = _make_nlp_with_entities([("William Ruto", "PERSON", 0, 12)])
        result = extract_entities(nlp, "William Ruto signed the bill today.")
        assert len(result) == 1
        assert result[0]["entity_text"] == "William Ruto"
        assert result[0]["entity_label"] == "PERSON"

    def test_extracts_org_entity(self):
        nlp = _make_nlp_with_entities([("Safaricom", "ORG", 5, 14)])
        result = extract_entities(nlp, "About Safaricom's latest results.")
        assert result[0]["entity_label"] == "ORG"

    def test_extracts_gpe_entity(self):
        nlp = _make_nlp_with_entities([("Nairobi", "GPE", 0, 7)])
        result = extract_entities(nlp, "Nairobi County budget passes.")
        assert result[0]["entity_label"] == "GPE"

    def test_filters_out_cardinal_label(self):
        """CARDINAL entities are not in ENTITY_LABELS_OF_INTEREST and must be excluded."""
        nlp = _make_nlp_with_entities([
            ("2025", "CARDINAL", 0, 4),
            ("Kenya", "GPE", 5, 10),
        ])
        result = extract_entities(nlp, "2025 Kenya budget.")
        labels = [r["entity_label"] for r in result]
        assert "CARDINAL" not in labels
        assert "GPE" in labels

    def test_deduplicates_same_entity(self):
        """The same entity text+label pair should appear only once."""
        nlp = _make_nlp_with_entities([
            ("Nairobi", "GPE", 0, 7),
            ("Nairobi", "GPE", 20, 27),
        ])
        result = extract_entities(nlp, "Nairobi protests. Second mention of Nairobi.")
        gpe_results = [r for r in result if r["entity_text"] == "Nairobi"]
        assert len(gpe_results) == 1

    def test_empty_text_returns_empty_list(self):
        nlp = MagicMock()
        result = extract_entities(nlp, "")
        assert result == []
        nlp.assert_not_called()

    def test_short_entity_text_filtered(self):
        """Entities with text shorter than 2 chars are excluded."""
        nlp = _make_nlp_with_entities([("X", "ORG", 0, 1)])
        result = extract_entities(nlp, "X is an org.")
        assert result == []

    def test_numeric_entity_text_filtered(self):
        """Entities that are purely digits are excluded."""
        nlp = _make_nlp_with_entities([("123", "GPE", 0, 3)])
        result = extract_entities(nlp, "123 km away.")
        assert result == []

    def test_nlp_exception_returns_empty_list(self):
        """If spaCy raises an exception, return empty list gracefully."""
        nlp = MagicMock(side_effect=RuntimeError("model load failed"))
        result = extract_entities(nlp, "Some article text.")
        assert result == []

    def test_entity_labels_of_interest_contains_key_labels(self):
        assert "PERSON" in ENTITY_LABELS_OF_INTEREST
        assert "ORG" in ENTITY_LABELS_OF_INTEREST
        assert "GPE" in ENTITY_LABELS_OF_INTEREST
