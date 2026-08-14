# -*- coding: utf-8 -*-
import os
import re
import json
import copy
import logging
import threading
from typing import Dict, List, Any, Optional

from novel_generator.core.rules import CULTIVATION_REALMS

# 单一源在 novel_generator/core/rules.py；保留 _CULTIVATION_REALMS 私有名以兼容本模块内历史用法
_CULTIVATION_REALMS = CULTIVATION_REALMS

_BREAKTHROUGH_RE = re.compile(r"突破(?:至|到|入)?(?:.*?)(%s)" % "|".join(_CULTIVATION_REALMS))
_REALM_MENTION_RE = re.compile(r"(?:当前|已是|达到|稳固|境界).*?(%s)" % "|".join(_CULTIVATION_REALMS))
_DEATH_RE = re.compile(
    r"(?:^|[。！？\n,，;；])[\s]*"
    r"([\u4e00-\u9fff]{2,4}?)"
    r"(?:被杀|战死|当场|被|为|遭)?"
    r"(?:死亡|陨落|身死|毙命|气绝身亡|当场身亡)"
)

# FIX-75: Common CJK words that precede death words but are NOT character names.
# Without this filter, "他的死亡", "因为死亡", "随着死亡" etc. create false
# "{name}_已死亡" flags that corrupt world_state consistency.
_NON_NAME_CJK = frozenset({
    "他的", "她的", "它的", "因为", "随着", "那是", "这是",
    "后来", "随后", "接着", "然后", "忽然", "突然", "最终",
    "终于", "不久", "此刻", "此时", "这时", "那时", "只见",
    "正当", "一场", "这场", "那种", "这种", "如同", "仿佛",
    "血脉", "灵气", "天地", "万物", "一切", "所有", "那些", "太阳", "月亮", "星辰",
    "这些", "他们", "她们", "它们", "我们", "你们",
})

def _get_active_realms() -> list[str]:
    """Return the realm list active for this project.

    Prefers project-specific realms injected from the architecture via
    prompts.constants.get_realm_names() (set during chapter generation by
    auto_load_cultivation_from_architecture). Falls back to the standard
    hardcoded CULTIVATION_REALMS list.
    """
    try:
        from prompts.constants import get_realm_names

        runtime_realms = get_realm_names()
        if runtime_realms and len(runtime_realms) >= 2:
            return list(runtime_realms)
    except ImportError:
        pass
    return list(_CULTIVATION_REALMS)

class WorldStateManager:
    """
    World State Machine (WSM) Manager
    Responsible for tracking long-term state including inventory, health, relationships, and world flags.
    Ensures consistency across 100+ chapters.
    """
    
    STATE_FILENAME = "world_state.json"
    
    DEFAULT_STATE = {
        "meta": {
            "current_chapter": 0,
            "last_updated": "",
            "novel_version": "1.0"
        },
        "protagonist": {
            "name": "Unknown",
            "realm": "Mortal",
            "hp_status": "Healthy",
            "gold": 0,
            "inventory": [],  # List of strings or dicts
            "buffs": [],      # Active effects
            "skills": []      # Learned abilities
        },
        "relationships": {
            # "Name": {"affinity": 50, "status": "Neutral", "location": "Unknown"}
        },
        "world_flags": {
            # "event_name": True/False
        }
    }

    def __init__(self, output_dir: str):
        self.output_dir = output_dir
        self.state_path = os.path.join(output_dir, self.STATE_FILENAME)
        # audit P0-H: 7 daemon threads 并发写入 world_state.json 时无锁保护 → 文件损坏。
        # 用 RLock 保护所有 read-modify-write 路径；RLock 允许嵌套（apply_updates → save_state）。
        self._lock = threading.RLock()
        self.state = self.load_state()
        self._normalize_state()

    def load_state(self) -> Dict:
        """Load state from JSON file or return default if not exists."""
        if os.path.exists(self.state_path):
            try:
                with open(self.state_path, 'r', encoding='utf-8') as f:
                   return json.load(f)
            except Exception as e:
                logging.error(f"Failed to load world state: {e}")
                return copy.deepcopy(self.DEFAULT_STATE)
        return copy.deepcopy(self.DEFAULT_STATE)

    def _normalize_state(self) -> None:
        """Ensure self.state has all required top-level keys.

        world_state.json may be emptied to {} by a prior failed run or be
        missing keys after a partial write. Without normalization, every
        downstream subscript access (self.state["protagonist"],
        self.state["world_flags"]) raises KeyError and the entire
        finalization step fails, silently losing state tracking.
        """
        if not isinstance(self.state, dict):
            self.state = copy.deepcopy(self.DEFAULT_STATE)
            return
        for key, default_val in self.DEFAULT_STATE.items():
            if key not in self.state or self.state[key] is None:
                self.state[key] = copy.deepcopy(default_val)

    def save_state(self):
        """Save current state to JSON file."""
        with self._lock:
            try:
                with open(self.state_path, 'w', encoding='utf-8') as f:
                    json.dump(self.state, f, indent=2, ensure_ascii=False)
                logging.info(f"World state saved to {self.state_path}")
            except Exception as e:
                logging.error(f"Failed to save world state: {e}")

    def initialize_state(self, architecture_content: str, protagonist_name: str):
        """
        Initialize state from novel architecture.
        Should be called when generating the first chapter or resetting.
        """
        with self._lock:
            self.state = copy.deepcopy(self.DEFAULT_STATE)
            self.state["protagonist"]["name"] = protagonist_name
            # Potential future enhancement: Parse architecture_content to extract initial state
            self.save_state()
            logging.info(f"World state initialized for protagonist: {protagonist_name}")

    def get_state_snapshot(self) -> str:
        """
        Generate a formatted string for Prompt Injection.
        """
        p = self.state.get("protagonist", {})
        
        # Format Inventory
        inventory = p.get("inventory", [])
        inv_str = ", ".join([i['name'] if isinstance(i, dict) else str(i) for i in inventory]) if inventory else "Empty"
        
        # Format Status
        hp_status = p.get("hp_status", "Healthy")
        buffs = ", ".join(p.get("buffs", [])) if p.get("buffs") else "None"
        realm = p.get("realm", "Unknown")
        
        snapshot = (
            f"【Current World State (STRICTLY CONSISTENT)】\n"
            f"- Protagonist: {p.get('name', 'Unknown')}\n"
            f"- Current Realm: {realm}\n"
            f"- Health Status: {hp_status}\n"
            f"- Active Buffs/Debuffs: {buffs}\n"
            f"- Inventory: {inv_str}\n"
            f"- World Context: {self._format_world_flags()}"
        )
        return snapshot

    def _format_world_flags(self) -> str:
        flags = self.state.get("world_flags", {})
        active_flags = [k for k, v in flags.items() if v]
        return ", ".join(active_flags) if active_flags else "Standard State"

    def apply_updates(self, updates: Dict):
        """
        Apply updates generated by the State Updater Agent.
        updates format expected:
        {
            "protagonist": {"hp_status": "...", "add_inventory": [...], "remove_inventory": [...]},
            "world_flags": {"new_flag": True}
        }
        """
        if not updates:
            return

        # audit P0-H: read-modify-write 序列必须原子；inventory.remove_list.remove() 等可变操作
        # 在并发下会撕裂 self.state 结构。RLock 允许嵌套调用 save_state。
        with self._lock:
            p_updates = updates.get("protagonist", {})
            # Defensive: world_state.json may be missing the protagonist block
            # (e.g. emptied to {} by a prior failed run). Ensure it exists before
            # any read-modify-write, otherwise apply_updates raises KeyError.
            self.state.setdefault("protagonist", copy.deepcopy(self.DEFAULT_STATE["protagonist"]))
            
            # Update scalar fields
            if "realm" in p_updates:
                self.state["protagonist"]["realm"] = p_updates["realm"]
            if "hp_status" in p_updates:
                self.state["protagonist"]["hp_status"] = p_updates["hp_status"]
            if "gold_change" in p_updates:
                current_gold = self.state["protagonist"].get("gold", 0)
                self.state["protagonist"]["gold"] = current_gold + int(p_updates["gold_change"])
                
            # Update Inventory
            if "add_inventory" in p_updates:
                for item in p_updates["add_inventory"]:
                    # Ensure simple string or dict structure
                    self.state["protagonist"]["inventory"].append(item)
            
            if "remove_inventory" in p_updates:
                 # Simple removal logic (by name)
                 remove_list = p_updates["remove_inventory"]
                 current_inv = self.state["protagonist"]["inventory"]
                 new_inv = []
                 for item in current_inv:
                     item_name = item['name'] if isinstance(item, dict) else str(item)
                     if item_name not in remove_list:
                         new_inv.append(item)
                     else:
                         remove_list.remove(item_name) # Remove one instance
                 self.state["protagonist"]["inventory"] = new_inv

            # Update Flags
            w_updates = updates.get("world_flags", {})
            for k, v in w_updates.items():
                self.state.setdefault("world_flags", {})
                self.state["world_flags"][k] = v

            self.save_state()

    def extract_structured_facts(self, chapter_content: str) -> Dict:
        """Deterministic extraction of structured facts from chapter text using regex.

        This runs BEFORE the LLM step and extracts facts that must not be missed:
        cultivation realm changes, character deaths. Failure here is a hard error.
        """
        updates: Dict[str, Any] = {}
        p_updates: Dict[str, Any] = {}

        active_realms = _get_active_realms()
        bt_re = re.compile(
            r"突破(?:至|到|入)?(?:.*?)(" + "|".join(active_realms) + ")"
        )
        rm_re = re.compile(
            r"(?:当前|已是|达到|稳固|境界).*?(" + "|".join(active_realms) + ")"
        )

        bt_match = bt_re.search(chapter_content)
        if bt_match:
            new_realm = bt_match.group(1)
            current_realm = self.state.get("protagonist", {}).get("realm", "")
            if new_realm != current_realm:
                p_updates["realm"] = new_realm
                logging.info(f"确定性提取：境界变更 {current_realm} → {new_realm}")

        if not p_updates.get("realm"):
            rm_match = rm_re.search(chapter_content)
            if rm_match:
                mentioned_realm = rm_match.group(1)
                current_realm = self.state.get("protagonist", {}).get("realm", "")
                if mentioned_realm != current_realm and mentioned_realm in active_realms:
                    idx_new = active_realms.index(mentioned_realm)
                    idx_cur = active_realms.index(current_realm) if current_realm in active_realms else -1
                    if idx_new > idx_cur:
                        p_updates["realm"] = mentioned_realm
                        logging.info(f"确定性提取：境界更新 {current_realm} → {mentioned_realm}")

        known_names = set(self.state.get("relationships", {}).keys())
        protagonist_name = self.state.get("protagonist", {}).get("name", "")
        if protagonist_name:
            known_names.add(protagonist_name)
        for death_match in _DEATH_RE.finditer(chapter_content):
            dead_name = death_match.group(1)
            if not dead_name or len(dead_name) < 2:
                continue
            if dead_name in _NON_NAME_CJK:
                continue
            # If we have known character names, prefer them; otherwise accept
            # any clause-initial name (early chapters may introduce new chars).
            if known_names and dead_name not in known_names:
                continue
            flags = self.state.setdefault("world_flags", {})
            flag_key = f"{dead_name}_已死亡"
            if not flags.get(flag_key):
                flags[flag_key] = True
                logging.info(f"确定性提取：角色死亡 → {dead_name}")

        if p_updates:
            updates["protagonist"] = p_updates

        return updates

    def update_state_from_chapter(self, chapter_content: str, llm_adapter):
        """Update world state: deterministic extraction first, then LLM enrichment."""
        deterministic_updates = self.extract_structured_facts(chapter_content)
        if deterministic_updates:
            self.apply_updates(deterministic_updates)

        snapshot = self.get_state_snapshot()
        
        prompt = f"""You are the **World State Manager** database system.
Your job is to read the new chapter and output a JSON Patch to update the world state.

### Current World State
{snapshot}

### New Chapter Content
{chapter_content}

### Instructions
1. Analyze the chapter for any of the following changes:
   - **Health Change**: injuries, healing, poisoning, death.
   - **Inventory Change**: items obtained (loot, gift, buy) or lost (used, broken, sold).
   - **Realm Change**: breakthrough or regression in cultivation base.
   - **Wealth Change**: gold/spirit stones gained or spent.
   - **World Events**: key plot flags that should be permanently recorded (e.g. "Sect War Started").

2. **Strict Rules**:
   - Only output changes that EXPLICITLY happened in the text.
   - If no change, return empty JSON.
   - "Inventory" items should be specific nouns.
   - Return valid JSON only.

### Output values
Return a JSON object with ONLY the fields that need updating.
Format:
{{
    "protagonist": {{
        "hp_status": "new status string",
        "realm": "new realm string",
        "gold_change": +100 or -50,
        "add_inventory": ["Item Name 1", "Item Name 2"],
        "remove_inventory": ["Item Name Used"]
    }},
    "world_flags": {{
        "event_name": true
    }}
}}

### Output
JSON only:"""
        
        try:
            logging.info("State Updater Agent analyzing chapter...")
            response = llm_adapter.invoke(prompt)
            
            # Simple cleaning
            json_str = response.strip()
            if "```json" in json_str:
                json_str = json_str.split("```json")[1].split("```")[0]
            elif "```" in json_str:
                json_str = json_str.split("```")[1].split("```")[0]
            
            if not json_str.strip():
                return

            try:
                updates = json.loads(json_str)
            except (json.JSONDecodeError, ValueError):
                # LLM 常把 JSON 包裹在散文里或夹带尾随文本，尝试提取首个 {...} 对象
                start = json_str.find("{")
                if start != -1:
                    depth = 0
                    end = -1
                    for i, ch in enumerate(json_str[start:], start):
                        if ch == "{":
                            depth += 1
                        elif ch == "}":
                            depth -= 1
                            if depth == 0:
                                end = i + 1
                                break
                    if end != -1:
                        updates = json.loads(json_str[start:end])
                    else:
                        raise
                else:
                    raise
            logging.info(f"State Updates detected: {updates}")
            self.apply_updates(updates)

        except (json.JSONDecodeError, ValueError, TypeError, KeyError) as e:
            # JSON 解析失败时记录原始响应摘要，便于诊断跨章状态漂移
            raw_preview = response if "response" in dir() else "<no_response>"
            logging.error(
                "State Update Agent JSON parse failed: %s | raw_response_preview=%.400s",
                e, raw_preview,
            )

        # FIX-127: Always persist the (normalized) state, even when no
        # updates were extracted. Without this, world_state.json stays as
        # {} when a chapter has no deterministic facts and the LLM returns
        # empty JSON - the constructor normalizes self.state in memory but
        # never writes it back, so every subsequent chapter generates with
        # no world-state context (broken cross-chapter continuity).
        self.save_state()
