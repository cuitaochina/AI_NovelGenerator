# -*- coding: utf-8 -*-
"""
跨章悬念生命周期管理 (Hook Tracker)
追踪悬念/伏笔的埋设与回收，检测超期未回收的悬念，生成提醒prompt。
"""

import re
import json
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


# 通用 CJK 子串过滤集 — 这些 2-4 字组合常见但无区分力，
# 不应用作悬念回收的关键词匹配（如「这是」「他的」「看着」等）。
# 解决原 check_resolutions 用任意 CJK 2-4 字匹配导致的误报。
_GENERIC_CJK_STOPWORDS = frozenset({
    # 代词/指示词
    "这是", "那是", "这个", "那个", "这些", "那些", "他们", "我们", "你们",
    "自己", "对方", "什么", "为何", "如何", "他的", "她的", "它的", "我的",
    "一个", "两个", "三个", "几个", "一些", "此种", "此种", "此时",
    # 通用动词/动作
    "看着", "说道", "想到", "知道", "发现", "明白", "心中", "眼中", "脸上",
    "手里", "身上", "眼前", "面前", "身后", "身旁", "身后", "身后",
    "走了", "来了", "去了", "回了", "到了", "起了", "落下", "拿起",
    "开始", "结束", "继续", "忽然", "突然", "终于", "于是", "因此",
    # 通用副词/连词
    "此刻", "当时", "之后", "之前", "后来", "马上", "立刻", "顿时",
    "然而", "不过", "但是", "虽然", "尽管", "即使", "除非", "一旦",
    "似乎", "好像", "也许", "可能", "应该", "大概", "或许", "必定",
    # 通用形容词/感叹
    "这是", "那是", "什么", "怎么", "为何", "如何",
    "不错", "不好", "不行", "不能", "不会", "不要",
})


class HookTracker:
    """悬念/伏笔生命周期管理器"""
    
    REGISTRY_FILE = "hook_registry.json"
    DEFAULT_OVERDUE_THRESHOLD = 20  # 超过20章未回收视为超期
    
    # 悬念埋设关键词模式
    PLANT_PATTERNS = [
        r'(?:一个|这个)(?:谜团|秘密|疑问|悬念)',
        r'(?:究竟|到底)(?:是什么|为什么|怎么回事)',
        r'(?:日后|将来|以后|终有一天)(?:再|必)',
        r'(?:暗暗记|默默记|牢牢记)',
        r'(?:留下|埋下)(?:了)?(?:一个|这个)?(?:伏笔|隐患|种子)',
        r'此事(?:尚|还|并)(?:未|没)',
        r'(?:谁也)?(?:不知|没想到|没料到)',
        r'(?:这|那)(?:股|道|丝)(?:神秘|诡异|奇怪|异样)(?:的)?(?:力量|气息|感觉)',
    ]
    
    # 悬念回收关键词模式
    RESOLVE_PATTERNS = [
        r'(?:原来|终于|果然|竟然)(?:是|如此)',
        r'(?:谜底|真相|答案)(?:终于|最终)?(?:揭开|揭晓|大白)',
        r'(?:当初|那时|之前)(?:的)?(?:谜团|疑问|伏笔)',
        r'终于(?:明白|理解|知道|想通)(?:了)?(?:当初|那时)',
        r'一切(?:真相|谜团)(?:大白|揭晓)',
        # FIX-66: broader natural resolution language for literary fiction
        r'(?:原来|果然|竟然)(?:如此|这样|这|是)',
        r'(?:他|她|它|这|那)(?:终于|终于)?(?:明白|理解|知道|看懂|看清|想通)',
        r'(?:真相|谜底|秘密|答案)(?:浮现|显出|水落石出|了然|清晰)',
        r'(?:解开了?|揭穿了?|点破了?|道破了?|戳穿了?)',
        r'(?:一切|所有)(?:都)?(?:明了|了然|清楚|清晰)',
        r'(?:拼图|线索|碎片)(?:终于|最终|都|全部)?(?:拼(?:凑)?成|连成|完整)',
        r'(?:呼应|照应|对应)(?:了|上)?(?:前文|之前|当初|那时)',
    ]
    
    def __init__(
        self,
        novel_path: str,
        architecture_keywords: Optional[List[str]] = None,
    ):
        self.novel_path = Path(novel_path)
        self.registry_file = self.novel_path / self.REGISTRY_FILE
        self._registry = self._load_registry()
        # architecture-driven 关键词：若调用方未提供则自动 lazy 加载
        # （失败时降级为空集，向后兼容）
        if architecture_keywords is None:
            architecture_keywords = self._auto_load_architecture_keywords()
        self._arch_keywords: set = set(architecture_keywords) if architecture_keywords else set()

    def _auto_load_architecture_keywords(self) -> List[str]:
        """
        从 novel_path 推断并加载架构驱动的关键词集合（角色名、地点、血脉、势力等）。
        失败时返回空列表（向后兼容；调用方无感知）。
        """
        keywords: List[str] = []
        try:
            # lazy import 避免模块级循环依赖
            from novel_generator.architecture_parser import ArchitectureParser

            # 推断架构文件路径：novel_path 目录下的 Novel_architecture.txt
            arch_file = self.novel_path / "Novel_architecture.txt"
            if not arch_file.exists():
                return keywords

            parser = ArchitectureParser(str(arch_file))
            parser.parse()
            data = parser.data

            # 主角/女主/反派
            if parser.protagonist and parser.protagonist != parser.DEFAULT_PROTAGONIST:
                keywords.append(parser.protagonist)
            if parser.antagonist and parser.antagonist != parser.DEFAULT_ANTAGONIST:
                keywords.append(parser.antagonist)
            for fl in parser.female_leads:
                if fl:
                    keywords.append(fl)

            # 全部角色名
            for name in data.characters.keys():
                if name and len(name) >= 2:
                    keywords.append(name)

            # 世界区域
            for region in parser.world_regions:
                if region and len(region) >= 2:
                    keywords.append(region)

            # 血脉
            for bloodline in data.bloodlines.keys():
                if bloodline and len(bloodline) >= 2:
                    keywords.append(bloodline)

            # 去重 + 过滤过短（<2 字的没有区分力）
            seen = set()
            unique: List[str] = []
            for kw in keywords:
                if kw and len(kw) >= 2 and kw not in seen:
                    seen.add(kw)
                    unique.append(kw)
            return unique
        except Exception as e:
            logger.warning(f"自动加载 architecture 关键词失败，降级为空集: {e}")
            return []
    
    def _load_registry(self) -> Dict[str, Any]:
        """加载悬念注册表"""
        if self.registry_file.exists():
            try:
                with open(self.registry_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                data.setdefault("hooks", [])
                data.setdefault("stats", {})
                data["stats"].setdefault("total_planted", 0)
                data["stats"].setdefault("total_resolved", 0)
                return data
            except Exception as e:
                logger.warning(f"加载悬念注册表失败: {e}")
        return {"hooks": [], "stats": {"total_planted": 0, "total_resolved": 0}}

    def _save_registry(self):
        """保存悬念注册表"""
        try:
            with open(self.registry_file, 'w', encoding='utf-8') as f:
                json.dump(self._registry, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"保存悬念注册表失败: {e}")
    
    def register_hooks(self, content: str, chapter_num: int):
        """
        从章节中提取并登记悬念
        """
        for pattern in self.PLANT_PATTERNS:
            matches = re.finditer(pattern, content)
            for match in matches:
                # 提取上下文
                start = max(0, match.start() - 30)
                end = min(len(content), match.end() + 30)
                context = content[start:end].replace('\n', ' ').strip()
                
                # 避免重复登记
                is_duplicate = any(
                    h.get('context', '')[:20] == context[:20] 
                    for h in self._registry["hooks"]
                    if h.get('planted_chapter') == chapter_num
                )
                if is_duplicate:
                    continue
                
                hook = {
                    "id": f"hook_{chapter_num}_{len(self._registry['hooks'])}",
                    "status": "open",
                    "planted_chapter": chapter_num,
                    "resolved_chapter": None,
                    "context": context,
                    "keyword": match.group(),
                    "planted_at": datetime.now().isoformat()
                }
                self._registry["hooks"].append(hook)
                # Safe increment: ensure key exists even if registry was
                # corrupted by a partial write or older code version.
                self._registry["stats"]["total_planted"] = (
                    self._registry["stats"].get("total_planted", 0) + 1
                )
                logger.info(f"🎣 登记悬念: 第{chapter_num}章 - '{context[:30]}...'")
        
        self._save_registry()
    
    def _extract_resolution_keywords(self, hook_context: str) -> List[str]:
        """
        从 hook 上下文中提取有意义的关键词，用于判断本章是否回收了悬念。

        两层设计（architecture-driven 优先，CJK 子串降级）：
        1. **优先匹配 architecture 关键词**（高区分力）：检查 self._arch_keywords 中
           哪些出现在 hook_context 中。这些是角色名/地点/血脉等真有意义的实体。
        2. **降级到 CJK 2-4 字子串**（向后兼容）：若 layer 1 不足 3 个，从 hook_context
           中提取 2-4 字 CJK 子串，但过滤掉 _GENERIC_CJK_STOPWORDS（通用但无区分力的词）。

        返回至多 3 个关键词。
        """
        keywords: List[str] = []

        # Layer 1: architecture-driven（高区分力）
        if self._arch_keywords:
            arch_matches = [kw for kw in self._arch_keywords if kw in hook_context]
            keywords.extend(arch_matches[:3])

        # Layer 2: fallback 到 CJK 2-4 字子串（向后兼容）
        if len(keywords) < 3:
            cjk_substrings = re.findall(r'[\u4e00-\u9fff]{2,4}', hook_context)
            # 子串关系过滤：若任一 stopword 是子串则丢弃（如「那是他看着」含「那是」→过滤）
            filtered = [
                s for s in cjk_substrings
                if not any(stop in s for stop in _GENERIC_CJK_STOPWORDS)
            ]
            # 去重保留顺序
            seen = set(keywords)
            for s in filtered:
                if s not in seen:
                    seen.add(s)
                    keywords.append(s)
                if len(keywords) >= 3:
                    break

        return keywords[:3]

    def check_resolutions(self, content: str, chapter_num: int):
        """
        检测本章是否回收了旧悬念
        """
        resolved_count = 0

        # Layer 1: Regex-gated resolution detection (explicit resolution language)
        for pattern in self.RESOLVE_PATTERNS:
            if re.search(pattern, content):
                for hook in self._registry["hooks"]:
                    if hook["status"] == "open":
                        hook_keywords = self._extract_resolution_keywords(
                            hook.get("context", "")
                        )
                        if any(kw in content for kw in hook_keywords):
                            hook["status"] = "resolved"
                            hook["resolved_chapter"] = chapter_num
                            resolved_count += 1
                            self._registry["stats"]["total_resolved"] = (
                                self._registry["stats"].get("total_resolved", 0) + 1
                            )
                            logger.info(f"✅ 悬念回收(regex): {hook['context'][:30]}... (第{hook['planted_chapter']}→{chapter_num}章)")
                            break

        # Layer 2 (FIX-66): Context-keyword overlap without regex gate.
        # Literary novels rarely use cliche "谜底揭开" phrases. Detect resolution
        # when architecture keywords (character/location/item names) from an
        # open hook co-occur in the current chapter, indicating the same
        # plot thread is being revisited. Only for hooks planted >= 2 chapters
        # ago to avoid false positives from immediate continuation.
        for hook in self._registry["hooks"]:
            if hook["status"] != "open":
                continue
            planted = hook.get("planted_chapter", 0)
            if chapter_num - planted < 2:
                continue
            hook_keywords = self._extract_resolution_keywords(
                hook.get("context", "")
            )
            if not hook_keywords:
                continue
            arch_kws = [kw for kw in hook_keywords if kw in self._arch_keywords]
            if arch_kws:
                min_match = min(2, len(arch_kws))
                matched = sum(1 for kw in arch_kws if kw in content)
            else:
                min_match = len(hook_keywords)
                matched = sum(1 for kw in hook_keywords if kw in content)
            if matched >= min_match and matched > 0:
                hook["status"] = "resolved"
                hook["resolved_chapter"] = chapter_num
                resolved_count += 1
                self._registry["stats"]["total_resolved"] = (
                    self._registry["stats"].get("total_resolved", 0) + 1
                )
                logger.info(f"✅ 悬念回收(context): {hook['context'][:30]}... (第{hook['planted_chapter']}→{chapter_num}章)")

        if resolved_count > 0:
            self._save_registry()
        return resolved_count
    
    def get_overdue_hooks(self, current_chapter: int, 
                          threshold: int = None) -> List[Dict]:
        """
        获取超期未回收的悬念
        """
        threshold = threshold or self.DEFAULT_OVERDUE_THRESHOLD
        overdue = []
        for hook in self._registry["hooks"]:
            if hook["status"] == "open":
                age = current_chapter - hook["planted_chapter"]
                if age >= threshold:
                    overdue.append({
                        "hook": hook,
                        "age": age,
                        "urgency": "critical" if age > threshold * 2 else "warning"
                    })
        
        return sorted(overdue, key=lambda x: x["age"], reverse=True)
    
    def generate_reminder_prompt(self, current_chapter: int) -> str:
        """
        生成悬念提醒prompt，注入到下一章生成中
        """
        overdue = self.get_overdue_hooks(current_chapter)
        if not overdue:
            return ""
        
        lines = ["\n【🎣 悬念回收提醒】以下伏笔已埋设较久，请考虑在近期章节中回收："]
        for item in overdue[:5]:  # 最多提醒5个
            hook = item["hook"]
            urgency_icon = "🔴" if item["urgency"] == "critical" else "🟡"
            lines.append(
                f"  {urgency_icon} 第{hook['planted_chapter']}章埋设 "
                f"(已{item['age']}章): {hook['context'][:40]}..."
            )
        
        return "\n".join(lines)
    
    def get_stats(self) -> Dict[str, Any]:
        """获取悬念统计"""
        open_hooks = sum(1 for h in self._registry["hooks"] if h["status"] == "open")
        resolved_hooks = sum(1 for h in self._registry["hooks"] if h["status"] == "resolved")
        return {
            "total": len(self._registry["hooks"]),
            "open": open_hooks,
            "resolved": resolved_hooks,
            "resolution_rate": resolved_hooks / max(len(self._registry["hooks"]), 1)
        }
