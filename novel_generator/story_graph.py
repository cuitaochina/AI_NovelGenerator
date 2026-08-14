# -*- coding: utf-8 -*-
"""
轻量故事知识图谱 — 纯 Python 实现，无外部依赖
从已生成章节提取实体关系，支持多跳查询和死亡角色追踪
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional, Set

logger = logging.getLogger(__name__)


class StoryGraph:
    def __init__(self, graph_dir: str):
        self.graph_path = os.path.join(graph_dir, "story_graph.json")
        self.nodes: Dict[str, Dict[str, Any]] = {}
        self.edges: List[Dict[str, Any]] = []
        self._load()

    def _load(self):
        if os.path.exists(self.graph_path):
            try:
                with open(self.graph_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.nodes = data.get("nodes", {})
                self.edges = data.get("edges", [])
            except (json.JSONDecodeError, OSError):
                pass

    def save(self):
        os.makedirs(os.path.dirname(self.graph_path) or ".", exist_ok=True)
        with open(self.graph_path, "w", encoding="utf-8") as f:
            json.dump({"nodes": self.nodes, "edges": self.edges}, f, ensure_ascii=False, indent=2)

    def add_character(self, name: str, chapter: int, **attrs):
        if name not in self.nodes:
            self.nodes[name] = {"type": "character", "first_seen": chapter}
        self.nodes[name].update(attrs)
        self.nodes[name].setdefault("type", "character")

    def add_location(self, name: str, chapter: int):
        if name not in self.nodes:
            self.nodes[name] = {"type": "location", "first_seen": chapter}

    def add_relation(self, source: str, relation: str, target: str, chapter: int):
        source_node = self.nodes.setdefault(source, {"type": "unknown", "first_seen": chapter})
        target_node = self.nodes.setdefault(target, {"type": "unknown", "first_seen": chapter})
        self.edges.append({"source": source, "target": target, "relation": relation, "chapter": chapter})

    def add_event(self, event_id: str, description: str, chapter: int, participants: List[str]):
        self.nodes[event_id] = {"type": "event", "description": description, "chapter": chapter}
        for p in participants:
            self.edges.append({"source": p, "target": event_id, "relation": "participates", "chapter": chapter})

    def mark_death(self, character: str, chapter: int, cause: str = ""):
        if character in self.nodes:
            self.nodes[character]["status"] = "dead"
            self.nodes[character]["death_chapter"] = chapter
            self.nodes[character]["death_cause"] = cause

    def is_alive(self, character: str) -> bool:
        node = self.nodes.get(character)
        if not node:
            return True
        return node.get("status", "alive") != "dead"

    def get_dead_characters(self) -> List[str]:
        return [name for name, data in self.nodes.items() if data.get("status") == "dead"]

    def query_relations(self, char: str, depth: int = 2) -> str:
        if char not in self.nodes:
            return ""
        related = set()
        lines = []
        for edge in self.edges:
            if edge["source"] == char or edge["target"] == char:
                other = edge["target"] if edge["source"] == char else edge["source"]
                if other not in related:
                    related.add(other)
                    lines.append(f"  - {char} --{edge['relation']}--> {other} (第{edge['chapter']}章)")
        if not lines:
            return ""
        return f"{char}的关系：\n" + "\n".join(lines[:15])

    def query_timeline(self, character: str) -> str:
        events = []
        for edge in self.edges:
            if edge["source"] == character and edge["target"] in self.nodes:
                node = self.nodes[edge["target"]]
                if node.get("type") == "event":
                    events.append((node.get("chapter", 0), node.get("description", "")))
        events.sort()
        if not events:
            return ""
        return f"{character}的时间线：\n" + "\n".join(f"  第{ch}章: {desc[:80]}" for ch, desc in events[:10])

    def extract_from_chapter(self, chapter_text: str, chapter_num: int, llm_adapter: Any = None):
        if not llm_adapter:
            return
        prompt = (
            "从以下章节文本中提取实体和关系，严格按 JSON 输出，不要输出其他内容：\n\n"
            f"章节文本（前4000字）：\n{chapter_text[:4000]}\n\n"
            "输出 JSON：\n"
            '{"characters": [{"name": "角色名", "status": "alive/dead/injured", "changes": "变化"}], '
            '"locations": ["地点"], '
            '"relations": [{"source": "A", "relation": "师徒/敌对/盟友", "target": "B"}], '
            '"events": [{"id": "evt_章节_序号", "description": "事件", "participants": ["A"]}]}'
        )
        try:
            response = llm_adapter.invoke(prompt)
            data = _safe_json_parse(response)
            if not data:
                return
            for c in data.get("characters", []):
                name = c.get("name", "").strip()
                if not name:
                    continue
                attrs = {}
                if c.get("status"):
                    attrs["status"] = c["status"]
                if c.get("changes"):
                    attrs["last_change"] = c["changes"]
                self.add_character(name, chapter_num, **attrs)
                if c.get("status") == "dead":
                    self.mark_death(name, chapter_num)
            for loc in data.get("locations", []):
                loc = str(loc).strip()
                if loc:
                    self.add_location(loc, chapter_num)
            for r in data.get("relations", []):
                src = r.get("source", "").strip()
                tgt = r.get("target", "").strip()
                rel = r.get("relation", "").strip()
                if src and tgt and rel:
                    self.add_relation(src, rel, tgt, chapter_num)
            for e in data.get("events", []):
                eid = e.get("id", f"evt_{chapter_num}_{len(self.nodes)}").strip()
                desc = e.get("description", "").strip()
                parts = [p.strip() for p in e.get("participants", []) if p.strip()]
                if desc:
                    self.add_event(eid, desc, chapter_num, parts)
            self.save()
        except Exception as e:
            logger.warning("图谱提取失败: %s", e)

    def build_context_for_prompt(
        self, chapter_num: int, focus_characters: Optional[List[str]] = None
    ) -> str:
        sections = []
        for char in focus_characters or []:
            if char in self.nodes:
                rel = self.query_relations(char)
                if rel:
                    sections.append(rel)
                tl = self.query_timeline(char)
                if tl:
                    sections.append(tl)
        dead = self.get_dead_characters()
        if dead:
            sections.append(f"【已死亡角色（不可在后续章节复活）】：{', '.join(dead[:20])}")
        return "\n\n".join(sections) if sections else ""


def _safe_json_parse(text: str) -> Optional[dict]:
    candidates = []
    if "```json" in text:
        s = text.index("```json") + 7
        e = text.index("```", s) if "```" in text[s:] else len(text)
        candidates.append(text[s:e])
    if "```" in text:
        s = text.index("```") + 3
        e = text.index("```", s) if "```" in text[s:] else len(text)
        candidates.append(text[s:e])
    fb = text.find("{")
    lb = text.rfind("}")
    if fb != -1 and lb != -1:
        candidates.append(text[fb : lb + 1])
    for c in candidates:
        try:
            return json.loads(c)
        except (json.JSONDecodeError, ValueError):
            continue
    return None
