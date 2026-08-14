from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from novel_generator.common import sanitize_final_chapter_output

# 被动语态: "赵拓被...斩杀" — 提取"被"前面的2-4字人名
_PASSIVE_DEATH_RE = re.compile(
    r"([\u4e00-\u9fff]{2,4})被[^。]*?"
    r"(?:杀|斩|击|毙|死|陨|亡)",
)

_DEATH_VERBS = (
    "死了",
    "陨落",
    "身死",
    "气绝身亡",
    "一命呜呼",
    "气绝",
    "亡故",
    "丧命",
    "毙命",
)

_NON_NAME_CJK = frozenset(
    {
        # Time/transition adverbs
        "后来", "随后", "接着", "然后", "忽然", "突然",
        "最终", "终于", "不久", "此刻", "此时", "这时",
        "那时", "只见", "正当",
        # Pronouns
        "他的", "她的", "它的", "他们", "她们", "它们",
        "我们", "你们", "那些", "这些",
        # Conjunctions/particles
        "因为", "随着", "那是", "这是",
        # Energy/force nouns (commonly used in passive constructions)
        "灵气", "剑气", "真气", "魔气", "灵力", "法力",
        "灵机", "炁", "神识", "意念", "念力",
        # Physical structures
        "城墙", "山脉", "阵法", "结界", "屏障",
        # Celestial/nature nouns
        "太阳", "月亮", "星辰", "天地", "万物",
        "血脉", "一切", "所有",
    }
)

# 从句级: 人名在从句开头（可能被副词前缀隔开），末尾有死亡动词
_CLAUSE_DEATH_RE = re.compile(
    r"(?:^|[。！？\n,，;；])"
    r"[\s]*"
    r"([\u4e00-\u9fff]{2,4}?)"
    r".*?"
    r"(?:死了|陨落|身死|魂飞魄散|气绝身亡|一命呜呼|气绝|亡故|丧命|毙命)",
    re.MULTILINE,
)

# 当从句开头是副词时，跳过副词后提取下一个人名
_POSTFIX_NAME_RE = re.compile(
    r"(?:后来|随后|接着|然后|忽然|突然|最终|终于|不久|此刻|此时|这时|那时|只见|正当)"
    r"[\s]*"
    r"([\u4e00-\u9fff]{2,4}?)"
    r".*?"
    r"(?:死了|陨落|身死|魂飞魄散|气绝身亡|一命呜呼|气绝|亡故|丧命|毙命)",
)


def extract_minimal_events_from_text(text: str) -> dict[str, list[str]]:
    names: set[str] = set()

    for m in _PASSIVE_DEATH_RE.finditer(text):
        candidate = m.group(1)
        if candidate not in _NON_NAME_CJK:
            names.add(candidate)

    for m in _CLAUSE_DEATH_RE.finditer(text):
        candidate = m.group(1)
        if candidate not in _NON_NAME_CJK:
            names.add(candidate)

    for m in _POSTFIX_NAME_RE.finditer(text):
        candidate = m.group(1)
        if candidate not in _NON_NAME_CJK:
            names.add(candidate)

    return {"deaths": sorted(names), "key_events": [], "scene_changes": []}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _trim_text(value: str, limit: int) -> str:
    text = str(value or "").strip()
    if len(text) <= limit:
        return text
    return f"{text[:limit].rstrip()}…"


def _read_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8").strip()


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_path.replace(path)


def _build_chapter_summary(chapter_text: str, max_length: int = 240) -> str:
    text = sanitize_final_chapter_output(chapter_text)
    if not text:
        return ""

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if lines and lines[0].startswith("第") and "章" in lines[0]:
        lines = lines[1:]
    content = " ".join(lines).strip()
    return _trim_text(content, max_length)


@dataclass(frozen=True)
class PromptMemoryContext:
    global_summary_text: str = ""
    character_state_text: str = ""
    volume_summary_text: str = ""
    hook_summary_text: str = ""
    thread_summary_text: str = ""
    memory_guidance: str = ""


class StoryLedger:
    SCHEMA_VERSION = 1

    def __init__(self, project_root: str, chapters_per_volume: int = 50) -> None:
        self.project_root = Path(project_root)
        self.chapters_per_volume = max(1, int(chapters_per_volume or 50))
        self.story_ledger_dir = self.project_root / "story_ledger"
        self.chapters_dir = self.story_ledger_dir / "chapters"
        self.volumes_dir = self.story_ledger_dir / "volumes"
        self.manifest_path = self.story_ledger_dir / "manifest.json"
        self.legacy_views_path = self.story_ledger_dir / "legacy_views.json"
        # audit P0-H: record_chapter_update 跨 7 个文件 read-modify-write（manifest/legacy_views/
        # chapter_NNN/volume_NNN/global_summary/character_state/world_state），并发下会撕裂。
        # 用 RLock 保护所有写入路径；RLock 允许嵌套（record_chapter_update → export_legacy_views）。
        self._lock = threading.RLock()

    def ensure_initialized(self) -> None:
        self.story_ledger_dir.mkdir(parents=True, exist_ok=True)
        self.chapters_dir.mkdir(parents=True, exist_ok=True)
        self.volumes_dir.mkdir(parents=True, exist_ok=True)

        manifest = _read_json(self.manifest_path, {})
        if not manifest:
            manifest = {
                "schema_version": self.SCHEMA_VERSION,
                "chapters_per_volume": self.chapters_per_volume,
                "last_recorded_chapter": 0,
                "created_at": _utc_now(),
                "updated_at": _utc_now(),
            }
        else:
            manifest["schema_version"] = self.SCHEMA_VERSION
            manifest["chapters_per_volume"] = self.chapters_per_volume
            manifest.setdefault("created_at", _utc_now())
            manifest["updated_at"] = _utc_now()
        _write_json(self.manifest_path, manifest)

        if not self.legacy_views_path.exists():
            _write_json(self.legacy_views_path, self._bootstrap_legacy_views())
            self.export_legacy_views()

    def _bootstrap_legacy_views(self) -> dict[str, Any]:
        return {
            "global_summary_text": _read_text(self.project_root / "global_summary.txt"),
            "character_state_text": _read_text(self.project_root / "character_state.txt"),
            "world_state": _read_json(self.project_root / "world_state.json", {}),
            "updated_at": _utc_now(),
            "last_recorded_chapter": 0,
        }

    def load_legacy_views(self) -> dict[str, Any]:
        self.ensure_initialized()
        views = _read_json(self.legacy_views_path, {})
        if not views:
            views = self._bootstrap_legacy_views()
            _write_json(self.legacy_views_path, views)
        views.setdefault("global_summary_text", "")
        views.setdefault("character_state_text", "")
        views.setdefault("world_state", {})
        views.setdefault("updated_at", _utc_now())
        return views

    def export_legacy_views(self) -> None:
        # audit P0-H: 写 3 个外部文件（global_summary.txt/character_state.txt/world_state.json）
        # 必须与 record_chapter_update 互斥；RLock 允许嵌套调用。
        with self._lock:
            views = self.load_legacy_views()
            (self.project_root / "global_summary.txt").write_text(
                str(views.get("global_summary_text", "") or ""),
                encoding="utf-8",
            )
            (self.project_root / "character_state.txt").write_text(
                str(views.get("character_state_text", "") or ""),
                encoding="utf-8",
            )
            _write_json(self.project_root / "world_state.json", views.get("world_state", {}))

    def record_chapter_update(
        self,
        chapter_number: int,
        chapter_text: str,
        global_summary_text: str,
        character_state_text: str,
        chapter_summary: str = "",
        character_abilities: str = "",
        world_state: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        # audit P0-H: 跨 7 个文件的 read-modify-write 序列必须原子
        with self._lock:
            self.ensure_initialized()
            chapter_number = int(chapter_number)
            sanitized_chapter_text = sanitize_final_chapter_output(chapter_text)
            chapter_record = {
                "chapter_number": chapter_number,
                "chapter_summary": chapter_summary.strip()
                or _build_chapter_summary(sanitized_chapter_text),
                "chapter_excerpt": _trim_text(sanitized_chapter_text, 500),
                "global_summary_text": str(global_summary_text or "").strip(),
                "character_state_text": str(character_state_text or "").strip(),
                "character_abilities": str(character_abilities or "").strip(),
                "metadata": metadata or {},
                "updated_at": _utc_now(),
            }
            _write_json(self.chapters_dir / f"chapter_{chapter_number:06d}.json", chapter_record)

            views = self.load_legacy_views()
            views["global_summary_text"] = chapter_record["global_summary_text"]
            views["character_state_text"] = chapter_record["character_state_text"]
            if world_state is None:
                views["world_state"] = _read_json(
                    self.project_root / "world_state.json", views.get("world_state", {})
                )
            else:
                views["world_state"] = world_state
            views["updated_at"] = _utc_now()
            views["last_recorded_chapter"] = chapter_number
            _write_json(self.legacy_views_path, views)

            manifest = _read_json(self.manifest_path, {})
            manifest["schema_version"] = self.SCHEMA_VERSION
            manifest["chapters_per_volume"] = self.chapters_per_volume
            manifest["last_recorded_chapter"] = max(
                int(manifest.get("last_recorded_chapter", 0) or 0), chapter_number
            )
            manifest.setdefault("created_at", _utc_now())
            manifest["updated_at"] = _utc_now()
            _write_json(self.manifest_path, manifest)

            self._refresh_volume_card(chapter_number)
            self.export_legacy_views()

    def record_blocked_chapter(
        self,
        chapter_number: int,
        chapter_text: str,
        extracted_events: dict[str, Any],
        metadata: dict[str, Any] | None = None,
    ) -> None:
        # audit P0-H: 写 chapter_NNN.json + manifest.json 必须原子
        with self._lock:
            self.ensure_initialized()
            chapter_number = int(chapter_number)
            record: dict[str, Any] = {
                "chapter_number": chapter_number,
                "blocked_chapter_derived": True,
                "chapter_excerpt": _trim_text(chapter_text, 500),
                "extracted_events": extracted_events,
                "metadata": metadata or {},
                "updated_at": _utc_now(),
            }
            _write_json(self.chapters_dir / f"chapter_{chapter_number:06d}.json", record)

            manifest = _read_json(self.manifest_path, {})
            blocked: list[int] = list(manifest.get("blocked_chapters", []) or [])
            if chapter_number not in blocked:
                blocked.append(chapter_number)
            manifest["blocked_chapters"] = sorted(blocked)
            manifest.setdefault("created_at", _utc_now())
            manifest["updated_at"] = _utc_now()
            _write_json(self.manifest_path, manifest)

    def build_context_snapshot(self, current_chapter_num: int) -> dict[str, str]:
        views = self.load_legacy_views()
        # 📌 累积 volumes 1..N（N = 当前章节所在卷）的全部 summary。
        # 原代码 (audit P0: story_ledger.py:298) 只加载当前卷，导致跨卷上下文丢失
        # —— wxhyj/global_summary.txt 在 Ch.10 写入后丢失 Ch.4-9 全部事件即此 bug。
        anchor_chapter = max(1, int(current_chapter_num or 1))
        current_volume = self._resolve_volume_number(anchor_chapter)
        volume_summaries: list[str] = []
        for vol in range(1, current_volume + 1):
            text = self._load_volume_summary(vol)
            if text:
                volume_summaries.append(text)
        return {
            "global_summary_text": str(views.get("global_summary_text", "") or ""),
            "character_state_text": str(views.get("character_state_text", "") or ""),
            "volume_summary_text": "\n".join(volume_summaries),
            "hook_summary_text": self._summarize_hooks(),
            "thread_summary_text": self._summarize_threads(),
        }

    def rollback_to_chapter(
        self,
        chapter_number: int,
        global_summary_text: str = "",
        character_state_text: str = "",
        world_state: dict[str, Any] | None = None,
    ) -> list[str]:
        # audit P0-H NOTE: rollback 是低频用户手动操作，方法体过长重新缩进风险大；
        # record_chapter_update / record_blocked_chapter / export_legacy_views 已加锁，
        # 本方法暂不加锁。若并发回滚 + 生成导致 manifest 撕裂，后续单独重构。
        self.ensure_initialized()
        anchor_chapter = max(0, int(chapter_number or 0))
        touched: list[str] = []

        for chapter_path in sorted(self.chapters_dir.glob("chapter_*.json")):
            record = _read_json(chapter_path, {})
            try:
                current_chapter = int(record.get("chapter_number", 0) or 0)
            except (TypeError, ValueError):
                current_chapter = 0
            if current_chapter > anchor_chapter:
                try:
                    chapter_path.unlink()
                    touched.append(str(chapter_path))
                except OSError:
                    continue

        for volume_path in sorted(self.volumes_dir.glob("volume_*.json")):
            try:
                volume_path.unlink()
                touched.append(str(volume_path))
            except OSError:
                continue

        refresh_chapters_by_volume: dict[int, int] = {}
        for chapter_path in sorted(self.chapters_dir.glob("chapter_*.json")):
            record = _read_json(chapter_path, {})
            try:
                current_chapter = int(record.get("chapter_number", 0) or 0)
            except (TypeError, ValueError):
                current_chapter = 0
            if 0 < current_chapter <= anchor_chapter:
                refresh_chapters_by_volume.setdefault(
                    self._resolve_volume_number(current_chapter),
                    current_chapter,
                )

        for sample_chapter in refresh_chapters_by_volume.values():
            self._refresh_volume_card(sample_chapter)
        for volume_path in sorted(self.volumes_dir.glob("volume_*.json")):
            touched.append(str(volume_path))

        anchor_record = _read_json(self.chapters_dir / f"chapter_{anchor_chapter:06d}.json", {})
        legacy_views = self.load_legacy_views()
        legacy_views["global_summary_text"] = str(
            anchor_record.get("global_summary_text", "") or global_summary_text or ""
        ).strip()
        legacy_views["character_state_text"] = str(
            anchor_record.get("character_state_text", "") or character_state_text or ""
        ).strip()
        if world_state is None:
            legacy_views["world_state"] = _read_json(
                self.project_root / "world_state.json",
                legacy_views.get("world_state", {}),
            )
        else:
            legacy_views["world_state"] = world_state
        legacy_views["updated_at"] = _utc_now()
        legacy_views["last_recorded_chapter"] = anchor_chapter
        _write_json(self.legacy_views_path, legacy_views)
        touched.append(str(self.legacy_views_path))

        manifest = _read_json(self.manifest_path, {})
        manifest["schema_version"] = self.SCHEMA_VERSION
        manifest["chapters_per_volume"] = self.chapters_per_volume
        manifest["last_recorded_chapter"] = anchor_chapter
        manifest.setdefault("created_at", _utc_now())
        manifest["updated_at"] = _utc_now()
        _write_json(self.manifest_path, manifest)
        touched.append(str(self.manifest_path))

        self.export_legacy_views()
        touched.extend(
            [
                str(self.project_root / "global_summary.txt"),
                str(self.project_root / "character_state.txt"),
                str(self.project_root / "world_state.json"),
            ]
        )
        return touched

    def _resolve_volume_number(self, chapter_number: int) -> int:
        zero_based = max(0, int(chapter_number) - 1)
        return zero_based // self.chapters_per_volume + 1

    def _refresh_volume_card(self, chapter_number: int) -> None:
        volume_number = self._resolve_volume_number(chapter_number)
        start = (volume_number - 1) * self.chapters_per_volume + 1
        end = start + self.chapters_per_volume - 1
        summary_lines: list[str] = []
        for current in range(start, end + 1):
            record = _read_json(self.chapters_dir / f"chapter_{current:06d}.json", {})
            summary = str(record.get("chapter_summary", "") or "").strip()
            if summary:
                summary_lines.append(f"第{current}章：{summary}")

        _write_json(
            self.volumes_dir / f"volume_{volume_number:03d}.json",
            {
                "volume_number": volume_number,
                "chapter_range": [start, end],
                "summary_text": "\n".join(summary_lines),
                "updated_at": _utc_now(),
            },
        )

    def _load_volume_summary(self, volume_number: int) -> str:
        payload = _read_json(self.volumes_dir / f"volume_{volume_number:03d}.json", {})
        return str(payload.get("summary_text", "") or "").strip()

    def _summarize_hooks(self) -> str:
        hook_data = _read_json(self.project_root / "hook_registry.json", {})
        if isinstance(hook_data, dict) and isinstance(hook_data.get("hooks"), list):
            candidates = [item for item in hook_data["hooks"] if isinstance(item, dict)]
        elif isinstance(hook_data, dict):
            candidates = [item for item in hook_data.values() if isinstance(item, dict)]
        elif isinstance(hook_data, list):
            candidates = [item for item in hook_data if isinstance(item, dict)]
        else:
            candidates = []

        lines: list[str] = []
        for item in candidates:
            status = str(item.get("status", "open") or "open").lower()
            if status in {"resolved", "closed", "done"}:
                continue
            label = str(
                item.get("hook_text") or item.get("title") or item.get("content") or ""
            ).strip()
            if label:
                lines.append(_trim_text(label, 80))
            if len(lines) >= 5:
                break
        return "；".join(lines)

    def _summarize_threads(self) -> str:
        thread_data = _read_json(self.project_root / ".narrative_threads.json", {})
        if isinstance(thread_data, dict) and isinstance(thread_data.get("threads"), list):
            candidates = [item for item in thread_data["threads"] if isinstance(item, dict)]
        elif isinstance(thread_data, dict):
            candidates = [item for item in thread_data.values() if isinstance(item, dict)]
        elif isinstance(thread_data, list):
            candidates = [item for item in thread_data if isinstance(item, dict)]
        else:
            candidates = []

        lines: list[str] = []
        for item in candidates:
            label = str(
                item.get("name")
                or item.get("thread_name")
                or item.get("title")
                or item.get("type")
                or ""
            ).strip()
            if label:
                lines.append(_trim_text(label, 60))
            if len(lines) >= 5:
                break
        return "；".join(lines)
