# novel_generator/finalization_report.py
# -*- coding: utf-8 -*-
"""
章节定稿流程的可观测性框架。

独立模块，无项目内依赖（仅 stdlib）。这样测试可以直接 import
FinalizationReport 和 _run_finalization_step，不触发 finalization.py 的
重依赖链（llm_adapters → google SDK；vectorstore_utils → nltk；等等）。

finalization.py 通过 `from novel_generator.finalization_report import ...` re-export，
保持向后兼容（外部调用方 import 自 finalization.py 仍然有效）。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable


@dataclass
class StepResult:
    """单个 finalization 步骤的执行结果。"""

    name: str
    status: str  # "success" / "skipped" / "failed"
    error: str | None = None


@dataclass
class FinalizationReport:
    """章节定稿流程的可观测性报告。

    每个状态管理器/索引器步骤的结果都被记录。失败不阻断流程，
    但调用方可通过 report.failed_steps 感知问题（而非从散落的 logging.warning 中挖掘）。
    """

    chapter_number: int
    results: list[StepResult] = field(default_factory=list)

    def add(self, name: str, status: str, error: str | None = None) -> None:
        self.results.append(StepResult(name=name, status=status, error=error))

    @property
    def failed_steps(self) -> list[StepResult]:
        return [r for r in self.results if r.status == "failed"]

    @property
    def success_count(self) -> int:
        return sum(1 for r in self.results if r.status == "success")

    @property
    def failed_count(self) -> int:
        return sum(1 for r in self.results if r.status == "failed")

    def to_dict(self) -> dict:
        return {
            "chapter_number": self.chapter_number,
            "success_count": self.success_count,
            "failed_count": self.failed_count,
            "failed_steps": [
                {"name": r.name, "error": r.error} for r in self.failed_steps
            ],
        }


def _run_finalization_step(
    report: FinalizationReport,
    name: str,
    fn: Callable[[], None],
) -> None:
    """执行单个 finalization 步骤，捕获异常并记录到 report。

    行为契约：
    - 任何异常被捕获（finalization 是容错流程，单步失败不阻断后续）
    - 失败记录到 report + logging.warning（与历史行为一致）
    - 成功记录到 report（新增可观测性）
    """
    try:
        fn()
        report.add(name, "success")
    except Exception as e:
        report.add(name, "failed", error=f"{type(e).__name__}: {e}")
        logging.warning(f"Finalization 步骤失败 [{name}]: {e}")
