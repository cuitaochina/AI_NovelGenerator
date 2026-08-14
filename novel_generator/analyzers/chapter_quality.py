# -*- coding: utf-8 -*-
"""
章节质量分析器
自动评估已生成章节的质量，检测潜在问题

维度设计原则：
- 文学质量通用指标，不绑定特定题材（修仙/都市/科幻均适用）
- 基于文本分析可检测的模式，而非主观判断
- 每个维度有明确的计算方法和改进方向
"""

import os
import re
from collections import Counter
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass


@dataclass
class QualityScore:
    """质量评分结果"""

    dimension: str
    score: float  # 0.0 - 1.0
    weight: float
    details: str


class ChapterQualityAnalyzer:
    """
    章节质量分析器 — 基于文学质量通用维度

    9个评分维度（genre-agnostic）：
    1. word_count       — 字数合理度
    2. dialogue_quality — 对话自然度
    3. show_vs_tell     — 展示vs讲述比例
    4. repetition       — 重复检测
    5. scene_variety    — 场景多样性
    6. ending_hook      — 结尾钩子质量
    7. opening_quality  — 开头吸引力
    8. format_clean     — 格式清洁度
    9. pacing_rhythm    — 节奏韵律
    """

    # ---- 讲述型(telling)标记词 ----
    # 这些词出现过多意味着作者在"告诉"而非"展示"
    TELLING_MARKERS = [
        "他觉得",
        "她觉得",
        "他感到",
        "她感到",
        "他心想",
        "她心想",
        "他知道",
        "她知道",
        "他明白",
        "她明白",
        "他意识到",
        "她意识到",
        "他发现",
        "她发现",
        "他认为",
        "她认为",
        "他注意到",
        "她注意到",
        "看起来",
        "看上去",
        "似乎",
        "好像",
        "仿佛",
        "非常",
        "十分",
        "极其",
        "特别",
        "相当",
        "很",
        "真",
        "好",
        "太",
    ]

    # ---- 展示型(showing)标记词 ----
    # 这些词意味着作者在通过动作/感官来"展示"
    SHOWING_MARKERS = [
        "皱眉",
        "微笑",
        "叹气",
        "摇头",
        "点头",
        "耸肩",
        "握紧",
        "颤抖",
        "后退",
        "转身",
        "停步",
        "加速",
        "声音",
        "目光",
        "眼神",
        "表情",
        "动作",
        "步伐",
        "金光",
        "寒光",
        "光芒",
        "阴影",
        "风",
        "雨",
        "香",
        "臭",
        "甜",
        "苦",
        "冷",
        "热",
    ]

    # ---- 结尾钩子类型 ----
    HOOK_PATTERNS = [
        # 悬念式
        r"[？?]\s*[」\"]?\s*$",  # 章节以问号结尾
        r"(然而|但是|不过|却|谁知|哪知|怎料).{0,30}$",
        # 反转式
        r"(竟然|居然|没想到|出乎意料|万万没有).{0,40}$",
        # 危机式
        r"(危险|杀机|威胁|逼近|冲来|袭来|降临).{0,30}$",
        # 中断式
        r"(就在这时|突然|忽然|就在此刻).{0,30}$",
        # 系统提示式
        r"(叮|系统|任务|提示|警告|觉醒).{0,30}$",
        # 情感张力式
        r"(心跳|呼吸|瞳孔|握紧|后退).{0,30}$",
        # 伏笔式
        r"(秘密|真相|隐藏|背后|不为人知).{0,30}$",
    ]

    # ---- 开头吸引力模式 ----
    WEAK_OPENING_PATTERNS = [
        r"^.{0,20}(他|她|它)(的)?(名|叫|是)",  # "他叫XXX"
        r"^.{0,20}(今天|昨天|这一天|此时|此时此刻)",  # 时间平铺
        r"^.{0,20}(在这个|在那|在一片)",  # 空间平铺
    ]

    STRONG_OPENING_PATTERNS = [
        r'^[「"\'"]\s*',  # 以对话开头
        r"^.{0,15}(！|!|——)",  # 以感叹号或破折号开头
        r"^.{0,20}(突然|忽然|就在|猛然|刹那)",  # 动态开头
        r"^.{0,20}(杀|剑|拳|轰|碎|断|裂)",  # 动作开头
        r"^.{0,30}(不行|不要|住手|快跑|小心)",  # 紧急开头
    ]

    # ---- 格式问题检测 ----
    FORMAT_ISSUE_PATTERNS = [
        (r"#{1,6}\s", "Markdown标题"),
        (r"\*{1,2}[^*]+\*{1,2}", "Markdown粗斜体"),
        (r"`[^`]+`", "Markdown代码"),
        (r"\[.*?\]\(.*?\)", "Markdown链接"),
        (r"^[-*+]\s", "Markdown列表"),
        (r"```", "Markdown代码块"),
        (r"【[^】]*】.*【[^】]*】.*【[^】]*】", "连续方括号标记(>3)"),
    ]

    # ---- 评分维度权重 ----
    DIMENSION_WEIGHTS = {
        "word_count": 0.10,
        "dialogue_quality": 0.15,
        "show_vs_tell": 0.15,
        "repetition": 0.15,
        "scene_variety": 0.12,
        "ending_hook": 0.10,
        "opening_quality": 0.08,
        "format_clean": 0.08,
        "pacing_rhythm": 0.07,
    }

    def __init__(self, chapters_dir: str = None, novel_path: str = None):
        self.chapters_dir = chapters_dir
        self.novel_path = novel_path

    def analyze_chapter(self, content: str, chapter_num: int = None) -> Dict:
        """
        分析单章质量

        Args:
            content: 章节内容
            chapter_num: 章节号（可选，用于上下文判断）

        Returns:
            {
                "scores": {dimension: QualityScore},
                "weighted_score": float,
                "issues": [str],
                "suggestions": [str]
            }
        """
        scores = {}

        # 1. 字数合理度
        scores["word_count"] = self._check_word_count(content)

        # 2. 对话自然度
        scores["dialogue_quality"] = self._check_dialogue_quality(content)

        # 3. 展示vs讲述
        scores["show_vs_tell"] = self._check_show_vs_tell(content)

        # 4. 重复检测
        scores["repetition"] = self._check_repetition(content)

        # 5. 场景多样性
        scores["scene_variety"] = self._check_scene_variety(content)

        # 6. 结尾钩子
        scores["ending_hook"] = self._check_ending_hook(content)

        # 7. 开头质量
        scores["opening_quality"] = self._check_opening_quality(content)

        # 8. 格式清洁度
        scores["format_clean"] = self._check_format_cleanliness(content)

        # 9. 节奏韵律
        scores["pacing_rhythm"] = self._check_pacing_rhythm(content)

        # 计算加权总分
        weighted_score = sum(scores[dim].score * self.DIMENSION_WEIGHTS[dim] for dim in scores)

        # 识别问题
        issues = self._identify_issues(scores, chapter_num)

        # 生成建议
        suggestions = self._generate_suggestions(scores, issues)

        return {
            "scores": scores,
            "weighted_score": weighted_score,
            "issues": issues,
            "suggestions": suggestions,
        }

    # ================================================================
    # 评分维度实现
    # ================================================================

    def _check_word_count(self, content: str) -> QualityScore:
        """检查字数是否在合理范围"""
        chinese_chars = len(re.findall(r"[\u4e00-\u9fff]", content))

        if 4000 <= chinese_chars <= 6000:
            score = 1.0
            details = f"字数{chinese_chars}，在理想范围内"
        elif 3000 <= chinese_chars < 4000 or 6000 < chinese_chars <= 7000:
            score = 0.8
            details = f"字数{chinese_chars}，略微偏离理想范围(4000-6000)"
        elif 2000 <= chinese_chars < 3000 or 7000 < chinese_chars <= 8000:
            score = 0.6
            details = f"字数{chinese_chars}，偏离理想范围"
        else:
            score = 0.3
            details = f"字数{chinese_chars}，显著偏离理想范围(4000-6000)"

        return QualityScore("字数合理度", score, self.DIMENSION_WEIGHTS["word_count"], details)

    def _check_dialogue_quality(self, content: str) -> QualityScore:
        """
        检查对话质量：
        - 对话占合理比例（不是纯对话，也不是无对话）
        - 对话不全是短句（有长有短）
        - 对话标签(说/道/问)不过于单一
        """
        # 统计对话
        dialogue_lines = re.findall(r'[「"\'"][^」"\'\"]+[」"\'\"]', content)
        dialogue_count = len(dialogue_lines)

        # 统计对话标签多样性
        tags = re.findall(
            r'[」"\'\"]\s*([他她它他们它们]?[说道问答叫喊吼嚷嘀咕低声])[：:，,。.！!?？]', content
        )
        tag_variety = len(set(tags)) if tags else 0

        # 统计总行数
        lines = [l for l in content.split("\n") if l.strip()]
        line_count = max(len(lines), 1)
        dialogue_ratio = dialogue_count / line_count

        # 对话比例评分（理想15%-40%）
        if 0.15 <= dialogue_ratio <= 0.40 and dialogue_count >= 8:
            ratio_score = 1.0
        elif 0.10 <= dialogue_ratio <= 0.50 and dialogue_count >= 5:
            ratio_score = 0.8
        elif dialogue_count >= 3:
            ratio_score = 0.6
        elif dialogue_count >= 1:
            ratio_score = 0.4
        else:
            ratio_score = 0.2

        # 标签多样性评分
        if tag_variety >= 4:
            tag_score = 1.0
        elif tag_variety >= 2:
            tag_score = 0.7
        elif tag_variety >= 1:
            tag_score = 0.5
        else:
            tag_score = 0.3

        score = ratio_score * 0.7 + tag_score * 0.3

        details = f"对话{dialogue_count}处(占比{dialogue_ratio:.0%})，标签种类{tag_variety}"
        return QualityScore("对话质量", score, self.DIMENSION_WEIGHTS["dialogue_quality"], details)

    def _check_show_vs_tell(self, content: str) -> QualityScore:
        """
        检查展示(Showing)vs讲述(Telling)比例

        好的小说应该多用展示（通过动作、感官描写来传达情感）
        而非讲述（直接告诉读者角色的感受）
        """
        telling_count = sum(content.count(marker) for marker in self.TELLING_MARKERS)
        showing_count = sum(content.count(marker) for marker in self.SHOWING_MARKERS)

        total = telling_count + showing_count
        if total == 0:
            # 没有任何标记词，无法判断，给中等分
            score = 0.6
            details = "未检测到明显的展示/讲述标记词"
            return QualityScore(
                "展示vs讲述", score, self.DIMENSION_WEIGHTS["show_vs_tell"], details
            )

        show_ratio = showing_count / total

        # 理想：展示占比60-80%
        if 0.60 <= show_ratio <= 0.80:
            score = 1.0
        elif 0.45 <= show_ratio <= 0.90:
            score = 0.8
        elif 0.30 <= show_ratio < 0.45:
            score = 0.6
        elif show_ratio > 0.90:
            # 几乎全是展示，可能缺少内心活动
            score = 0.7
        else:
            score = 0.4

        details = f"展示{showing_count}处，讲述{telling_count}处，展示占比{show_ratio:.0%}"
        return QualityScore("展示vs讲述", score, self.DIMENSION_WEIGHTS["show_vs_tell"], details)

    def _check_repetition(self, content: str) -> QualityScore:
        """
        检测重复问题：
        - 连续重复句式（如多个"他知道..."开头）
        - 高频重复短语（>5次/万字）
        - 段落首句重复模式
        """
        chinese_text = re.findall(r"[\u4e00-\u9fff]+", content)
        if not chinese_text:
            return QualityScore(
                "重复检测", 0.5, self.DIMENSION_WEIGHTS["repetition"], "无中文文本可分析"
            )

        full_text = "".join(chinese_text)
        char_count = len(full_text)

        # 1. 检测4字短语重复
        phrases_4 = Counter()
        for i in range(len(full_text) - 3):
            phrase = full_text[i : i + 4]
            # 过滤掉纯标点和常见虚词组合
            if not re.match(r"^[的了是在有和与]", phrase):
                phrases_4[phrase] += 1

        # 每万字允许的最高重复次数
        per_10k = char_count / 10000 if char_count > 0 else 1
        high_freq_phrases = {p: c for p, c in phrases_4.items() if c / max(per_10k, 0.5) > 5}

        # 2. 检测段首重复
        paragraphs = [p.strip() for p in content.split("\n") if p.strip() and len(p.strip()) > 20]
        if paragraphs:
            first_chars = [p[:6] for p in paragraphs]
            first_char_counter = Counter(first_chars)
            repeated_starts = {k: v for k, v in first_char_counter.items() if v >= 3}
        else:
            repeated_starts = {}

        # 3. 检测连续重复句式（连续3段以上同模式开头）
        consecutive_pattern_count = 0
        if paragraphs:
            for i in range(2, len(paragraphs)):
                p1_start = paragraphs[i - 2][:4]
                p2_start = paragraphs[i - 1][:4]
                p3_start = paragraphs[i][:4]
                if p1_start == p2_start == p3_start:
                    consecutive_pattern_count += 1

        # 综合评分
        penalty = 0
        if high_freq_phrases:
            penalty += min(len(high_freq_phrases) * 0.1, 0.4)
        if repeated_starts:
            penalty += min(len(repeated_starts) * 0.15, 0.3)
        if consecutive_pattern_count > 0:
            penalty += min(consecutive_pattern_count * 0.1, 0.3)

        score = max(0.1, 1.0 - penalty)

        # 构建详情
        issues = []
        if high_freq_phrases:
            top_repeats = sorted(high_freq_phrases.items(), key=lambda x: -x[1])[:3]
            issues.append(f"高频短语: {', '.join(f'{p}({c}次)' for p, c in top_repeats)}")
        if repeated_starts:
            issues.append(f"段首重复: {len(repeated_starts)}种模式")
        if consecutive_pattern_count > 0:
            issues.append(f"连续同模式开头: {consecutive_pattern_count}处")

        details = "；".join(issues) if issues else "重复控制良好"
        return QualityScore("重复检测", score, self.DIMENSION_WEIGHTS["repetition"], details)

    def _check_scene_variety(self, content: str) -> QualityScore:
        """
        检查场景多样性：
        - 段落长度变化（不应全部相同长度）
        - 感官描写覆盖度（视觉/听觉/触觉/嗅觉）
        """
        paragraphs = [p.strip() for p in content.split("\n\n") if p.strip() and len(p.strip()) > 10]
        if len(paragraphs) < 3:
            return QualityScore(
                "场景多样性", 0.5, self.DIMENSION_WEIGHTS["scene_variety"], "段落过少，难以评估"
            )

        # 1. 段落长度变化系数 (CV = std/mean)
        lengths = [len(p) for p in paragraphs]
        mean_len = sum(lengths) / len(lengths)
        if mean_len > 0:
            variance = sum((l - mean_len) ** 2 for l in lengths) / len(lengths)
            std_len = variance**0.5
            cv = std_len / mean_len
        else:
            cv = 0

        # 理想CV: 0.3-0.7（变化丰富但不混乱）
        if 0.3 <= cv <= 0.7:
            variety_score = 1.0
        elif 0.15 <= cv < 0.3 or 0.7 < cv <= 0.9:
            variety_score = 0.7
        else:
            variety_score = 0.4

        # 2. 感官覆盖度
        SENSORY = {
            "视觉": ["看", "见", "望", "瞥", "颜色", "光", "影", "形", "貌", "色"],
            "听觉": ["听", "声", "响", "音", "叫", "喊", "吼", "嘀咕", "低语", "轰鸣"],
            "触觉": ["摸", "触", "抓", "握", "碰", "冰", "热", "冷", "痛", "麻"],
            "嗅觉": ["闻", "香", "臭", "腥", "味", "气"],
        }
        covered_senses = sum(
            1 for sense, keywords in SENSORY.items() if any(kw in content for kw in keywords)
        )
        sensory_score = min(covered_senses / 3.0, 1.0)  # 覆盖3种即满分

        score = variety_score * 0.6 + sensory_score * 0.4
        details = f"段落CV={cv:.2f}，感官覆盖{covered_senses}/{len(SENSORY)}种"
        return QualityScore("场景多样性", score, self.DIMENSION_WEIGHTS["scene_variety"], details)

    def _check_ending_hook(self, content: str) -> QualityScore:
        """
        检查结尾钩子质量：
        - 检测多种类型的钩子模式
        - 不只是关键词匹配，而是检测叙事张力模式
        """
        ending = content[-800:] if len(content) > 800 else content

        hook_matches = []
        for pattern in self.HOOK_PATTERNS:
            matches = re.findall(pattern, ending)
            if matches:
                hook_matches.extend(matches)

        # 检测结尾是否有对话（对话结尾通常有张力）
        has_dialogue_ending = bool(re.search(r'[」"\'"]\s*.{0,20}$', ending))

        # 检测结尾是否有省略号（悬念留白）
        has_ellipsis = "……" in ending[-100:] or "..." in ending[-100:]

        # 检测情感张力词
        tension_words = ["心跳", "呼吸", "瞳孔", "紧", "僵", "冷汗", "后退", "握紧"]
        has_tension = any(w in ending[-200:] for w in tension_words)

        # 综合评分
        hook_score = 0.0
        if hook_matches:
            hook_score += 0.5
        if has_dialogue_ending:
            hook_score += 0.2
        if has_ellipsis:
            hook_score += 0.15
        if has_tension:
            hook_score += 0.15

        score = min(hook_score, 1.0)
        if score >= 0.8:
            level = "结尾钩子强力"
        elif score >= 0.5:
            level = "结尾有一定钩子"
        elif score >= 0.3:
            level = "结尾钩子较弱"
        else:
            level = "结尾平淡，缺乏钩子"

        details = f"{level}(模式{len(hook_matches)}个，张力{'有' if has_tension else '无'})"
        return QualityScore("结尾钩子", score, self.DIMENSION_WEIGHTS["ending_hook"], details)

    def _check_opening_quality(self, content: str) -> QualityScore:
        """
        检查开头质量：
        - 检测是否以吸引人的方式开头
        - 避免平铺直叙式开头
        """
        opening = content[:500] if len(content) > 500 else content

        # 检测强开头
        strong_matches = sum(1 for p in self.STRONG_OPENING_PATTERNS if re.search(p, opening[:200]))

        # 检测弱开头
        weak_matches = sum(1 for p in self.WEAK_OPENING_PATTERNS if re.search(p, opening[:200]))

        if strong_matches >= 2:
            score = 1.0
        elif strong_matches >= 1:
            score = 0.8
        elif weak_matches >= 2:
            score = 0.3
        elif weak_matches >= 1:
            score = 0.5
        else:
            score = 0.6  # 中性开头

        # 检测开头是否有对话
        if re.search(r'[「"\'"]', opening[:100]):
            score = min(score + 0.1, 1.0)

        details = f"强模式{strong_matches}个，弱模式{weak_matches}个"
        return QualityScore("开头质量", score, self.DIMENSION_WEIGHTS["opening_quality"], details)

    def _check_format_cleanliness(self, content: str) -> QualityScore:
        """
        检查格式清洁度：
        - Markdown符号污染
        - 引号未闭合
        - 连续空行过多
        """
        issues = []
        issue_count = 0

        # 检测Markdown格式问题
        for pattern, desc in self.FORMAT_ISSUE_PATTERNS:
            matches = re.findall(pattern, content, re.MULTILINE)
            if matches:
                issue_count += len(matches)
                issues.append(f"{desc}({len(matches)}处)")

        # 检测引号未闭合
        left_quotes = content.count("\u201c") + content.count("\u300c")
        right_quotes = content.count("\u201d") + content.count("\u300d")
        if abs(left_quotes - right_quotes) > 2:
            issue_count += abs(left_quotes - right_quotes)
            issues.append(f"引号不匹配(左{left_quotes}/右{right_quotes})")

        # 检测连续空行过多（>3个连续空行）
        excess_blank_lines = len(re.findall(r"\n{4,}", content))
        if excess_blank_lines > 0:
            issue_count += excess_blank_lines
            issues.append(f"连续空行过多({excess_blank_lines}处)")

        # 评分：每10个问题扣0.1分
        score = max(0.1, 1.0 - issue_count * 0.03)
        details = "；".join(issues) if issues else "格式清洁"
        return QualityScore("格式清洁度", score, self.DIMENSION_WEIGHTS["format_clean"], details)

    def _check_pacing_rhythm(self, content: str) -> QualityScore:
        """
        检查节奏韵律：
        - 分析句子长度变化（短句=快速节奏，长句=缓慢节奏）
        - 好的节奏应该有长短交替，不是全短或全长
        """
        # 按句号/感叹号/问号分句
        sentences = re.split(r"[。！？!?]+", content)
        sentences = [s.strip() for s in sentences if s.strip() and len(s.strip()) > 2]

        if len(sentences) < 10:
            return QualityScore(
                "节奏韵律", 0.5, self.DIMENSION_WEIGHTS["pacing_rhythm"], "句子过少，难以评估"
            )

        # 计算句子长度分布
        lengths = [len(s) for s in sentences]
        mean_len = sum(lengths) / len(lengths)

        # 短句(<10字)、中句(10-30字)、长句(>30字)比例
        short = sum(1 for l in lengths if l < 10) / len(lengths)
        medium = sum(1 for l in lengths if 10 <= l <= 30) / len(lengths)
        long_s = sum(1 for l in lengths if l > 30) / len(lengths)

        # 理想分布：短20-40%，中30-50%，长15-35%
        dist_score = 0.0
        if 0.20 <= short <= 0.40:
            dist_score += 0.33
        elif 0.10 <= short <= 0.50:
            dist_score += 0.2

        if 0.30 <= medium <= 0.50:
            dist_score += 0.33
        elif 0.20 <= medium <= 0.60:
            dist_score += 0.2

        if 0.15 <= long_s <= 0.35:
            dist_score += 0.34
        elif 0.05 <= long_s <= 0.45:
            dist_score += 0.2

        # 检测长短交替（相邻句子长度差>10的次数）
        alternations = sum(
            1 for i in range(1, len(lengths)) if abs(lengths[i] - lengths[i - 1]) > 10
        )
        alternation_ratio = alternations / (len(lengths) - 1) if len(lengths) > 1 else 0

        if 0.3 <= alternation_ratio <= 0.6:
            alt_score = 1.0
        elif 0.15 <= alternation_ratio < 0.3 or 0.6 < alternation_ratio <= 0.75:
            alt_score = 0.7
        else:
            alt_score = 0.4

        score = dist_score * 0.6 + alt_score * 0.4
        details = (
            f"短/中/长={short:.0%}/{medium:.0%}/{long_s:.0%}，长短交替率{alternation_ratio:.0%}"
        )
        return QualityScore("节奏韵律", score, self.DIMENSION_WEIGHTS["pacing_rhythm"], details)

    # ================================================================
    # 辅助方法
    # ================================================================

    def _identify_issues(
        self, scores: Dict[str, QualityScore], chapter_num: int = None
    ) -> List[str]:
        """识别问题"""
        issues = []

        for dim, score_obj in scores.items():
            if score_obj.score < 0.5:
                issues.append(f"🔴 {score_obj.dimension}: {score_obj.details}")
            elif score_obj.score < 0.7:
                issues.append(f"⚠️ {score_obj.dimension}: {score_obj.details}")
            elif score_obj.score < 0.85:
                issues.append(f"💡 {score_obj.dimension}: {score_obj.details}")

        return issues

    def _generate_suggestions(
        self, scores: Dict[str, QualityScore], issues: List[str]
    ) -> List[str]:
        """生成具体的、可操作的改进建议"""
        suggestions = []

        if scores["dialogue_quality"].score < 0.7:
            tag_variety = "说道问答叫喊吼嚷嘀咕低声"
            suggestions.append(
                "对话建议：增加对话标签多样性（避免全是'说道'），"
                f"可使用：{tag_variety}；同时确保对话穿插叙述，不要连续堆叠"
            )

        if scores["show_vs_tell"].score < 0.7:
            suggestions.append(
                "展示建议：减少直接讲述（'他觉得/她感到'），"
                "改为通过动作、表情、环境变化来间接表达情感。"
                "例：'她很害怕' → '她的手指不自觉地攥紧了衣角'"
            )

        if scores["repetition"].score < 0.7:
            suggestions.append(
                "去重建议：检查重复出现的短语和句式，"
                "特别是段首同模式开头，尝试用不同方式表达相同意思"
            )

        if scores["scene_variety"].score < 0.7:
            suggestions.append(
                "场景建议：增加感官描写层次（不只是视觉），"
                "加入声音、触感、气味等细节；调整段落长度，长短交错"
            )

        if scores["ending_hook"].score < 0.5:
            suggestions.append(
                "结尾建议：在章节末尾添加悬念钩子，"
                "可使用：突发反转、未解之谜、危机降临、对话中断、"
                "系统提示等方式制造读者翻页冲动"
            )

        if scores["opening_quality"].score < 0.5:
            suggestions.append(
                "开头建议：避免平铺直叙，尝试以对话、动作、"
                "悬念或感官冲击开场，在前100字内抓住读者注意力"
            )

        if scores["format_clean"].score < 0.7:
            suggestions.append(
                "格式建议：检查并清除Markdown格式符号（#、*、-），确保引号闭合，减少连续空行"
            )

        if scores["pacing_rhythm"].score < 0.7:
            suggestions.append(
                "节奏建议：长短句交替使用——"
                "紧张场景用短句加速，描写和思考用长句放缓。"
                "避免全文统一句式长度"
            )

        return suggestions

    # ================================================================
    # 批量分析
    # ================================================================

    def analyze_all_chapters(self) -> Dict:
        """分析所有章节"""
        if not self.chapters_dir or not os.path.exists(self.chapters_dir):
            return {"error": "chapters目录不存在"}

        results = {}
        overall_scores = []
        all_issues = []

        for filename in sorted(os.listdir(self.chapters_dir)):
            if filename.startswith("chapter_") and filename.endswith(".txt"):
                chapter_num = int(filename.replace("chapter_", "").replace(".txt", ""))
                filepath = os.path.join(self.chapters_dir, filename)

                with open(filepath, "r", encoding="utf-8") as f:
                    content = f.read()

                result = self.analyze_chapter(content, chapter_num)
                results[chapter_num] = result
                overall_scores.append(result["weighted_score"])

                if result["issues"]:
                    all_issues.append((chapter_num, result["issues"]))

        return {
            "chapters": results,
            "average_score": sum(overall_scores) / len(overall_scores) if overall_scores else 0,
            "total_chapters": len(results),
            "issues_summary": all_issues,
        }

    def generate_report(self) -> str:
        """生成质量报告"""
        analysis = self.analyze_all_chapters()

        if "error" in analysis:
            return f"错误: {analysis['error']}"

        lines = [
            "=" * 50,
            "章节质量分析报告",
            "=" * 50,
            f"分析章节数: {analysis['total_chapters']}",
            f"平均质量分: {analysis['average_score']:.2f}/1.0",
            "",
            "各章评分:",
        ]

        for ch_num, result in sorted(analysis["chapters"].items()):
            score = result["weighted_score"]
            stars = "⭐" * int(score * 5)
            lines.append(f"  第{ch_num}章: {score:.2f} {stars}")

        if analysis["issues_summary"]:
            lines.append("")
            lines.append("问题汇总:")
            for ch_num, issues in analysis["issues_summary"]:
                for issue in issues:
                    lines.append(f"  第{ch_num}章: {issue}")

        lines.append("=" * 50)

        return "\n".join(lines)


def analyze_chapters(chapters_dir: str) -> Dict:
    """便捷函数：分析章节质量"""
    analyzer = ChapterQualityAnalyzer(chapters_dir)
    return analyzer.analyze_all_chapters()


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        chapters_dir = sys.argv[1]
    else:
        print("Usage: python chapter_quality.py <chapters_directory>")
        sys.exit(1)
    analyzer = ChapterQualityAnalyzer(chapters_dir)
    print(analyzer.generate_report())
