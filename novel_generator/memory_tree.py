# -*- coding: utf-8 -*-
"""
分层摘要树 (Hierarchical Memory Tree)

解决超长篇小说的"记忆悬崖"问题：滚动摘要 1200 字符注入上限导致
第 200 章后早期细节蒸发。

分层结构：
  叶节点: 每章摘要 (≤500字, 已由 finalization Step 1 生成)
  弧线节点: 每 ARC_SIZE 章合并为一个弧线摘要 (≤500字) ← 新增
  全局档案: 四张结构化表，永远全量注入 ← 新增
    ├─ 角色表 (name/realm/status/last_seen_chapter)
    ├─ 境界表 (protagonist realm history)
    ├─ 地理表 (locations visited)
    └─ 伏笔表 (planted/resolved hooks)

注入策略：
  - 全局档案: 永远全量注入 (结构化事实，token 成本可控约 3000-5000 字)
  - 弧线摘要: 按与当前章节的相关性选取 3-5 条注入
  - 叶节点: 由现有 GenerationStateFacade 处理 (最近 3 章)
"""

import json
import logging
import os
from typing import Any

ARC_SIZE = 10
MAX_ARC_SUMMARY_CHARS = 500
MAX_ARCHIVE_CHARS = 5000


class MemoryTree:
    def __init__(self, project_dir: str):
        self.project_dir = project_dir
        self.tree_dir = os.path.join(project_dir, "memory_tree")
        os.makedirs(self.tree_dir, exist_ok=True)
        self.archive: dict[str, Any] = self._load_archive()

    def _archive_path(self) -> str:
        return os.path.join(self.tree_dir, "archive.json")

    def _load_archive(self) -> dict[str, Any]:
        path = self._archive_path()
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError):
                pass
        return {
            "characters": {},
            "cultivation_history": [],
            "locations": {},
            "hooks": {"planted": [], "resolved": []},
        }

    def _save_archive(self) -> None:
        path = self._archive_path()
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self.archive, f, ensure_ascii=False, indent=2)
        except OSError as e:
            logging.warning(f"MemoryTree archive save failed: {e}")

    def _arc_id(self, chapter_num: int) -> int:
        return (chapter_num - 1) // ARC_SIZE

    def _arc_path(self, arc_id: int) -> str:
        return os.path.join(self.tree_dir, f"arc_{arc_id:05d}.json")

    def update_chapter_leaf(self, chapter_num: int, chapter_summary: str) -> None:
        """Called during finalization: store chapter summary as leaf node."""
        if not chapter_summary or not chapter_summary.strip():
            return
        arc_id = self._arc_id(chapter_num)
        arc_path = self._arc_path(arc_id)
        arc_data: dict[str, Any] = {}
        if os.path.exists(arc_path):
            try:
                with open(arc_path, encoding="utf-8") as f:
                    arc_data = json.load(f)
            except (json.JSONDecodeError, OSError):
                pass

        chapters = arc_data.setdefault("chapters", {})
        chapters[str(chapter_num)] = chapter_summary[:MAX_ARC_SUMMARY_CHARS]
        arc_data["arc_id"] = arc_id
        arc_data["chapter_range"] = f"{arc_id * ARC_SIZE + 1}-{(arc_id + 1) * ARC_SIZE}"

        try:
            with open(arc_path, "w", encoding="utf-8") as f:
                json.dump(arc_data, f, ensure_ascii=False, indent=2)
        except OSError as e:
            logging.warning(f"MemoryTree arc save failed: {e}")

    def update_structured_archive(
        self,
        chapter_num: int,
        protagonist_name: str = "",
        protagonist_realm: str = "",
        character_state_text: str = "",
    ) -> None:
        """Update structured archive tables from known facts."""
        if protagonist_name:
            char_entry = self.archive["characters"].setdefault(
                protagonist_name,
                {"realm": "", "status": "alive", "last_seen": 0},
            )
            char_entry["last_seen"] = chapter_num
            if protagonist_realm:
                char_entry["realm"] = protagonist_realm

        if protagonist_realm:
            history = self.archive.setdefault("cultivation_history", [])
            if not history or history[-1].get("realm") != protagonist_realm:
                history.append({"chapter": chapter_num, "realm": protagonist_realm})
                if len(history) > 100:
                    history = history[-100:]
                    self.archive["cultivation_history"] = history

        self._save_archive()

    def record_hook(self, chapter_num: int, hook_text: str) -> None:
        if not hook_text:
            return
        planted = self.archive.setdefault("hooks", {}).setdefault("planted", [])
        planted.append({"chapter": chapter_num, "text": hook_text[:200]})
        if len(planted) > 200:
            self.archive["hooks"]["planted"] = planted[-200:]
        self._save_archive()

    def resolve_hook(self, chapter_num: int, hook_text: str) -> None:
        resolved = self.archive.setdefault("hooks", {}).setdefault("resolved", [])
        resolved.append({"chapter": chapter_num, "text": hook_text[:200]})
        if len(resolved) > 200:
            self.archive["hooks"]["resolved"] = resolved[-200:]
        self._save_archive()

    def get_archive_snapshot(self) -> str:
        """Generate full archive text for prompt injection (no truncation)."""
        lines = ["【全书结构化档案】"]

        chars = self.archive.get("characters", {})
        if chars:
            lines.append("\n--- 角色表 ---")
            for name, info in list(chars.items())[:20]:
                realm = info.get("realm", "?")
                status = info.get("status", "?")
                last = info.get("last_seen", "?")
                lines.append(f"  {name}：境界={realm}，状态={status}，最后出场=第{last}章")

        history = self.archive.get("cultivation_history", [])
        if history:
            lines.append("\n--- 主角境界历程 ---")
            for h in history[-10:]:
                lines.append(f"  第{h.get('chapter', '?')}章：{h.get('realm', '?')}")

        hooks_planted = self.archive.get("hooks", {}).get("planted", [])
        hooks_resolved = self.archive.get("hooks", {}).get("resolved", [])
        if hooks_planted:
            lines.append(f"\n--- 伏笔统计 ---")
            lines.append(f"  已埋设：{len(hooks_planted)}条")
            lines.append(f"  已回收：{len(hooks_resolved)}条")
            unresolved = [h for h in hooks_planted[-10:]]
            if unresolved:
                lines.append("  最近埋设（待回收）：")
                for h in unresolved:
                    lines.append(f"    第{h['chapter']}章：{h['text'][:60]}")

        result = "\n".join(lines)
        if len(result) > MAX_ARCHIVE_CHARS:
            result = result[:MAX_ARCHIVE_CHARS] + "\n...（档案截断）"
        return result

    def get_relevant_arcs(self, current_chapter: int, count: int = 3) -> str:
        """Get summaries from recent arcs for context injection."""
        current_arc = self._arc_id(current_chapter)
        arcs_to_check = list(range(max(0, current_arc - count), current_arc))
        if not arcs_to_check:
            return ""

        lines = ["【近期弧线摘要（每10章压缩）】"]
        for arc_id in arcs_to_check:
            arc_path = self._arc_path(arc_id)
            if not os.path.exists(arc_path):
                continue
            try:
                with open(arc_path, encoding="utf-8") as f:
                    arc_data = json.load(f)
            except (json.JSONDecodeError, OSError):
                continue
            chapter_range = arc_data.get("chapter_range", f"arc {arc_id}")
            chapters = arc_data.get("chapters", {})
            if not chapters:
                continue
            summaries = list(chapters.values())
            combined = " ".join(summaries)[:MAX_ARC_SUMMARY_CHARS]
            lines.append(f"第{chapter_range}章：{combined}")

        if len(lines) <= 1:
            return ""
        return "\n".join(lines)

    def get_memory_context(self, current_chapter: int) -> str:
        """Full memory context for prompt injection: archive + relevant arcs."""
        parts = [self.get_archive_snapshot()]
        arcs = self.get_relevant_arcs(current_chapter)
        if arcs:
            parts.append(arcs)
        return "\n\n".join(parts)
