from __future__ import annotations

from pathlib import Path

from novel_generator.pipeline import LocalFileDataSaver
from novel_generator.pipeline_interfaces import ChapterData


def test_local_file_data_saver_sanitizes_contaminated_chapter_before_write(tmp_path: Path):
    saver = LocalFileDataSaver()
    chapter = ChapterData(
        chapter_number=9,
        chapter_title="绯红月下的猎手",
        content=(
            "第9章 绯红月下的猎手\n\n"
            "第XX章 命线的断点\n\n"
            "秦昭野拖着沉重的脚步向森林深处走去。"
        ),
        word_count=32,
    )

    saver.save_chapter(str(tmp_path), chapter)

    saved = (tmp_path / "chapters" / "chapter_9.txt").read_text(encoding="utf-8")

    assert saved == (
        "第9章 绯红月下的猎手\n\n"
        "秦昭野拖着沉重的脚步向森林深处走去。"
    )
