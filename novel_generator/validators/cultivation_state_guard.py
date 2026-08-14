"""修炼境界跳跃检测器。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from novel_generator.core.rules import CULTIVATION_REALMS

# 单一源在 novel_generator/core/rules.py；保留 CULTIVATION_LEVELS 公共名以兼容本模块历史用法
CULTIVATION_LEVELS = CULTIVATION_REALMS

# Reversed to ensure longer patterns match first (e.g., "练气初期" before "练气")
_CULTIVATION_RE = re.compile("|".join(re.escape(lvl) for lvl in reversed(CULTIVATION_LEVELS)))

_BREAKTHROUGH_RE = re.compile("突破|进阶|晋升|踏入|突破至|突破到|修为.*提升|境界.*提升")

_REGRESSION_RE = re.compile("封印|散功|重伤|修为.*倒退|境界.*跌落|内力.*散失|走火入魔")


def _read_json_safe(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


class CultivationStateGuard:
    """修炼境界跳跃检测验证器。"""

    def __init__(self, novel_path: str | None = None) -> None:
        self._novel_path = Path(novel_path) if novel_path else None
        self._max_skip: int = 2
        # FIX-80: Start from the shared hardcoded list, then try to override
        # with the novel's own realm system loaded from its architecture file.
        # Without this, a novel whose realms differ from the hardcoded set
        # (e.g. 逆命天书: 引炁/锻骨/开府/结丹/...) is never validated, because
        # none of its realm names match the regex.
        self._levels: list[str] = list(CULTIVATION_LEVELS)
        self._levels_re = _CULTIVATION_RE
        if self._novel_path is not None:
            self._try_load_novel_realms()

    def _try_load_novel_realms(self) -> None:
        """Attempt to load the novel's realm system from its architecture file."""
        if self._novel_path is None:
            return
        arch_path = self._novel_path / "Novel_architecture.txt"
        if not arch_path.exists():
            return
        try:
            arch_text = arch_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        self.load_realms_from_architecture(arch_text)

    def load_realms_from_architecture(self, arch_text: str) -> list[str]:
        """Override the guard's realm list with the novel's own cultivation system.

        Returns the loaded realm list. Falls back silently to the existing
        list when fewer than 2 realms can be extracted.
        """
        try:
            from prompts.constants import extract_realms_from_architecture
        except Exception:
            return self._levels
        realms = extract_realms_from_architecture(arch_text or "")
        if len(realms) >= 2:
            self._levels = list(realms)
            self._levels_re = re.compile(
                "|".join(re.escape(lvl) for lvl in reversed(self._levels))
            )
        return self._levels

    def _extract_levels(self, text: str) -> list[str]:
        matches = self._levels_re.findall(text)
        # dict.fromkeys preserves order while deduplicating
        return list(dict.fromkeys(matches))

    def _level_index(self, level: str) -> int | None:
        try:
            return self._levels.index(level)
        except ValueError:
            return None

    def _get_previous_levels(self, chapter_num: int) -> dict[str, int]:
        if self._novel_path is None:
            return {}

        ledger_dir = self._novel_path / "story_ledger" / "chapters"
        if not ledger_dir.exists():
            return {}

        prev_chapter_path = ledger_dir / f"chapter_{chapter_num - 1:06d}.json"
        if not prev_chapter_path.exists():
            return {}

        record = _read_json_safe(prev_chapter_path, {})
        if not record:
            return {}

        # Handle both schemas: character_state_text (record_chapter_update) and
        # character_state (finalization.py direct write)
        text = " ".join(
            filter(
                None,
                [
                    record.get("character_state_text", ""),
                    record.get("character_state", ""),
                    record.get("chapter_summary", ""),
                    record.get("chapter_excerpt", ""),
                ],
            )
        )

        # R37: 前章境界提取必须上下文锚定。character_state / summary / excerpt
        # 里境界名可能出现在非境界上下文（本作第9境“执笔”同时是剧情术语
        # “执笔令”/“执笔席位”，散落在道具与剧情描述中）。宽松正则会把这些
        # 提及误当成主角修为，触发“8级倒退”硬阻断误报，丢弃达标章节。
        # 修法：只从明确声明境界的行提取（行含 境界/修为/当前境界/修行境界/
        # 境界层级）。character_state 是树形自由文本，没有这类标注行即说明
        # 前章境界未被可靠记录，跳过跳跃检查（guard 的正确降级行为），而非
        # 用噪声文本制造误报。
        _REALM_LABEL_RE = __import__("re").compile(
            "境界|修为|当前境界|修行境界|境界层级"
        )
        result: dict[str, int] = {}
        for line in text.splitlines():
            if not _REALM_LABEL_RE.search(line):
                continue
            for level in self._extract_levels(line):
                idx = self._level_index(level)
                if idx is not None:
                    result[level] = idx

        return result

    def validate(self, chapter_text: str, chapter_num: int | None = None) -> list[str]:
        if chapter_num is None or self._novel_path is None:
            return []

        errors: list[str] = []

        current_levels = self._extract_levels(chapter_text)
        if not current_levels:
            return []

        prev_levels = self._get_previous_levels(chapter_num)
        if not prev_levels:
            return []

        has_breakthrough = bool(_BREAKTHROUGH_RE.search(chapter_text))
        has_regression = bool(_REGRESSION_RE.search(chapter_text))

        for curr_level in current_levels:
            curr_idx = self._level_index(curr_level)
            if curr_idx is None:
                continue

            for prev_level, prev_idx in prev_levels.items():
                skip = curr_idx - prev_idx

                if skip > self._max_skip:
                    if not has_breakthrough:
                        errors.append(
                            f"修炼境界跳跃异常: 从前章的'{prev_level}'直接跳至"
                            f"'{curr_level}'（跨度{skip}级），且未描述突破过程"
                        )
                elif skip < 0 and not has_regression:
                    errors.append(
                        f"修炼境界倒退异常: 从前章的'{prev_level}'跌落至"
                        f"'{curr_level}'（倒退{abs(skip)}级），且未描述封印/散功/重伤等原因"
                    )

        return errors[:10]


__all__ = ["CULTIVATION_LEVELS", "CultivationStateGuard"]
