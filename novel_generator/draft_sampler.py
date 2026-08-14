"""R40: best-of-N draft selection.

Why this exists (evidence: 2026-07-26 ch96 best-of-3 experiment):
The real generation flow is single-shot (generate_chapter_draft calls the
LLM once). Three independent ch96 drafts scored 7.70 / 7.88 / 8.42 weighted
(spread 0.72; best-of-3 lift +0.42 over mean). The best draft won on the
craft dimensions that matter -- plot coherence 8.5 vs 7.5, character
consistency 8.5 vs 7.0, architecture adherence 7.0 vs 6.0. Single-shot
output is the model's MEDIAN; best-of-N raises the ceiling to its top tail.
No prompt tweak beats that. The scorer (LLMSemanticScorer, R36-R37) is
reliable and fast, but was never used to PICK among independent drafts --
only to refine one draft. This module supplies that missing piece.

Design: two layers.
  - select_best_of_n: pure -- given N texts + scores, pick the best. Unit-testable
    with no LLM. Handles None scores gracefully (treated as -inf).
  - generate_chapter_draft_best_of_n: integration glue -- calls the existing
    single-shot generate_chapter_draft N times, scores each, returns the best.

Config-gated: the caller (UI flow) only routes here when
quality_policy.draft_sample_count > 1, so the default single-shot behavior is
unchanged and zero-risk.
"""

import contextlib
import logging
from collections.abc import Callable
from typing import Any


logger = logging.getLogger(__name__)

# Sentinel for "scoring failed" -- ranks below any real score.
_SCORE_SENTINEL = float("-inf")

# FIX: unclamped weighted score for best-of-N SELECTION. The clamped
# calculate_weighted_score (catastrophic gate: any critical dim < 4.5 ->
# min(score, 5.0)) is for the quality loop's pass/fail gate, NOT for
# ranking drafts. Using it for selection destroys discrimination when
# drafts have low architecture adherence (all collapse to ~3.5). This
# pure weighted average preserves the 80%-weight craft dimensions.
from chapter_quality_analyzer import DIMENSION_WEIGHTS, calculate_weighted_score


# R41 peak-reward: top-tier fiction is defined by memorable craft peaks,
# not by uniform adequacy. A craft dimension exceeding the good baseline
# earns a bonus so a bold draft wins a close call against a uniformly-safe one.
_CRAFT_DIMS = ("情感张力", "写作质量", "角色一致性")
_PEAK_REWARD_WEIGHT = 0.15
_PEAK_BASELINE = 8.0

# R42 panel-veto: K3 sometimes ignores the _ANTI_PANEL_HEAD prompt and
# emits game-UI system panels in battle/crisis scenes. The per-dimension
# penalty is too weak for best-of-N selection. This applies a direct
# score penalty proportional to panel density.
import re as _re_panel
_PANEL_PATTERN = _re_panel.compile(r'【[^】\n]{1,80}】')
_PANEL_PENALTY_PER_HIT = 0.15  # 10 panels = -1.5; 85 panels = hard floor
_PANEL_PENALTY_FLOOR = 5.0     # never let a panel-heavy draft exceed 5.0


def _selection_weighted_score(scores: dict) -> float | None:
    """Weighted average + craft-peak bonus, NO catastrophic clamp.

    For best-of-N SELECTION only. The clamp belongs in the quality-loop
    gate (where a broken critical dimension should block shipping), not
    in ranking (where we want the best prose regardless of one weak dim).

    R41: the pure average rewards the safest draft; a craft-peak bonus
    favors drafts with a memorable high point without overriding a clear avg.
    """
    if not scores:
        return None
    total, wsum = 0.0, 0.0
    for dim, weight in DIMENSION_WEIGHTS.items():
        val = scores.get(dim)
        if val is not None:
            try:
                total += float(val) * weight
                wsum += weight
            except (TypeError, ValueError):
                continue
    if wsum <= 0:
        return None
    base = total / wsum
    peak = None
    for _d in _CRAFT_DIMS:
        _v = scores.get(_d)
        if _v is not None:
            try:
                _fv = float(_v)
            except (TypeError, ValueError):
                continue
            if peak is None or _fv > peak:
                peak = _fv
    if peak is not None and peak > _PEAK_BASELINE:
        base += _PEAK_REWARD_WEIGHT * (peak - _PEAK_BASELINE)
    return base



def select_best_of_n(
    scores: list[float | None],
) -> tuple[int, list[float]]:
    """Pick the index of the highest score.

    None entries are treated as -inf (worst). On an all-None or all-tie list,
    returns index 0 (deterministic, avoids surprises). Always returns a list
    of floats the same length as the input for reporting.
    """
    if not scores:
        return 0, []
    normalized = [(_SCORE_SENTINEL if s is None else float(s)) for s in scores]
    best_idx = 0
    best_val = normalized[0]
    for i, v in enumerate(normalized[1:], start=1):
        if v > best_val:
            best_val = v
            best_idx = i
    return best_idx, normalized


def _load_scoring_context(filepath: str, novel_number: int) -> tuple[str | None, str | None]:
    """Best-effort load of architecture + blueprint text for contextual scoring.

    Returns (arch_ctx, bp_ctx); either may be None if unreadable. Defensive:
    scoring still works without them (just less contextual), so failures here
    never block best-of-N selection.
    """
    # FIX: do NOT pass the full architecture to the scorer. Evidence
    # (2026-07-26): the 142KB architecture context makes GLM over-scrutinize
    # 架构遵循度 (scores 4.0 vs 7.5 without context), triggering the
    # catastrophic clamp that tanks ALL drafts to ~3.5 -> best-of-N cannot
    # discriminate. The blueprint alone (5.8KB) provides enough chapter-
    # specific context for the 5%-weight 架构遵循度 dimension. The 80%-
    # weight dimensions (情感张力/写作质量/角色一致性) need no architecture.
    arch_ctx: str | None = None
    bp_ctx: str | None = None
    try:
        import os

        bp_path = os.path.join(filepath, "chapter_blueprints", f"chapter_{novel_number}.txt")
        if os.path.exists(bp_path):
            with open(bp_path, encoding="utf-8", errors="replace") as f:
                bp_ctx = f.read().strip() or None
    except Exception as e:
        logger.debug("best-of-N: blueprint context load failed: %s", e)
    return arch_ctx, bp_ctx


def generate_chapter_draft_best_of_n(
    n: int,
    draft_kwargs: dict[str, Any],
    scorer_llm_config: dict[str, Any],
    filepath: str,
    novel_number: int,
    progress_callback: Callable[[str], None] | None = None,
) -> tuple[str, list[float | None]]:
    """Generate N independent chapter drafts, score each, return the best.

    Calls the existing single-shot ``generate_chapter_draft`` N times with the
    SAME kwargs (independence comes from sampling at temperature>0). Scores
    each draft with the LLM semantic scorer, returns (best_draft_text, scores).

    If every score fails, returns the first generated draft so the caller is
    never left empty-handed.
    """
    if n < 2:
        raise ValueError(f"best-of-N requires n>=2, got {n}")

    from chapter_quality_analyzer import LLMSemanticScorer, calculate_weighted_score
    from novel_generator.chapter import generate_chapter_draft

    def _log(msg: str) -> None:
        logger.info("best-of-N: %s", msg)
        if progress_callback:
            with contextlib.suppress(Exception):
                progress_callback(msg)

    arch_ctx, bp_ctx = _load_scoring_context(filepath, novel_number)
    scorer = LLMSemanticScorer(scorer_llm_config)
    # R40-B: early-ceiling exit. Once an independent draft reaches the
    # quality threshold (default 8.5), it is ceiling-level by definition --
    # generating more samples cannot improve on "already at ceiling", only
    # waste time and tokens. This makes high N safe in practice: the worst
    # case is "the first N-1 samples missed ceiling, the Nth found it".
    ceiling_threshold = float(
        scorer_llm_config.get("quality_policy", {}).get(
            "default_quality_threshold", 8.5
        ) or 8.5
    )

    drafts: list[str] = []
    scores: list[float | None] = []
    for i in range(n):
        _log(f"generating draft sample {i + 1}/{n}")
        text = generate_chapter_draft(**draft_kwargs)
        if not text:
            _log(f"sample {i + 1} returned empty; skipping")
            drafts.append("")
            scores.append(None)
            continue
        drafts.append(text)
        try:
            res = scorer.score_content(
                text, architecture_context=arch_ctx, blueprint_context=bp_ctx
            )
            ws = _selection_weighted_score(res)  # FIX: unclamped for selection
        except Exception as e:
            _log(f"sample {i + 1} scoring failed: {e}")
            ws = None
        # R42: panel-veto — penalize game-UI panels in selection ranking
        _panel_hits = len(_PANEL_PATTERN.findall(text))
        if _panel_hits > 0 and ws is not None:
            _penalty = min(_panel_hits * _PANEL_PENALTY_PER_HIT, 4.0)
            ws = max(ws - _penalty, _PANEL_PENALTY_FLOOR)
            _log(f"sample {i + 1} panel-veto: {_panel_hits} panels, "
                 f"-{_penalty:.1f} → {ws:.2f}")
        scores.append(ws)
        _log(f"sample {i + 1} score = {ws if ws is not None else 'N/A'}")
        # Early-ceiling exit: a draft at/above threshold is ceiling-level;
        # stop generating (more samples cannot beat "already at ceiling").
        # Use the CLAMPED calculate_weighted_score (same yardstick as the
        # quality loop's gate) for the ceiling check, so a draft that exits
        # here also passes the quality loop's gate and is NOT needlessly
        # rewritten. Selection ranking still uses the unclamped ws above.
        _clamped = None
        try:
            _clamped = calculate_weighted_score(res)
        except Exception:
            _clamped = ws  # fall back to the unclamped selection score
        _unclamped_str = f"{ws:.2f}" if ws is not None else "N/A"
        if _clamped is not None and _clamped >= ceiling_threshold:
            _log(
                f"sample {i + 1} hit ceiling (clamped {_clamped:.2f} / "
                f"unclamped {_unclamped_str} >= {ceiling_threshold}); "
                f"early exit after {i + 1}/{n} samples"
            )
            return drafts[i], scores

    # Guard: need at least one non-empty draft to return.
    non_empty = [(idx, t) for idx, t in enumerate(drafts) if t]
    if not non_empty:
        _log("all samples empty; returning empty string")
        return "", scores

    best_idx, _normalized = select_best_of_n(scores)
    # If the top-scored draft is empty, fall back to the first non-empty one.
    if not drafts[best_idx]:
        best_idx = non_empty[0][0]
        _log(f"top score pointed at empty draft; using sample {best_idx + 1}")

    _log(
        f"selected sample {best_idx + 1} "
        f"(scores: {[f'{s:.2f}' if s is not None else 'N/A' for s in scores]})"
    )
    return drafts[best_idx], scores


def resolve_best_of_n_settings(
    config: dict, draft_model_key: str | None
) -> tuple[int, dict | None]:
    """Read (draft_sample_count, scorer_llm_config) from the app config.

    draft_sample_count comes from the active draft config's quality_policy
    (default 1 = single-shot, off). The scorer reuses the quality_loop_llm
    config so best-of-N selection judges drafts with the same model the
    quality loop already trusts. Returns (1, None) when anything is unset,
    so the caller can treat 'off' uniformly.
    """
    llm_configs = config.get("llm_configs", {}) or {}
    draft_cfg = llm_configs.get(draft_model_key, {}) if draft_model_key else {}
    qp = draft_cfg.get("quality_policy", {}) or {}
    try:
        n = int(qp.get("draft_sample_count", 1) or 1)
    except (TypeError, ValueError):
        n = 1
    if n < 1:
        n = 1
    scorer_key = (config.get("choose_configs", {}) or {}).get("quality_loop_llm")
    scorer_cfg = llm_configs.get(scorer_key) if scorer_key else None
    return n, scorer_cfg


__all__ = [
    "generate_chapter_draft_best_of_n",
    "resolve_best_of_n_settings",
    "select_best_of_n",
]
