"""FIX: death-extraction false positives from greedy NAME_PATTERN matching.

The NAME_PATTERN ([\u4e00-\u9fa5]{2,4}) is greedy and grabs prose characters
before the actual name. Real false positives from the wxhyj novel's facts_db:

  "蹲在葛彪"  <- extracted from "他蹲在葛彪的尸体旁" (should be "葛彪")
  "只巨手捂"  <- extracted from "被一只巨手捂死了嘴" (not a death at all)

These pollute facts_db, confuse downstream consistency checks, and crowd out
the real death records (e.g. 孟狼's death in Ch6 was never recorded).
"""
import tempfile
from pathlib import Path

from novel_generator.consistency_checker import ConsistencyChecker


def _make_checker(tmp_path):
    return ConsistencyChecker(str(tmp_path))


def test_prose_prefix_before_corpse_ref_not_extracted(tmp_path):
    """'蹲在葛彪' from '他蹲在葛彪的尸体旁' must NOT be extracted as a death.
    The real name is 葛彪, not the 4-char prose fragment."""
    checker = _make_checker(tmp_path)
    content = "他蹲在葛彪的尸体旁，动作快而精准——先从葛彪手中取回寒髓伴生晶。"
    facts = checker.extract_facts_from_content(content, chapter_num=3)
    death_chars = [d["character"] for d in facts["deaths"]]
    assert "蹲在葛彪" not in death_chars, (
        "Prose prefix '蹲在葛彪' was falsely extracted as death name: " + repr(death_chars)
    )


def test_literal_hand_cover_not_extracted_as_death(tmp_path):
    """'只巨手捂' from '被一只巨手捂死了嘴' is a metaphor, not a character death.
    '捂死了' is 'covered to death' (the mouth), not a person named 只巨手捂 dying."""
    checker = _make_checker(tmp_path)
    content = "整片矿场被一只巨手捂死了嘴，仿佛所有声音都被吞噬。"
    facts = checker.extract_facts_from_content(content, chapter_num=8)
    death_chars = [d["character"] for d in facts["deaths"]]
    assert "只巨手捂" not in death_chars, (
        "Metaphor '只巨手捂' was falsely extracted as death: " + repr(death_chars)
    )


def test_meng_lang_death_correctly_extracted(tmp_path):
    """孟狼's death from Ch6 text must be extracted. This was the death that
    was completely missed, causing downstream resurrection errors."""
    checker = _make_checker(tmp_path)
    content = (
        "孟狼的尸体仰面倒在菌毯上，面容已不可辨认——"
        "灰绿色泡沫糊满五官，裸露皮肤上遍布黑色脉络纹路。"
    )
    facts = checker.extract_facts_from_content(content, chapter_num=6)
    death_chars = [d["character"] for d in facts["deaths"]]
    assert "孟狼" in death_chars, (
        "孟狼's death was NOT extracted (false negative): " + repr(death_chars)
    )
