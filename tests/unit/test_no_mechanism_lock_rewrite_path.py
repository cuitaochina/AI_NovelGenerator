# -*- coding: utf-8 -*-
"""Tests for FIX-NOM: no-mechanism lock carried into the quality-loop
rewrite path.

Root cause this guards against:
  chapter.py injects _no_mechanism_lock at draft time, but the quality
  loop's _rewrite_chapter / _targeted_optimize did NOT carry it forward.
  Worse, _generate_improvement_plan told the LLM to "improve the system"
  for the 系统机制 dimension -- backwards for a no-mechanism chapter
  where the system must NOT exist. Result: ch25 ran 9 iterations and
  could not converge because every rewrite was told to improve a system
  the blueprint forbids.

The fix:
  1. _load_no_mechanism_lock(chapter_num) reads the chapter blueprint.
  2. execute_quality_loop caches it in _current_no_mechanism_lock.
  3. _rewrite_chapter + _targeted_optimize inject the lock prominently.
  4. _generate_improvement_plan overrides the 系统机制 instruction to
     "彻底删除所有系统/面板/经验值" when the chapter is no-mechanism.
"""
import inspect

from novel_generator.quality_loop_controller import QualityLoopController


class TestNoMechanismLockSource:
    def test_method_exists(self):
        assert hasattr(QualityLoopController, "_load_no_mechanism_lock")

    def test_state_attr_initialized(self):
        src = inspect.getsource(QualityLoopController)
        assert "self._current_no_mechanism_lock: str = \"\"" in src

    def test_load_called_in_execute_quality_loop(self):
        src = inspect.getsource(QualityLoopController)
        assert "self._current_no_mechanism_lock = self._load_no_mechanism_lock(chapter_num)" in src

    def test_rewrite_injects_lock(self):
        src = inspect.getsource(QualityLoopController)
        assert "_no_mech_lock = self._current_no_mechanism_lock" in src

    def test_improvement_plan_has_override(self):
        src = inspect.getsource(QualityLoopController)
        assert "if self._current_no_mechanism_lock" in src
        assert "彻底删除所有系统" in src
        assert "转为传统手段" in src


class TestNoMechanismLockBehavior:
    def _controller(self, novel_path):
        c = QualityLoopController.__new__(QualityLoopController)
        for attr in ["_preserved_strengths", "_persistent_fixes", "_tried_dimensions"]:
            setattr(c, attr, [])
        c._current_chapter = 25
        c._current_iteration = 3
        c._canonical_system_term = None
        c._last_round_score_info = {}
        c.novel_path = novel_path
        c.consistency_checker = None
        c.density_checker = None
        c.hook_tracker = None
        c.thread_tracker = None
        c.voice_tracker = None
        c._build_guardrail_block = lambda: ""
        c._invoke_rewrite = lambda p: ""
        c._sample_chapter_segments = lambda *a, **k: ""
        return c

    def test_lock_empty_when_blueprint_missing(self, tmp_path):
        c = self._controller(str(tmp_path))
        assert c._load_no_mechanism_lock(99) == ""

    def test_lock_empty_for_mechanism_allowed_chapter(self, tmp_path):
        bp_dir = tmp_path / "chapter_blueprints"
        bp_dir.mkdir()
        (bp_dir / "chapter_1.txt").write_text(
            "第1章 测试\n## 6. 剧情精要\n系统机制变化：引入新机制——灵根觉醒系统。\n",
            encoding="utf-8",
        )
        c = self._controller(str(tmp_path))
        assert c._load_no_mechanism_lock(1) == ""

    def test_lock_returned_for_no_mechanism_chapter(self, tmp_path):
        bp_dir = tmp_path / "chapter_blueprints"
        bp_dir.mkdir()
        (bp_dir / "chapter_25.txt").write_text(
            "第25章 测试\n## 6. 剧情精要\n系统机制变化：无新增机制。本章作为谜案开篇。\n",
            encoding="utf-8",
        )
        c = self._controller(str(tmp_path))
        lock = c._load_no_mechanism_lock(25)
        assert lock
        assert "无新增机制" in lock
        assert "系统面板" in lock or "系统提示" in lock

    def test_lock_bans_appraisal_system_variant(self, tmp_path):
        bp_dir = tmp_path / "chapter_blueprints"
        bp_dir.mkdir()
        (bp_dir / "chapter_25.txt").write_text(
            "第25章 测试\n## 6. 剧情精要\n系统机制变化：无新增机制。\n",
            encoding="utf-8",
        )
        c = self._controller(str(tmp_path))
        lock = c._load_no_mechanism_lock(25)
        assert "鉴史系统" in lock

    def test_improvement_plan_override_in_prompt(self, tmp_path):
        bp_dir = tmp_path / "chapter_blueprints"
        bp_dir.mkdir()
        (bp_dir / "chapter_25.txt").write_text(
            "第25章 测试\n## 6. 剧情精要\n系统机制变化：无新增机制。\n",
            encoding="utf-8",
        )
        c = self._controller(str(tmp_path))
        c._current_no_mechanism_lock = c._load_no_mechanism_lock(25)
        captured = {}
        c._invoke_with_boost = lambda p: captured.__setitem__("prompt", p) or ""
        scores = {"系统机制": 2.0, "写作质量": 6.0, "字数": 5000, "综合评分": 4.0}
        c._generate_improvement_plan(scores, "测试", 25)
        prompt = captured.get("prompt", "")
        assert "彻底删除所有系统" in prompt
        assert "转为传统手段" in prompt
        assert "机制与剧情化学反应" not in prompt

    def test_improvement_plan_default_when_mechanism_allowed(self, tmp_path):
        bp_dir = tmp_path / "chapter_blueprints"
        bp_dir.mkdir()
        (bp_dir / "chapter_1.txt").write_text(
            "第1章 测试\n## 6. 剧情精要\n系统机制变化：引入新机制。\n",
            encoding="utf-8",
        )
        c = self._controller(str(tmp_path))
        c._current_no_mechanism_lock = ""
        captured = {}
        c._invoke_with_boost = lambda p: captured.__setitem__("prompt", p) or ""
        scores = {"系统机制": 2.0, "写作质量": 6.0, "字数": 5000, "综合评分": 4.0}
        c._generate_improvement_plan(scores, "测试", 1)
        prompt = captured.get("prompt", "")
        assert "机制与剧情化学反应" in prompt
        assert "彻底删除所有系统" not in prompt