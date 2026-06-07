"""
Tests for sentiment analysis module (src/sentiment.py).
Covers label normalisation, inference wrapper, and DB write logic.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from sentiment import (
    normalise_label,
    analyse_text,
    LABEL_MAP,
    MODEL_NAME,
)


class TestNormaliseLabel:
    def test_label_0_maps_to_negative(self):
        assert normalise_label("LABEL_0") == "Negative"

    def test_label_1_maps_to_neutral(self):
        assert normalise_label("LABEL_1") == "Neutral"

    def test_label_2_maps_to_positive(self):
        assert normalise_label("LABEL_2") == "Positive"

    def test_lowercase_positive_accepted(self):
        assert normalise_label("positive") == "Positive"

    def test_lowercase_negative_accepted(self):
        assert normalise_label("negative") == "Negative"

    def test_unknown_label_raises_value_error(self):
        with pytest.raises(ValueError):
            normalise_label("LABEL_99")

    def test_empty_label_raises_value_error(self):
        with pytest.raises(ValueError):
            normalise_label("")


class TestAnalyseText:
    def _make_pipe(self, label: str, score: float):
        """Return a mock pipeline that returns a specific label/score."""
        mock_pipe = MagicMock()
        mock_pipe.return_value = [[{"label": label, "score": score}]]
        return mock_pipe

    def test_analyse_positive_text(self):
        pipe = self._make_pipe("LABEL_2", 0.91)
        result = analyse_text(pipe, "Kenya economy grows strongly.")
        assert result["label"] == "Positive"
        assert abs(result["score"] - 0.91) < 1e-6

    def test_analyse_negative_text(self):
        pipe = self._make_pipe("LABEL_0", 0.85)
        result = analyse_text(pipe, "Floods devastate communities in Western Kenya.")
        assert result["label"] == "Negative"
        assert result["score"] > 0.5

    def test_analyse_neutral_text(self):
        pipe = self._make_pipe("LABEL_1", 0.70)
        result = analyse_text(pipe, "Parliament held its regular session today.")
        assert result["label"] == "Neutral"

    def test_empty_text_returns_neutral_fallback(self):
        pipe = MagicMock()
        result = analyse_text(pipe, "")
        assert result["label"] == "Neutral"
        assert result["score"] == pytest.approx(0.333, abs=1e-3)
        pipe.assert_not_called()

    def test_whitespace_only_text_returns_fallback(self):
        pipe = MagicMock()
        result = analyse_text(pipe, "   \t\n  ")
        assert result["label"] == "Neutral"
        pipe.assert_not_called()

    def test_inference_exception_returns_neutral_fallback(self):
        pipe = MagicMock(side_effect=RuntimeError("CUDA OOM"))
        result = analyse_text(pipe, "Some article text here.")
        assert result["label"] == "Neutral"
        assert result["score"] == pytest.approx(0.333, abs=1e-3)

    def test_model_name_constant_is_correct(self):
        assert MODEL_NAME == "cardiffnlp/twitter-roberta-base-sentiment-latest"

    def test_pipeline_returns_flat_list_format(self):
        """Handle pipeline returning [{label, score}] instead of [[{label, score}]]."""
        pipe = MagicMock()
        pipe.return_value = [{"label": "LABEL_2", "score": 0.88}]
        result = analyse_text(pipe, "Great news for Kenya.")
        assert result["label"] == "Positive"
