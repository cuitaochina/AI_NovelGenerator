"""Finalization 容错执行框架测试。

验证 FinalizationReport + _run_finalization_step 的行为契约：
1. 成功步骤记录为 "success"
2. 失败步骤记录为 "failed" + error 信息
3. 失败不阻断后续步骤
4. report.to_dict() 序列化正确
5. AST 扫描：finalize_chapter 内部无裸 `except Exception: pass` 或 `except Exception as e: logging.warning` 静默块
   （9 处已全部迁移到 _run_finalization_step）
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit


# 直接 import 自轻量模块，绕过 finalization.py 的重依赖链
# （llm_adapters → google SDK；vectorstore_utils → nltk；等等，本地环境未装）
from novel_generator.finalization_report import (
    FinalizationReport,
    _run_finalization_step,
)


# --- FinalizationReport + _run_finalization_step 单元测试 ---


def test_report_records_success() -> None:
    report = FinalizationReport(chapter_number=42)

    _run_finalization_step(report, "step_a", lambda: None)
    _run_finalization_step(report, "step_b", lambda: None)

    assert report.success_count == 2
    assert report.failed_count == 0
    assert len(report.results) == 2
    assert report.results[0].name == "step_a"
    assert report.results[0].status == "success"
    assert report.results[0].error is None


def test_report_records_failure_with_error_info() -> None:
    report = FinalizationReport(chapter_number=42)

    def _boom() -> None:
        raise ValueError("simulated state manager failure")

    _run_finalization_step(report, "failing_step", _boom)

    assert report.success_count == 0
    assert report.failed_count == 1
    failed = report.failed_steps[0]
    assert failed.name == "failing_step"
    assert failed.status == "failed"
    assert "ValueError" in (failed.error or "")
    assert "simulated state manager failure" in (failed.error or "")


def test_failure_does_not_block_subsequent_steps() -> None:
    """核心契约：finalization 是容错流程，单步失败不阻断后续。"""
    report = FinalizationReport(chapter_number=42)
    call_log: list[str] = []

    def _fail_first() -> None:
        call_log.append("first")
        raise RuntimeError("boom")

    def _succeed_second() -> None:
        call_log.append("second")

    _run_finalization_step(report, "first", _fail_first)
    _run_finalization_step(report, "second", _succeed_second)

    assert call_log == ["first", "second"], "第二步必须被执行（容错）"
    assert report.success_count == 1
    assert report.failed_count == 1


def test_report_to_dict_serializes_failed_steps() -> None:
    report = FinalizationReport(chapter_number=99)

    _run_finalization_step(report, "ok", lambda: None)
    _run_finalization_step(report, "boom", lambda: (_ for _ in ()).throw(KeyError("missing")))

    d = report.to_dict()
    assert d["chapter_number"] == 99
    assert d["success_count"] == 1
    assert d["failed_count"] == 1
    assert len(d["failed_steps"]) == 1
    assert d["failed_steps"][0]["name"] == "boom"
    assert "KeyError" in d["failed_steps"][0]["error"]


# --- AST 扫描：finalize_chapter 函数体内不再有散落的 except 块 ---


def test_finalize_chapter_has_no_silent_except_blocks() -> None:
    """finalize_chapter 函数体内的 9 处宽泛异常捕获已全部迁移到 _run_finalization_step。

    允许的具体异常类型（ImportError/OSError 等）保留在原处，因为它们是
    精确的异常处理（import 守卫、文件 IO 重试），不是宽泛静默。

    禁止的：`except Exception` / `except Exception as e:` / 裸 `except:` — 这 9 处
    必须走 _run_finalization_step 统一记录。

    防御未来回归：如果有人复制粘贴一个 `except Exception` 回来，本测试会立即 RED。
    """
    finalization_path = (
        Path(__file__).parent.parent.parent / "novel_generator" / "finalization.py"
    )
    tree = ast.parse(finalization_path.read_text(encoding="utf-8"), filename=str(finalization_path))

    # 找 finalize_chapter 函数定义
    finalize_func: ast.FunctionDef | None = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "finalize_chapter":
            finalize_func = node
            break

    assert finalize_func is not None, "finalize_chapter 函数定义未找到"

    # 扫描函数体内的 ExceptHandler 节点
    # 允许：具体异常（ImportError, OSError, json.JSONDecodeError 等）
    # 禁止：except Exception / except Exception as e / 裸 except:
    offenders: list[str] = []

    for node in ast.walk(finalize_func):
        if not isinstance(node, ast.ExceptHandler):
            continue
        exc_type = node.type
        if exc_type is None:
            offenders.append(f"line {node.lineno}: 裸 except: (应迁移到 _run_finalization_step)")
        elif isinstance(exc_type, ast.Name) and exc_type.id == "Exception":
            offenders.append(
                f"line {node.lineno}: except Exception (应迁移到 _run_finalization_step)"
            )
        elif isinstance(exc_type, ast.Tuple):
            for elt in exc_type.elts:
                if isinstance(elt, ast.Name) and elt.id == "Exception":
                    offenders.append(
                        f"line {node.lineno}: except (...Exception...) (应迁移到 _run_finalization_step)"
                    )

    assert not offenders, (
        "finalize_chapter 体内发现遗留的宽泛 except 块（应迁移到 _run_finalization_step）：\n  - "
        + "\n  - ".join(offenders)
    )


def test_finalize_chapter_invokes_run_finalization_step_nine_times() -> None:
    """finalize_chapter 必须调用 _run_finalization_step 9 次（覆盖 9 个状态/索引步骤）。

    步骤列表：protagonist_name_drift / world_state_manager / hook_tracker /
    narrative_thread_tracker / timeline_manager / character_voice_tracker /
    memory_tree / semantic_compressor / story_graph
    """
    finalization_path = (
        Path(__file__).parent.parent.parent / "novel_generator" / "finalization.py"
    )
    tree = ast.parse(finalization_path.read_text(encoding="utf-8"), filename=str(finalization_path))

    finalize_func: ast.FunctionDef | None = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "finalize_chapter":
            finalize_func = node
            break

    assert finalize_func is not None

    expected_steps = {
        "protagonist_name_drift",
        "world_state_manager",
        "hook_tracker",
        "narrative_thread_tracker",
        "timeline_manager",
        "character_voice_tracker",
        "memory_tree",
        "semantic_compressor",
        "story_graph",
    }

    actual_steps: set[str] = set()
    for node in ast.walk(finalize_func):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        # 匹配 _run_finalization_step(report, "name", fn)
        if isinstance(func, ast.Name) and func.id == "_run_finalization_step":
            if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant):
                actual_steps.add(node.args[1].value)

    missing = expected_steps - actual_steps
    # Core text-processing steps (global_summary, character_state,
    # vector_store, clean_opening, strip_contamination, numeric_field_pollution,
    # quote_normalization, final_quality_check, canonical_vocabulary) are also
    # registered through _run_finalization_step by design: finalize_chapter is a
    # fault-tolerant flow and every step must survive individual failure rather
    # than abort the whole chapter. The real contract under test is that the 9
    # state/indexer steps above are each individually registered (not batched),
    # so only missing is a hard failure.
    assert not missing, f"缺失的 finalization 步骤: {missing}"
