# -*- coding: utf-8 -*-
"""BatchPreChecker deep scan range filtering tests."""

from novel_generator import batch_pre_checker as batch_pre_checker_module


def test_deep_scan_filters_results_to_requested_range(monkeypatch, tmp_path):
    monkeypatch.setattr(batch_pre_checker_module, "ValidationContext", lambda _filepath: object())

    class _PlaceholderDetector:
        def __init__(self, _context):
            pass

        def scan_all_chapters(self):
            return {2: [("待定", "待定标记", 1)], 12: [("待定", "待定标记", 1)]}

    class _StructureValidator:
        def __init__(self, _context):
            pass

        def scan_all_chapters(self):
            return {
                3: {"completeness": 0.7, "missing": ["基础元信息"]},
                14: {"completeness": 0.6, "missing": ["张力与冲突"]},
            }

    class _DuplicateDetector:
        def __init__(self, _context):
            pass

        def scan_all_chapters(self):
            return [
                (2, 3, 0.8, []),   # 命中范围
                (9, 11, 0.9, []),  # 越界，不应计入
            ]

    class _ConsistencyValidator:
        def __init__(self, _context):
            pass

        def scan_all_chapters(self):
            return [
                (5, ["issue-in-range"]),
                (15, ["issue-out-range"]),
            ]

    monkeypatch.setattr(batch_pre_checker_module, "PlaceholderDetector", _PlaceholderDetector)
    monkeypatch.setattr(batch_pre_checker_module, "StructureValidator", _StructureValidator)
    monkeypatch.setattr(batch_pre_checker_module, "DuplicateDetector", _DuplicateDetector)
    monkeypatch.setattr(batch_pre_checker_module, "ConsistencyValidator", _ConsistencyValidator)

    checker = batch_pre_checker_module.BatchPreChecker(str(tmp_path))
    checker._run_deep_scan(start_chapter=1, end_chapter=10)

    deep = checker.report["deep_checks"]
    assert deep["placeholder"]["chapters_affected"] == 1
    assert deep["placeholder"]["count"] == 1
    assert deep["structure"]["chapters_affected"] == 1
    assert deep["duplicate"]["pairs_found"] == 1
    assert deep["consistency"]["chapters_affected"] == 1


def test_deep_scan_builds_per_chapter_risk_profiles(monkeypatch, tmp_path):
    monkeypatch.setattr(batch_pre_checker_module, "ValidationContext", lambda _filepath: object())

    class _PlaceholderDetector:
        def __init__(self, _context):
            pass

        def scan_all_chapters(self):
            return {2: [("待定", "占位符", 1)]}

    class _StructureValidator:
        def __init__(self, _context):
            pass

        def scan_all_chapters(self):
            return {3: {"completeness": 0.6, "missing": ["张力与冲突"]}}

    class _DuplicateDetector:
        def __init__(self, _context):
            pass

        def scan_all_chapters(self):
            return [(2, 3, 0.82, ["段落复用"])]

    class _ConsistencyValidator:
        def __init__(self, _context):
            pass

        def scan_all_chapters(self):
            return [(5, ["角色状态疑似漂移"])]

    monkeypatch.setattr(batch_pre_checker_module, "PlaceholderDetector", _PlaceholderDetector)
    monkeypatch.setattr(batch_pre_checker_module, "StructureValidator", _StructureValidator)
    monkeypatch.setattr(batch_pre_checker_module, "DuplicateDetector", _DuplicateDetector)
    monkeypatch.setattr(batch_pre_checker_module, "ConsistencyValidator", _ConsistencyValidator)

    checker = batch_pre_checker_module.BatchPreChecker(str(tmp_path))
    checker._run_deep_scan(start_chapter=1, end_chapter=10)

    profiles = checker.report["chapter_risk_profiles"]
    assert set(profiles) == {2, 3, 5}

    assert profiles[2]["risk_level"] == "high"
    assert profiles[2]["risk_score"] >= 90
    assert set(profiles[2]["issue_types"]) == {"placeholder", "duplicate"}
    assert "placeholder_cleanup" in profiles[2]["repair_actions"]

    assert profiles[3]["risk_level"] == "high"
    assert set(profiles[3]["issue_types"]) == {"duplicate", "structure"}
    assert "structure_reinforce" in profiles[3]["repair_actions"]

    assert profiles[5]["risk_level"] == "medium"
    assert profiles[5]["issue_types"] == ["consistency"]
    assert profiles[5]["repair_actions"] == ["consistency_review"]
