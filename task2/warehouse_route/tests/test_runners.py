"""Tests for WarehouseRoute Kaggle open-weight and kbench runner interfaces."""

from notebooks.kaggle_frontier_benchmark import _select_frontier_models
from notebooks.kaggle_open_models import OPEN_MODEL_SPECS, _build_prompt


def test_frontier_model_selection() -> None:
    avail = ["meta/llama-3.2", "google/gemini-2.5-pro", "anthropic/claude-sonnet-4"]
    chosen = _select_frontier_models(avail, max_models=2)
    assert chosen == ["google/gemini-2.5-pro", "anthropic/claude-sonnet-4"]


def test_open_model_specs_and_prompt_builder() -> None:
    assert len(OPEN_MODEL_SPECS) == 3
    t = {"question": "What?", "c3_state": "STATE"}
    assert "text-only" in _build_prompt(t, "C0")
    assert "STATE" in _build_prompt(t, "C3")
    assert _build_prompt(t, "C1") == "What?"
