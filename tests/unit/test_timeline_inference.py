# FIX 68: timeline_manager._extract_relative_offset used a hardcoded keyword
# list out of sync with _extract_day_markers. "第X天/日" and "X日后" were
# matched by _extract_day_markers but dropped by the independent keyword list,
# leaving ~40% of chapters as "unknown" and disabling timeline consistency
# detection. Now _extract_relative_offset reuses _extract_day_markers.
import pytest

from novel_generator.timeline_manager import TimelineManager


def _make_mgr(tmp_path):
    return TimelineManager(str(tmp_path))


def test_extract_relative_offset_ditian(tmp_path):
    # "第三天" was previously dropped -> None. Now resolves to offset 3.
    mgr = _make_mgr(tmp_path)
    assert mgr._extract_relative_offset("闭关第三天，他终于...") == 3


def test_extract_relative_offset_ditian_one(tmp_path):
    # "第一天" -> offset 1
    mgr = _make_mgr(tmp_path)
    assert mgr._extract_relative_offset("入院第一天，众人...") == 1


def test_extract_relative_offset_rihou(tmp_path):
    # "三日后" was previously dropped -> None. Now resolves to offset 3.
    mgr = _make_mgr(tmp_path)
    assert mgr._extract_relative_offset("三日后，消息传来") == 3


def test_extract_relative_offset_santryzhouhou(tmp_path):
    # "三周后" (21 days) was in _extract_day_markers but missing from the
    # old keyword list. Now resolves.
    mgr = _make_mgr(tmp_path)
    assert mgr._extract_relative_offset("三周后，他出关") == 21


def test_extract_relative_offset_banyue_still_works(tmp_path):
    # Regression guard: old keyword markers still resolve.
    mgr = _make_mgr(tmp_path)
    assert mgr._extract_relative_offset("半月之后") == 15


def test_extract_relative_offset_yueri(tmp_path):
    mgr = _make_mgr(tmp_path)
    assert mgr._extract_relative_offset("翌日清晨") == 1


def test_extract_relative_offset_ciri(tmp_path):
    mgr = _make_mgr(tmp_path)
    assert mgr._extract_relative_offset("次日，他醒了") == 1


def test_extract_relative_offset_diertian_is_one(tmp_path):
    # "第二天" must be offset 1 (the day after), NOT 2 (its literal day value
    # in _extract_day_markers). This is why it stays in the fast path.
    mgr = _make_mgr(tmp_path)
    assert mgr._extract_relative_offset("第二天，他出发") == 1


def test_extract_relative_offset_dangtian_zero(tmp_path):
    mgr = _make_mgr(tmp_path)
    assert mgr._extract_relative_offset("当晚，月色清冷") == 0


def test_extract_relative_offset_none(tmp_path):
    mgr = _make_mgr(tmp_path)
    assert mgr._extract_relative_offset("他挥剑斩落") is None


def test_infer_day_relative_from_ditian(tmp_path):
    # End-to-end: with current_day=204, a chapter with "第一天" infers 205.
    mgr = _make_mgr(tmp_path)
    mgr.state["current_day"] = 204
    day, source = mgr.infer_day("入山第一天，他便感到...正文...")
    assert day == 205
    assert source == "relative"


def test_infer_day_relative_from_rihou(tmp_path):
    mgr = _make_mgr(tmp_path)
    mgr.state["current_day"] = 204
    day, source = mgr.infer_day("三日后，他抵达山顶。正文继续。")
    assert day == 207
    assert source == "relative"


def test_infer_day_explicit_still_wins(tmp_path):
    # Absolute "D+10" marker still takes precedence over relative offsets.
    mgr = _make_mgr(tmp_path)
    day, source = mgr.infer_day("D+10 第三天 三日后")
    assert day == 10
    assert source == "explicit"


def test_extract_day_markers_classifies_ditian_as_relative():
    # Sanity: _extract_day_markers tags "第X天" as relative (not absolute),
    # which is why it previously fell through to unknown.
    markers = TimelineManager._extract_day_markers("第三天")
    assert len(markers) == 1
    assert markers[0][3] == "relative"
    assert markers[0][1] == 3


def test_no_regression_on_explicit_extraction():
    # Absolute D+ markers unaffected.
    assert TimelineManager._extract_explicit_day("到了 D+7 那天") == 7
    assert TimelineManager._extract_explicit_day("没有标记") is None
