# FIX-47: death-extraction false positives from questions and projected contexts.
# The hypothetical-death guard only checks the PREFIX before the death word,
# missing interrogative suffixes ("X死了没有？") and projected-consequence
# markers ("结果是：X死了"). False deaths persist and trigger false
# resurrection detection (hard_gate_rule_conflict).
import tempfile
from pathlib import Path

from novel_generator.consistency_checker import ConsistencyChecker


def _make_checker(tmp_path):
    return ConsistencyChecker(str(tmp_path))


def test_question_not_extracted_as_death(tmp_path):
    checker = _make_checker(tmp_path)
    content = '"葛彪死了没有？"\n\n扈从的眼睛动了一下。'
    facts = checker.extract_facts_from_content(content, chapter_num=4)
    death_chars = [d["character"] for d in facts["deaths"]]
    assert "葛彪" not in death_chars, (
        "Question was falsely extracted as death: " + repr(death_chars)
    )


def test_projected_consequence_not_extracted_as_death(tmp_path):
    checker = _make_checker(tmp_path)
    content = (
        "荒门阀的矿丁，存活率不会超过三成。"
        "这条路的结果是：老瘸子死了，他慢慢也死了，只是死得晚一些。"
    )
    facts = checker.extract_facts_from_content(content, chapter_num=1)
    death_chars = [d["character"] for d in facts["deaths"]]
    assert "老瘸子" not in death_chars, (
        "Projected consequence was falsely extracted as death: " + repr(death_chars)
    )


def test_actual_death_still_extracted(tmp_path):
    checker = _make_checker(tmp_path)
    content = '"葛头死了。"周修士冷冷道，"他手下那三个人现在满场子乱蹿。"'
    facts = checker.extract_facts_from_content(content, chapter_num=5)
    death_chars = [d["character"] for d in facts["deaths"]]
    assert "葛头" in death_chars, (
        "Genuine death was NOT extracted (false negative): " + repr(death_chars)
    )


def test_corpse_reference_still_extracted(tmp_path):
    checker = _make_checker(tmp_path)
    content = "孙监工的尸体搁在铁笼旁的碎石台上，面皮青黑。"
    facts = checker.extract_facts_from_content(content, chapter_num=7)
    death_chars = [d["character"] for d in facts["deaths"]]
    assert "孙监工" in death_chars, (
        "Corpse reference was NOT extracted: " + repr(death_chars)
    )
