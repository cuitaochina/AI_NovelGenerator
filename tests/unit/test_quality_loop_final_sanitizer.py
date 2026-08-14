# -*- coding: utf-8 -*-
"""FIX-126: Contract test for the final vocabulary sanitizer pass inside
execute_quality_loop.

The per-iteration sanitizer at line 1534 runs BEFORE the LLM rewrite, so a
chapter whose final compress/expand LLM step reintroduces tech terms would
ship dirty. The final sanitizer pass (FIX-126) runs on final_content after
all post-processing. This test pins its presence so the guard cannot be
silently removed.
"""
from __future__ import annotations

from pathlib import Path


def test_execute_quality_loop_runs_final_sanitizer_after_post_processing() -> None:
    src = (
        Path(__file__).resolve().parents[2]
        / "novel_generator"
        / "quality_loop_controller.py"
    ).read_text(encoding="utf-8")

    # Locate the FINAL (post-loop) score-floor evaluation. There are three
    # occurrences of _evaluate_final_score_floors: the method def, the in-loop
    # call, and the post-loop call. We need the post-loop one (the last call
    # before the return dict).
    needle = "final_floor_reasons, final_dimension_scores = self._evaluate_final_score_floors("
    floor_idx = src.rfind(needle)
    assert floor_idx != -1, "post-loop _evaluate_final_score_floors call not found"

    # The FIX-126 final sanitizer must appear BEFORE the score-floor eval
    # (i.e. it runs on final_content after compress/expand but before the
    # verdict is computed).
    fix126_idx = src.find("FIX-126: Final vocabulary sanitizer pass")
    assert fix126_idx != -1, "FIX-126 final sanitizer comment not found"
    assert fix126_idx < floor_idx, (
        "FIX-126 final sanitizer must run BEFORE _evaluate_final_score_floors "
        "so the score reflects the cleaned content"
    )

    # The sanitizer must actually call _sanitize_external_track_terms on
    # final_content in that block.
    block = src[fix126_idx:floor_idx]
    assert "_sanitize_external_track_terms(" in block, (
        "FIX-126 block must call _sanitize_external_track_terms on final_content"
    )
    assert "final_content = _final_sanitized" in block, (
        "FIX-126 block must assign the sanitized result back to final_content"
    )
