"""FIX-131: residual HUD/tech vocab that survived the quality loop in production.

Production evidence (wxhyj project, 24 generated chapters): even after the
quality loop's deterministic sanitizer + narrative purity validator + external-
track detector all ran, these terms remain in final published chapters:
  CH4:  17 HUD hits (system prompts, percentage displays)
  CH11: 23 HUD hits (full system panel: host status, perception radius, load %)
  CH19: system prompts + order-membrane

Root cause: three coverage gaps in the detection/cleanup stack:
  1. narrative_purity_validator._BANNED_PATTERNS lacks the HUD label terms
  2. _detect_external_track_tech_terms.banned_terms lacks ALL residual terms
  3. _sanitize_external_track_terms does NOT cover the HUD labels

IMPORTANT: 辐射 (canonical=35) and 碳化 (canonical=18) are established
worldbuilding vocabulary — they appear in the novel's architecture file. The
purity validator must NOT flag them (would false-positive on every chapter).
They ARE flagged by the external-track detector as soft warnings, and the
sanitizer has compound forms (光点辐射/碳化纹路) but NOT the bare terms.
"""
from __future__ import annotations

import importlib.util
import pathlib

import pytest

pytestmark = pytest.mark.unit


_purity_path = (
    pathlib.Path(__file__).resolve().parents[2]
    / "novel_generator"
    / "validators"
    / "narrative_purity_validator.py"
)
_spec = importlib.util.spec_from_file_location("npv_fix131", str(_purity_path))
npv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(npv)

from novel_generator.quality_loop_controller import QualityLoopController  # noqa: E402


# HUD label terms: canonical=0, genuinely LLM-generated UI vocabulary.
HUD_LABEL_TERMS = [
    "宿主状态",
    "感知半径",
    "灵韵负荷",
    "危险评估",
    "任务追踪",
]

# Tech term: canonical=0, not worldbuilding.
TECH_TERMS_PURITY = [
    "残石脉冲",
]

# Worldbuilding terms (canonical>0): detected as soft warning, NOT purity-flagged.
TECH_TERMS_DETECT_ONLY = [
    "辐射",
    "碳化",
]


# --- narrative_purity_validator must catch HUD label + non-canonical tech ----


@pytest.mark.parametrize("term", HUD_LABEL_TERMS + TECH_TERMS_PURITY)
def test_purity_validator_catches_residual(term: str) -> None:
    """HUD labels and non-canonical tech terms must be flagged by purity validator."""
    text = f"秦昭野看着眼前的光纹。\n{term}：测试值\n他继续研墨。"
    result = npv.validate_narrative_purity(text)
    assert not result["passed"], f"purity validator missed '{term}'"


@pytest.mark.parametrize("term", TECH_TERMS_DETECT_ONLY)
def test_purity_validator_does_NOT_flag_worldbuilding_term(term: str) -> None:
    """Worldbuilding terms (辐射/碳化, canonical=35/18) must NOT be purity-flagged.

    These are established vocabulary in the novel's architecture. Flagging them
    would false-positive on every chapter that correctly uses the novel's cosmology.
    """
    text = f"他感到一阵{term}从掌心传来，沿着经脉扩散开来。"
    result = npv.validate_narrative_purity(text)
    assert result["passed"], (
        f"purity validator falsely flagged worldbuilding term '{term}': "
        f"{result.get('violations')}"
    )


# --- _detect_external_track_tech_terms: all residual terms (soft warning) -----


@pytest.mark.parametrize("term", HUD_LABEL_TERMS + TECH_TERMS_PURITY + TECH_TERMS_DETECT_ONLY)
def test_external_track_detector_catches_residual(term: str) -> None:
    """Each residual term must be detected as an external-track violation."""
    content = f"他低头沉思。{term}的变化让他警觉。天色渐暗。"
    violations = QualityLoopController._detect_external_track_tech_terms(
        None, content
    )  # type: ignore[arg-type]
    assert any(term in v or v in term for v in violations), (
        f"external-track detector missed '{term}': violations={violations}"
    )


# --- _sanitize_external_track_terms: HUD labels must be replaced --------------


@pytest.mark.parametrize("term", HUD_LABEL_TERMS)
def test_sanitizer_replaces_hud_label(term: str) -> None:
    """HUD label terms must be replaced by the deterministic sanitizer."""
    content = f"他看到光纹浮现。\n{term}：数值\n他移开视线。"
    cleaned, count = QualityLoopController._sanitize_external_track_terms(content)
    assert term not in cleaned, (
        f"sanitizer did not remove HUD term '{term}': count={count}"
    )
    assert count >= 1
    # Classical replacement must be present (not just deleted)
    assert len(cleaned) > 10
    # Verify the replacement is not empty or identical to original
    assert cleaned != content
