from novel_generator.batch_pre_checker import BatchPreChecker


def test_generate_summary_keeps_soft_long_horizon_warnings_non_blocking(tmp_path):
    checker = BatchPreChecker(str(tmp_path))
    checker.report["warnings"] = [
        {
            "type": "validator",
            "key": "romance_density",
            "severity": "soft",
            "message": "romance_density未达标（得分：0.0）",
        }
    ]

    checker._generate_summary()

    assert checker.report["passed"] is True
    assert checker.report["summary"]["warnings_count"] == 1
    assert checker.report["summary"]["blocking_warnings_count"] == 0
    assert checker.report["summary"]["non_blocking_warnings_count"] == 1
    assert "非阻断警告" in checker.report["summary"]["overall_status"]


def test_generate_summary_blocks_on_structural_warning(tmp_path):
    checker = BatchPreChecker(str(tmp_path))
    checker.report["warnings"] = [
        {
            "type": "validator",
            "key": "blueprint_completeness",
            "severity": "blocking",
            "message": "blueprint_completeness未达标（得分：40.0）",
        }
    ]

    checker._generate_summary()

    assert checker.report["passed"] is False
    assert checker.report["summary"]["warnings_count"] == 1
    assert checker.report["summary"]["blocking_warnings_count"] == 1
    assert checker.report["summary"]["non_blocking_warnings_count"] == 0
    assert "建议先处理警告" in checker.report["summary"]["overall_status"]
