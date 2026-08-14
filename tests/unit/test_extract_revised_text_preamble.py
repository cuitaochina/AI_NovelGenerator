import json
import logging
import re

from novel_generator.common import clean_llm_output
from novel_generator.quality_loop_controller import QualityLoopController


class _StubController:
    """Minimal stand-in to call _extract_revised_text without full config."""


def _make_controller():
    obj = _StubController()
    obj._extract_revised_text = QualityLoopController._extract_revised_text.__get__(obj, _StubController)
    obj._strip_freeform_preamble = QualityLoopController._strip_freeform_preamble.__get__(obj, _StubController)
    return obj


PREAMBLE_RESPONSE = (
    "作为一个金牌编辑，我仔细审阅了本章。主要问题在于：\n"
    "1. 情感张力不足，缺少两难困境\n"
    "2. 结尾钩子薄弱\n"
    "3. 角色对话过于直白\n\n"
    "我的修改思路是强化高潮冲突，并在结尾制造悬念。\n\n"
    "第十一章 山雨欲来\n\n"
    "林墨站在悬崖边缘，寒风卷起他的衣角。他握紧了手中的玉简，指节发白。\n"
    "身后传来脚步声，他没有回头。\n"
)


def test_extract_revised_text_strips_editor_preamble():
    """Free-form preamble (no JSON, no marker) must not contaminate chapter text."""
    ctrl = _make_controller()
    result = ctrl._extract_revised_text(PREAMBLE_RESPONSE)
    stripped = result.lstrip()
    assert stripped.startswith("第十一"), (
        "Expected chapter title at start, got: " + repr(stripped[:60])
    )
    assert "作为一个金牌编辑" not in result, "Editor preamble leaked into chapter text"
    assert "修改思路" not in result, "Editor rationale leaked into chapter text"


def test_extract_revised_text_keeps_pure_chapter():
    """A clean chapter response with no preamble must pass through unchanged."""
    ctrl = _make_controller()
    pure = "第十章 风起\n\n林墨握紧玉简，寒风刺骨。他望向远方的山门，心中已有决断。\n"
    result = ctrl._extract_revised_text(pure)
    assert result.lstrip().startswith("第十"), "Pure chapter mangled: " + repr(result[:60])


def test_extract_revised_text_keeps_midnarrative_chapter_reference():
    """A chapter reference embedded mid-narrative must not trigger preamble stripping."""
    ctrl = _make_controller()
    # "第十一章 旧事" appears mid-narrative as a recalled scene title, not a heading.
    narrative = (
        "林墨回想起与师父的那场对话。\n"
        "那是三个月前的事情了。\n"
        "第十一章 旧事\n"
        "他独自站在山门前，风很大。\n"
    )
    result = ctrl._extract_revised_text(narrative)
    # The opening narration must survive — preamble (pre-heading) is the lead-in here.
    assert "林墨回想起" in result, "Opening narration wrongly stripped as preamble"
