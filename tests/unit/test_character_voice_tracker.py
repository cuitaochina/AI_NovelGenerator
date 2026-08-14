# FIX 69: character_voice_tracker.extract_dialogues was broken.
# Bug A: quote class [0x22, 0x22, 0x300c] missed curly quotes "" (0x201c/0x201d),
#        so chapters using curly quotes extracted 0 dialogues.
# Bug B: name capture (\S{2,6}) matched narration ("他没有") as a character name.
# Bug C: required rigid "NAME说道：" attribution that novels rarely use.
import pytest

from novel_generator.character_voice_tracker import CharacterVoiceTracker


def _make_mgr(tmp_path):
    return CharacterVoiceTracker(str(tmp_path))


# --- Bug A: curly quote support ------------------------------------------

def test_curly_quote_extraction(tmp_path):
    mgr = _make_mgr(tmp_path)
    content = '他看着她说\u201c你走吧\u201d，然后转身离开。'
    d = mgr.extract_dialogues(content)
    all_dialogues = []
    for v in d.values():
        all_dialogues.extend(v)
    assert "你走吧" in all_dialogues


def test_ascii_quote_extraction(tmp_path):
    mgr = _make_mgr(tmp_path)
    content = '他说"你好"，然后走了。'
    d = mgr.extract_dialogues(content)
    all_dialogues = []
    for v in d.values():
        all_dialogues.extend(v)
    assert "你好" in all_dialogues


def test_cjk_angle_quote_extraction(tmp_path):
    mgr = _make_mgr(tmp_path)
    content = '孟狼开口「就是你？」'
    d = mgr.extract_dialogues(content)
    all_dialogues = []
    for v in d.values():
        all_dialogues.extend(v)
    assert "就是你？" in all_dialogues


def test_mixed_quote_styles(tmp_path):
    mgr = _make_mgr(tmp_path)
    content = '"第一句"\u201c第二句\u201d「第三句」'
    d = mgr.extract_dialogues(content)
    all_dialogues = []
    for v in d.values():
        all_dialogues.extend(v)
    assert "第一句" in all_dialogues
    assert "第二句" in all_dialogues
    assert "第三句" in all_dialogues


# --- Bug B: narration not captured as name -------------------------------

def test_narration_not_captured_as_name(tmp_path):
    mgr = _make_mgr(tmp_path)
    # "他没有说道" must not produce name "他没有"
    content = '他没有说道\u201c什么\u201d就离开了。'
    d = mgr.extract_dialogues(content)
    assert "他没有" not in d.keys()


def test_common_pronouns_filtered(tmp_path):
    mgr = _make_mgr(tmp_path)
    content = '他们说道\u201c走吧\u201d。他说道\u201c不\u201d。'
    d = mgr.extract_dialogues(content)
    assert "他们" not in d.keys()
    assert "他没" not in d.keys()


# --- Bug C: relaxed attribution ------------------------------------------

def test_attribution_before_quote_no_colon(tmp_path):
    mgr = _make_mgr(tmp_path)
    # Novel-style attribution without colon: NAME说"dialogue"
    content = '孟獠说\u201c站出来，或者被拖出来\u201d。'
    d = mgr.extract_dialogues(content)
    # Should attribute to 孟獠 (not unknown)
    assert "孟獠" in d
    assert "站出来，或者被拖出来" in d["孟獠"]


def test_attribution_after_quote(tmp_path):
    mgr = _make_mgr(tmp_path)
    # Novel-style: "dialogue"，NAME答
    content = '\u201c断了\u201d，秦昭野答。'
    d = mgr.extract_dialogues(content)
    assert "秦昭野" in d
    assert "断了" in d["秦昭野"]


def test_unattributed_goes_to_unknown(tmp_path):
    mgr = _make_mgr(tmp_path)
    content = '夜色深沉。\n\u201c谁在那里？\u201d\n没有回应。'
    d = mgr.extract_dialogues(content)
    assert "未知说话人" in d
    assert "谁在那里？" in d["未知说话人"]


def test_multiple_speakers_distinguished(tmp_path):
    mgr = _make_mgr(tmp_path)
    content = (
        '孟狼说\u201c伤了？\u201d\n'
        '\u201c腿断了\u201d，孙监工答。'
    )
    d = mgr.extract_dialogues(content)
    assert "孟狼" in d
    assert "孙监工" in d
    assert "伤了？" in d["孟狼"]
    assert "腿断了" in d["孙监工"]


def test_empty_content(tmp_path):
    mgr = _make_mgr(tmp_path)
    d = mgr.extract_dialogues("")
    assert d == {}


def test_short_quote_skipped(tmp_path):
    mgr = _make_mgr(tmp_path)
    # Single-character "quotes" are usually not dialogue
    d = mgr.extract_dialogues('标了个\u201c深\u201d字')
    # "深" has length 1, should be skipped
    all_dialogues = []
    for v in d.values():
        all_dialogues.extend(v)
    assert "深" not in all_dialogues


# --- Regression: analyze_voice_features still works ----------------------

def test_analyze_features_after_fix(tmp_path):
    mgr = _make_mgr(tmp_path)
    dialogues = ["你要做什么？", "我不想活了！", "走吧。"]
    features = mgr.analyze_voice_features(dialogues)
    assert features["total_dialogues"] == 3
    assert features["question_ratio"] > 0
    assert features["exclamation_ratio"] > 0


def test_voice_consistency_check_runs(tmp_path):
    # End-to-end: check_voice_consistency should not crash and should
    # return a list (possibly empty).
    mgr = _make_mgr(tmp_path)
    content = '孟狼说\u201c你伤了？\u201d\n\u201c没伤\u201d，孙监工答道。'
    issues = mgr.check_voice_consistency(content, chapter_num=1)
    assert isinstance(issues, list)
