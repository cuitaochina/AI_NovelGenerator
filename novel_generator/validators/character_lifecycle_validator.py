# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from novel_generator.story_ledger import extract_minimal_events_from_text

_CJK_RANGE = r"[\u4e00-\u9fff]"
_ACTIVE_BEHAVIORS = (
    "说|道|笑|叹|挥|劈|斩|打|走|站|坐|跑|想|看|望|凝|掷|击"
    "|怒|喝|吼|叫|催|推|提|拉|盘膝|御剑|掐诀|催动"
)
_ACTIVE_RE = re.compile(rf"({_CJK_RANGE}{{2,4}}?)[^，。；！？\n]{{0,6}}({_ACTIVE_BEHAVIORS})")
_PASSIVE_CONTEXT_RE = re.compile(
    r"想起|回忆|念及|遗物|遗言|传承|遗产|已死|死了|尸体|亡魂|逝世|去世|梦中|幻觉",
)
_RECALL_RE = re.compile(
    rf"(?:想起|回忆起?|念及?|梦见|幻觉中)[^。]*({_CJK_RANGE}{{2,4}})",
)


def _read_json_safe(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


class CharacterLifecycleValidator:
    def __init__(self, ledger_dir: str | None = None) -> None:
        self._dead_characters: dict[str, dict[str, Any]] = {}
        if ledger_dir:
            self.load_dead_characters(ledger_dir)

    @property
    def dead_characters(self) -> dict[str, dict[str, Any]]:
        return dict(self._dead_characters)

    def load_dead_characters(self, ledger_dir: str) -> None:
        ledger_path = Path(ledger_dir)
        if not ledger_path.exists():
            return
        chapters_dir = ledger_path / "chapters"
        if not chapters_dir.exists():
            return
        for path in sorted(chapters_dir.glob("chapter_*.json")):
            record = _read_json_safe(path, {})
            if not record:
                continue
            text = " ".join(
                filter(
                    None,
                    [
                        record.get("character_state_text", ""),
                        record.get("chapter_summary", ""),
                    ],
                ),
            )
            events = extract_minimal_events_from_text(text)
            chapter_num = record.get("chapter_number", 0)
            for name in events["deaths"]:
                self._dead_characters[name] = {
                    "chapter": chapter_num,
                    "source": path.name,
                }

    def add_dead_character(self, name: str, chapter: int, context: str = "") -> None:
        self._dead_characters[name] = {"chapter": chapter, "context": context}

    def build_constraint_text(self) -> str:
        if not self._dead_characters:
            return ""
        lines = [
            "【角色生死约束 - 严格禁令】",
            "以下角色已确认死亡，严禁在本章中作为活跃人物出现"
            "（即不得说话、行动、思考或做出任何主动行为）:",
        ]
        for name in sorted(self._dead_characters):
            info = self._dead_characters[name]
            ch = info.get("chapter", "?")
            lines.append(f"  - {name}（第{ch}章已死）")
        lines.append("")
        lines.append(
            "以上角色仅可作为回忆、闪回中被提及的对象，绝不可以'复活'或'其实没死'的方式出现。",
        )
        return "\n".join(lines)

    def inject_constraint(self, prompt: str) -> str:
        if not self._dead_characters:
            return prompt
        constraint = self.build_constraint_text()
        return prompt + "\n\n" + constraint if constraint else prompt

    def validate(self, chapter_text: str, chapter_num: int | None = None) -> list[str]:
        if not self._dead_characters or not chapter_text:
            return []

        errors: list[str] = []
        stripped = chapter_text.strip()

        recall_names: set[str] = set()
        for m in _RECALL_RE.finditer(stripped):
            recall_names.add(m.group(1))

        for m in _ACTIVE_RE.finditer(stripped):
            name = m.group(1)
            verb = m.group(2)

            if name not in self._dead_characters:
                continue

            if name in recall_names:
                continue

            prefix_text = stripped[: m.start()]
            if _PASSIVE_CONTEXT_RE.search(prefix_text):
                continue

            death_ch = self._dead_characters[name].get("chapter", "?")
            errors.append(
                f"角色'{name}'在第{death_ch}章已死，但在本章作为活跃人物出现（动词: {verb}）",
            )

        return errors
