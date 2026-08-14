from novel_generator.validators.placeholder import PlaceholderDetector


def test_placeholder_detector_flags_multi_x_chapter_number_placeholder() -> None:
    detector = PlaceholderDetector(context=None)

    result = detector.validate(content="第XX章 命线的断点\n真正正文开始。")

    assert result["passed"] is False
    assert result["total_count"] >= 1
    assert any(desc == "未填章节号" for _, desc, _ in result["placeholders"])


def test_placeholder_detector_ignores_normal_numbered_chapter_title() -> None:
    detector = PlaceholderDetector(context=None)

    result = detector.validate(content="第12章 命线的断点\n真正正文开始。")

    assert result["passed"] is True
    assert result["total_count"] == 0
