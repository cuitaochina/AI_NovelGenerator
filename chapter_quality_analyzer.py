#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
章节质量分析工具
8维度评分系统 - 支持关键词评分和LLM语义评分双模式
"""

import os
import re
import json
import logging
import statistics
import ast
import time
from pathlib import Path
from typing import Dict, List, Tuple, Any, Optional, Callable
from datetime import datetime

create_llm_adapter: Optional[Callable[..., Any]] = None
BaseLLMAdapter = Any
llm_available = False

# 尝试导入LLM适配器用于语义评分
try:
    from llm_adapters import BaseLLMAdapter, create_llm_adapter

    llm_available = True
except ImportError:
    logging.warning("LLM适配器不可用，将使用关键词评分模式")

# 8维度加权配置（与LLM评分提示词输出的8个维度严格对齐）
# 权重总和=1.0
DIMENSION_WEIGHTS = {
    "情感张力": 0.30,  # 核心！爽文根本
    "写作质量": 0.25,  # 核心！沉浸感 (吸收古典语感权重)
    "角色一致性": 0.25,  # 核心！人设不能崩 (吸收古典语感权重)
    "剧情连贯性": 0.05,  # 基础门槛 (由熔断机制保障，不占高分权重)
    "系统机制": 0.05,  # 辅助
    "设定遵循度": 0.05,  # 辅助
    "架构遵循度": 0.05,  # 基础门槛 (由熔断机制保障，不占高分权重)
    "字数达标率": 0.00,  # (已废弃)
}




def _apply_inflation_guardrail(scores):
    """FIX-124 applied ONCE on the ensemble-aggregated scores. Per-call
    application contaminates the average: a single call whose dims cluster in
    [8.5, 9.8] gets recalibrated to [6.0, 8.0], then those recalibrated values
    are averaged with the other calls' raw values, dragging the composite low
    (wxhyj ch13: reported 7.79 while the clean average is ~8.2). Applying it
    here makes the recalibration operate on the final, K-call-agreed judgment.
    """
    required_dims = list(DIMENSION_WEIGHTS.keys())
    vals = []
    for _d in required_dims:
        _v = scores.get(_d)
        if isinstance(_v, bool) or not isinstance(_v, (int, float)):
            return scores
        vals.append(float(_v))
    _lo, _hi = min(vals), max(vals)
    # FIX-124-RAISE: original _lo=8.5 suppressed genuinely excellent
    # chapters (wxhyj ch19: true weighted ~9.12, all dims 8.67-9.50
    # from converged K-call ensemble, independent critic scored 8.5).
    # Only suspicious uniform-high clusters (ALL dims >= 9.3) recalibrate.
    if not (_lo >= 9.3 and _hi <= 9.8 and (_hi - _lo) <= 1.5):
        return scores
    _src_lo, _src_hi = 9.3, 9.8
    _dst_lo, _dst_hi = 6.0, 8.0
    for _d in required_dims:
        scores[_d] = round(
            _dst_lo + (float(scores[_d]) - _src_lo)
            * ((_dst_hi - _dst_lo) / (_src_hi - _src_lo)), 2
        )
    scores["_inflation_guard_applied"] = True
    logging.warning(
        "FIX-124 inflation guardrail (post-merge): all dims in [%.1f, %.1f] "
        "(spread %.2f) - recalibrated to [6.0, 8.0]",
        _lo, _hi, _hi - _lo,
    )
    return scores

def calculate_weighted_score(scores: Dict[str, Any]) -> float:
    """根据维度权重计算加权综合分 (含结构一致性惩罚)"""

    # 结构一致性维度 (critical dimensions) 反映跨章/设定一致性,
    # 单项崩坏会破坏读者信任。但 LLM 评分对这些维度存在噪声:
    # 同一章节不同轮次可能从 6.x 抖动到 5.x。旧逻辑只要任一维度
    # < veto_threshold 就直接 min(score, 5.0), 把文笔 9.x 的章节
    # 一次性钉死在 5.0 废稿线, 造成质量闭环无法收敛 (见用户 ch10:
    # 一致性审校仅指出 1 处冲突且大量肯定亮点, 却被锁 5.0)。
    #
    # 新设计分两档:
    #   - 灾难档 (< catastrophic_threshold): 真正残缺, 保留硬熔断
    #     返回 min(score, 5.0), 与历史 FIX-46 契约一致。
    #   - 边界档 (catastrophic_threshold <= score < veto_threshold):
    #     噪声/轻微不一致, 不再覆盖加权分, 改为按权重参与并叠加
    #     每个边界维度 0.8 分的定向惩罚, 使分数下降但仍反映文笔,
    #     质量闭环可据此迭代修复而非整章报废。
    #
    # FIX-46: 关键词/启发式回退评分基础分约 5.0, 不能套用 6.0 门槛,
    # 否则每次回退都误触发熔断。回退用更宽松的灾难阈值。
    _is_fallback = bool(scores.get("_llm_parse_failed")) or (
        "关键词" in str(scores.get("评分模式", ""))
        or "启发式" in str(scores.get("评分模式", ""))
    )
    veto_threshold = 4.0 if _is_fallback else 6.0
    # 灾难阈值: 真正不可读内容才硬熔断。回退模式更宽松 (3.0),
    # 避免关键词计数器天然偏低误杀。
    catastrophic_threshold = 3.0 if _is_fallback else 4.5
    critical_dimensions = ["架构遵循度", "剧情连贯性", "角色一致性"]

    # 1a. 灾难档硬熔断 (保留历史契约: 返回 min(score, 5.0))
    for dim in critical_dimensions:
        _raw = scores.get(dim, 7.0)
        score = float(_raw) if _raw is not None else 7.0
        if score < catastrophic_threshold:
            logging.warning(f"⛔ 触发灾难熔断: {dim} ({score}) 严重不及格, 章节直接被打回。")
            return min(score, 5.0)

    # 2. 正常加权计算 (只计算通过灾难门槛后的质量分)
    total = 0.0
    for dim, weight in DIMENSION_WEIGHTS.items():
        _raw = scores.get(dim, 7.0)
        _val = float(_raw) if _raw is not None else 7.0
        total += _val * weight

    # 2b. 边界档定向惩罚: 结构维度处于 [灾难, 正常) 之间时, 不再整章
    # 报废, 而是叠加惩罚分。每个边界维度扣 0.8, 下限不低于 5.0,
    # 既让质量闭环感知到问题, 又保留文笔分数使其可被迭代修复。
    borderline_penalty = 0.0
    for dim in critical_dimensions:
        _raw = scores.get(dim, 7.0)
        score = float(_raw) if _raw is not None else 7.0
        if catastrophic_threshold <= score < veto_threshold:
            borderline_penalty += 0.8
            logging.info(
                f"⚠️ 结构维度 {dim} ({score}) 处于边界档, 叠加定向惩罚。"
            )
    if borderline_penalty > 0:
        total = max(5.0, total - borderline_penalty)
    return round(total, 2)


# ============================================================
# 🆕 题材维度扩展器 - 根据小说题材动态加载额外评估维度
# ============================================================


class GenreDimensionExtender:
    """
    题材维度扩展器
    根据小说题材（如程序员穿越、系统流等）动态加载额外的质量评估维度
    """

    # 配置文件路径
    CONFIG_PATH = Path(__file__).parent / "config" / "genre_dimensions.json"

    def __init__(self, genre: Optional[str] = None):
        """
        初始化扩展器
        :param genre: 小说题材，如"程序员穿越"、"系统流"等
        """
        self.genre = genre
        self.config = self._load_config()
        self.genre_dimensions = self._get_genre_dimensions()

    def _load_config(self) -> Dict[str, Any]:
        """加载题材配置文件"""
        try:
            if self.CONFIG_PATH.exists():
                with open(self.CONFIG_PATH, "r", encoding="utf-8") as f:
                    return json.load(f)
        except Exception as e:
            logging.warning(f"加载题材配置失败: {e}")
        return {}

    def _get_genre_dimensions(self) -> Dict[str, Any]:
        """获取当前题材的维度配置"""
        if not self.genre or self.genre not in self.config:
            return {}
        return self.config.get(self.genre, {})

    def get_genre_scores(self, content: str) -> Dict[str, Dict[str, Any]]:
        """
        计算题材特定维度的评分
        :param content: 章节内容
        :return: {维度名: {"score": 分数, "weight": 权重, "details": 详情}}
        """
        if not self.genre_dimensions:
            return {}

        results = {}
        for dim_key, config in self.genre_dimensions.items():
            if not isinstance(config, dict) or "keywords" not in config and "names" not in config:
                continue

            score, details = self._calculate_dimension_score(content, config)
            results[dim_key] = {
                "name": config.get("name", dim_key),
                "score": score,
                "weight": config.get("weight", 0.05),
                "threshold": config.get("threshold", 0.5),
                "details": details,
                "improvement_hint": config.get("improvement_hint", ""),
            }

        return results

    def _calculate_dimension_score(self, content: str, config: Dict[str, Any]) -> Tuple[float, str]:
        """计算单个维度的评分"""
        # 关键词检测
        keywords = config.get("keywords", [])
        names = config.get("names", [])
        min_count = config.get("min_count", config.get("min_mentions", 2))

        # 合并检测列表
        check_list = keywords + names

        if not check_list:
            return 1.0, "无检测项"

        # 统计出现次数
        total_count = sum(content.count(item) for item in check_list)

        # 评分：达到min_count则满分，否则按比例
        if total_count >= min_count * 2:
            score = 1.0
            details = f"检测到{total_count}处，超出预期"
        elif total_count >= min_count:
            score = 0.8 + 0.2 * (total_count - min_count) / min_count
            details = f"检测到{total_count}处，达到预期"
        elif total_count >= 1:
            score = 0.3 + 0.5 * total_count / min_count
            details = f"仅检测到{total_count}处，低于预期{min_count}处"
        else:
            score = 0.2
            details = f"未检测到相关内容"

        return round(score, 2), details

    def get_improvement_hints(self, scores: Dict[str, Dict[str, Any]]) -> List[str]:
        """获取低分维度的改进建议"""
        hints = []
        for dim_key, data in scores.items():
            if data["score"] < data["threshold"]:
                hint = data.get("improvement_hint", "")
                if hint:
                    hints.append(f"【{data['name']}】{hint}")
        return hints

    def calculate_genre_weighted_score(self, scores: Dict[str, Dict[str, Any]]) -> float:
        """计算题材维度的加权总分（0-10分制）"""
        if not scores:
            return 10.0  # 无题材维度时返回满分

        total_weight = sum(data["weight"] for data in scores.values())
        if total_weight == 0:
            return 10.0

        weighted_sum = sum(data["score"] * data["weight"] for data in scores.values())
        return round(weighted_sum / total_weight * 10, 2)

    @classmethod
    def detect_genre_from_architecture(cls, architecture_content: str) -> Optional[str]:
        """从架构文件自动检测小说题材"""
        # 题材关键词映射
        genre_keywords = {
            "程序员穿越": ["程序员", "代码", "穿越", "系统", "BUG", "调试"],
            "系统流": ["系统", "签到", "任务", "积分", "商城", "面板"],
            "都市修仙": ["都市", "现代", "修仙", "灵气复苏"],
            "玄幻": ["修炼", "境界", "功法", "灵力", "真元"],
        }

        best_genre = None
        best_score = 0

        for genre, keywords in genre_keywords.items():
            score = sum(1 for kw in keywords if kw in architecture_content)
            if score > best_score:
                best_score = score
                best_genre = genre

        return best_genre if best_score >= 2 else None



def _blueprint_is_no_mechanism(blueprint_text: str) -> bool:
    """Return True when a chapter blueprint declares no new system mechanism.

    Mirrors the marker lists in quality_loop_controller._load_no_mechanism_lock
    and text_optimizer._load_no_mechanism_lock so detection stays consistent
    across draft generation, rewriting, and scoring.
    """
    if not blueprint_text:
        return False
    for _line in blueprint_text.splitlines():
        _s = _line.strip()
        if not (
            _s.startswith("系统机制变化")
            or _s.startswith("系统机制")
            or _s.startswith("机制变化")
        ):
            continue
        if any(_m in _s for _m in (
            "无新增机制", "无新机制", "不引入新",
            "无系统变化", "系统机制无变化", "本章不涉及系统",
        )):
            return True
    return False


def _blueprint_is_mechanism_introduction(blueprint_text: str) -> bool:
    """Detect chapters where the system mechanism is at an emergent stage.

    These chapters declare a mechanism (NOT 'no new mechanism') but describe it
    as being established, unlocked, or foreshadowed for the first time (e.g.
    初鸣/首次/解锁/第一阶段). The LLM scorer's 系统机制 rubric structurally
    penalizes these chapters because the mechanism hasn't developed deep plot
    chemistry yet — by design, it is being introduced in a gradual-unlock novel.
    """
    if not blueprint_text:
        return False
    _intro_markers = (
        "初鸣", "首次", "初次", "初始", "雏形", "萌芽",
        "第一阶段", "第一层", "解锁", "建立伏笔", "不正式开启",
        "前兆", "极其微弱", "确立", "功能上限", "由死物",
    )
    for _line in blueprint_text.splitlines():
        _s = _line.strip()
        if not (
            _s.startswith("系统机制变化")
            or _s.startswith("系统机制")
            or _s.startswith("机制变化")
        ):
            continue
        if any(_m in _s for _m in (
            "无新增机制", "无新机制", "不引入新",
            "无系统变化", "系统机制无变化", "本章不涉及系统",
        )):
            return False
        if any(_m in _s for _m in _intro_markers):
            return True
    return False


_MECHANISM_INTRODUCTION_SCORING_EXEMPTION = (
    "\n\n【系统机制维度·机制铺垫章评判调整（蓝图权威）】\n"
    "本章蓝图表明系统机制处于「初鸣/首次激活/初步解锁」等铺垫阶段——\n"
    "这是作者刻意渐进式展开的设定推进，不是缺陷。第8维度「系统机制」\n"
    "的评判标准必须调整如下：\n"
    "  — 合规（8.0-9.0分）：本章正确地在萌芽阶段引入/验证/锁定机制功能上限，\n"
    "机制描写克制、符合设定边界、未越权使用高阶能力。\n"
    "  — 违规（3.0分以下）：本章违规引入RPG面板/数值读数/系统提示音，或机制\n"
    "做出了超出蓝图声明功能上限的事（如信息辅助章出现力量碾压）。\n"
    "  — 不得因为「机制不够丰富」「机制与剧情化学反应不足」「系统互动太少」\n"
    "而扣分——铺垫章的机制本就处于萌芽期，深度参与剧情是后续章节的任务。\n"
    "  — 若本章是悬疑/考据/日常/情感主导章，请以该类型的标准评判前7个维度，\n"
    "第8维度按上方调整规则评判。\n"
)


_NO_MECHANISM_SCORING_EXEMPTION = (
    "\n\n【系统机制维度·无机制章评判豁免（蓝图权威）】\n"
    "本章蓝图明确写明「无新增机制」。因此第8维度「系统机制」的评判标准"
    "必须调整如下：\n"
    "  — 合规（8.5-9.5分）：本章正确地没有引入任何系统/面板/数值化机制，"
    "系统要素的缺席是蓝图设计，不是缺陷。\n"
    "  — 违规（3.0分以下）：本章违规引入了系统面板、数值读数、RPG式提示，"
    "或为非主角角色创造了系统/金手指。\n"
    "  — 不得因为「没有系统机制内容」「系统不够丰富」「缺乏金手指互动」"
    "而扣分——这些恰恰是无机制章的正确表现。\n"
    "  — 若本章是悬疑/考据/日常/情感主导章，请以该类型的标准评判"
    "前7个维度，第8维度按上方豁免规则评判。\n"
)

# ---------------------------------------------------------------------------
# Deterministic prose-tic detector (R21)
#
# The LLM scorer under-reports countable crutch-word/cliche tics even at
# temp=0 + ensemble (measured: 59 tics in ch96 draft, LLM 写作质量 7.5-7.8).
# This function counts the exact patterns that separate competent prose from
# top-tier, returns a penalty + concrete findings so the quality loop's
# rewrite machinery gets actionable targets instead of vague "improve style".
# ---------------------------------------------------------------------------

# (name, regex, cap_per_chapter, penalty_per_over, max_penalty_for_this_rule)
PROSE_TIC_RULES: list = [
    # 不是X是Y / 像X被Y 两条结构性规则已移除：匹配合法修辞（否定强、被动式明喻），在天花板级草稿上误触上限（ch13: 不是X是Y 32次、像X被Y 10次均为优质文笔）。结构性套话由 LLM 评分器的套话浓度维度兜底。
    ("瞳孔/瞳仁系反应套话", r"瞳(仁|孔)", 2, 0.15, 0.40),
    ("闷哼", r"闷哼", 2, 0.10, 0.30),
    ("识海重复体感锚点", r"识海", 3, 0.10, 0.30),
    ("脊椎/脊背重复锚点", r"脊(背|椎)", 3, 0.10, 0.30),
    ("还在X排比anaphora", r"还在(烧|升|流|响|动)", 3, 0.10, 0.30),
    ("嘴角弧度套话", r"嘴角.{0,6}(弧度|勾起|弯起|扬起)", 1, 0.15, 0.30),
    ("压迫感如X般", r"压迫感", 1, 0.10, 0.20),
]

# Total tic penalty is capped so a structurally-sound chapter with prose tics
# is pushed toward iteration, not nuked to 5.0. Tics alone can't drop
# 写作质量 below ~5.5.
_TIC_PENALTY_CAP = 1.5


def detect_prose_tics(text: str) -> Dict[str, Any]:
    """Count crutch-word/cliche tics in chapter text.

    Returns dict with:
      penalty: float to subtract from 写作质量 dimension
      findings: list[str] of human-readable findings for 问题描述
      details: dict of tic_name -> (count, over_cap)
    """
    import re

    findings: list = []
    details: Dict[str, Any] = {}
    total_penalty = 0.0

    for name, pattern, cap, per_over, max_pen in PROSE_TIC_RULES:
        hits = len(re.findall(pattern, text))
        over = max(0, hits - cap)
        if over > 0:
            penalty = min(max_pen, over * per_over)
            total_penalty += penalty
            details[name] = (hits, over)
            findings.append(
                f"{name}: 全章{hits}次（上限{cap}，超{over}，扣{penalty:.2f}）"
            )

    total_penalty = min(total_penalty, _TIC_PENALTY_CAP)
    if total_penalty > 0:
        findings.insert(0, f"确定性套话/句式检测：共扣{total_penalty:.2f}分")

    return {"penalty": round(total_penalty, 2), "findings": findings, "details": details}


class LLMSemanticScorer:
    """LLM语义评分器 - 使用LLM进行深度语义评分"""

    # 8维度评分Prompt模板

    SCORING_PROMPT_WITH_CONTEXT = """你是独立质量审计员，不是作者的朋友。你的工作是找出问题，不是给予鼓励。
请结合【小说架构】和【本章大纲】，对章节进行严格审计式评分。

【核心参考资料】
=== 小说核心架构 (Architecture) ===
{architecture_context}

=== 本章设计大纲 (Blueprint) ===
{blueprint_context}

【章节内容 (Content)】
{content}

【审计纪律 — 必须严格遵守】
1. 假设这章大概率有问题：带着"作者赶工了"的偏见开始读，第一反应是"还不错"时请重新审视。
2. 对标最高标准：用你读过的S级扛鼎之作比较，而非"及格线"。
3. 拒绝"虽然...但是..."句式：不要先夸再贬，直击要害。
4. 禁止鼓励性给分：不要因为"作者努力了"或"文笔还行"就抬分，分数必须反映硬伤数量与严重度。


【校准红线 —— 区分"严格"与"压分"】
严格审计 ≠ 系统性压分。以下规则防止校准错误：
1. 合格底线：逻辑通顺、因果成立、无硬伤、有信息推进的章节，最低分不得低于7.0。把这类章节压到5-6分是校准错误，不是"严格"。
2. 5-6分仅用于：确实存在逻辑断裂、人设崩坏、严重跑题或明显水文（重复堆砌、无信息推进）的章节。
3. 4分以下仅用于：逻辑混乱、严重偏离大纲、或纯水文，需要重写的章节。
4. 出彩章节（有力钩子/高信息密度/零硬伤）应给8.0-8.9，不要因"还能更好"就压成合格。
5. 真正的硬伤（人设崩坏、逻辑矛盾、机械降神）照常重罚，但不得因审计姿态而把没有硬伤的章节连带压低。

【评分维度 (0-10分，证据导向)】
1. 剧情连贯性: 因果链是否成立？已付出的代价/伤势/误会是否延续？是否把已解决冲突当新冲突重炒？
2. 角色一致性: 行为动机是否由既有处境推动？人设是否崩坏（高智商降智、冷静角色失态）？
3. 写作质量: 评判的是文字本身的成色，不只是字数密度。分三层：
   (a) 真水文（扣分）：重复景物描写、对话复述读者已知信息、同义心理活动反复咀嚼、为凑字数的注水段落。判断法：删掉这段后剧情与情绪是否完全不受影响？毫无影响=水文。
   (b) 沉浸描写应给高分（不得当水文扣分）：服务于场景张力、氛围或人物刻画的环境/体感/伤情描写，即使不直接推进事件，只要让读者'摸到、闻到、疼到'这个世界，就是好文字，给高分。本作金手指反馈本就该走体感化意象（脊背发凉、识海震动、筋脉涌动），这类描写是核心质感，严禁按水文处理。
   (c) 语言成色（核心——这是区分平庸与神作的命脉）：逐条检查——
      - 套话浓度：是否堆砌被用烂的网文模板表达？如'瞳孔骤缩/猛然收缩'、'压迫感如X般'、'目光沉郁/深邃'、'声音沙哑粗粝'、'一股强大的气息'、'战意/杀意沸腾'、'嘴角勾起一抹弧度'。同一套话全章出现2次以上即扣分；全章充斥这类模板词给分不得超过6.5。
      - 句式呼吸：是否全是中等长度陈述句、节奏单一？好文字有长短交错——长句铺陈后用短句砸下（'一闪。然后消失了。'）。
      - 展示而非贴标签：情绪是靠可感的动作/生理反应传达（指甲掐进掌心、喉结滚动、呼吸发紧），还是靠'他感到恐惧/愤怒'式标签？贴标签的段落给分不超过7.0。
      - 意象新鲜度：比喻与意象是具体新鲜，还是陈词滥调（如山岳/冰窖/刀割/潮水）？
      评判锚点：文字干净、无套话泛滥、有个人语感、意象新鲜、有可摘抄的金句，给8.0+；套话密集、句式单一、情绪靠标签、读完无记忆点的，即便逻辑通顺，也只能给6.0-7.0。
4. 架构遵循度: 是否执行本章大纲核心事件？是否魔改结局/核心冲突？（偏离=重写级问题）
5. 设定遵循度: 力量体系/世界观是否咬合？是否有设定冲突？
6. 字数达标率: 内容是否充实？是否存在为凑字数的注水段落？
7. 情感张力: 是否有两难困境？本章是否兑现至少一次可感知的读者回报（局部胜利/关键发现/能力验证/关系推进/认知反转）？全程无回报的压抑章或纯描写堆砌章必须扣分。结尾钩子是否有力（让人想看下一章）？还是平淡收尾？
8. 系统机制: 机制与剧情是否有化学反应？还是机械堆设定？

【评分锚点 — 这是真实分布，不是鼓励】
- 9.0-10.0: 极罕见。神作级，全程无尿点，钩子极强，零硬伤。给这个分数前必须自问"我会立刻追更吗"。
- 8.0-8.9: 优秀。故事完整、爽点清晰、钩子有力，但允许1处小瑕疵。
- 7.0-7.9: 合格。逻辑通顺、无明显硬伤，但缺乏亮点、钩子一般、信息密度中等。平庸作品多落此区间；但出彩之作（文字干净、意象新鲜、钩子有力）不应被压至此处。
- 6.0-6.9: 需改进。有轻微逻辑问题、节奏拖沓、或流水账嫌疑。
- 4.0-5.9: 差。多处硬伤、人设崩坏、严重跑题、或大量水文。
- 4.0以下: 重写级。逻辑混乱、严重偏离大纲、或纯水文。

【强制扣分项 — 命中即扣，不得抵消】
- 偏离本章大纲核心事件: -2.0（如大纲"赢了"正文"输了"）
- 核心人设崩坏: -2.0（如高智商主角突然降智、冷酷角色莫名圣母）
- 大量水文（重复景物/无效心理/对话复述）: -1.0 至 -1.5
- 套话模板泛滥（同一网文套话如'瞳孔骤缩/猛然收缩''压迫感如X般''目光沉郁''声音沙哑粗粝''一股强大的气息''战意沸腾''嘴角勾起一抹弧度'全章反复出现，或全章充斥模板词、毫无个人语感与金句）: -1.0 至 -1.5
- 全程无读者回报（无爽点/无发现/无胜利，纯压抑或纯静态描写堆砌）: -1.0
- 结尾平淡无钩子: -1.0
- 前文已付出的代价/伤势/关系变化被无解释重置: -1.0
- 双轨叙事违规（旁白/土著对话出现科技词如系统/数据/下载/服务器）: -1.5
- 只抛新信息不承接旧问题（连续性断裂）: -0.5 至 -1.0

【最后校验】
- 如果你的初评是9.0+，请列出至少2个具体硬伤；列不出来，就不是9.0+。
- 如果你的初评是8.0+，请写出2条它真正做到出彩的具体证据（有力的钩子/高密度/零硬伤），写不出具体证据就不是8.0+。
- 如果你的初评在7.0-7.9，请自检：是否有具体硬伤支撑这个分数？若只是“感觉还能更好”而指不出具体硬伤，出彩的文笔（文字干净、意象新鲜、钩子有力、零硬伤）应上移到8.0-8.9。把无硬伤的优秀压成合格，与把平庸吹成优秀一样，都是校准错误。
- 合格但不亮眼的章节落在7.0-7.9。但真正出彩的章节（钩子有力、信息密度高、零硬伤）应该给8.0-8.9，不要因为"还能更好"就把优秀压成合格。区分"合格"与"优秀"是审计的核心价值。

只允许输出一个JSON对象，禁止Markdown代码块、解释性前言、列表或任何额外文本。
格式：
{{"剧情连贯性": 7.0, "角色一致性": 7.0, "写作质量": 7.0, "架构遵循度": 7.0, "设定遵循度": 7.0, "字数达标率": 7.0, "情感张力": 7.0, "系统机制": 7.0, "问题描述": "直击要害：列出最严重的2-4个硬伤，每条给出正文证据（短句引用或位置）", "修改建议": "对应每条问题的最小修复动作，不得用'加强/优化'等空话"}}

所有评分字段必须是0-10之间的数字，可保留1位小数。

请开始审计（不是评分）："""

    SCORING_PROMPT = """你是独立质量审计员，不是作者的朋友。你的工作是找出问题，不是给予鼓励。
请对以下章节进行严格审计式评分。

【章节内容】
{content}

【审计纪律 — 必须严格遵守】
1. 假设这章大概率有问题：带着"作者赶工了"的偏见开始读，第一反应是"还不错"时请重新审视。
2. 对标最高标准：用你读过的S级扛鼎之作比较，而非"及格线"。
3. 拒绝"虽然...但是..."句式：不要先夸再贬，直击要害。
4. 禁止鼓励性给分：不要因为"作者努力了"或"文笔还行"就抬分，分数必须反映硬伤数量与严重度。


【校准红线 —— 区分"严格"与"压分"】
严格审计 ≠ 系统性压分。以下规则防止校准错误：
1. 合格底线：逻辑通顺、因果成立、无硬伤、有信息推进的章节，最低分不得低于7.0。把这类章节压到5-6分是校准错误，不是"严格"。
2. 5-6分仅用于：确实存在逻辑断裂、人设崩坏、严重跑题或明显水文（重复堆砌、无信息推进）的章节。
3. 4分以下仅用于：逻辑混乱、严重偏离大纲、或纯水文，需要重写的章节。
4. 出彩章节（有力钩子/高信息密度/零硬伤）应给8.0-8.9，不要因"还能更好"就压成合格。
5. 真正的硬伤（人设崩坏、逻辑矛盾、机械降神）照常重罚，但不得因审计姿态而把没有硬伤的章节连带压低。

【评分维度 (0-10分，证据导向)】
1. 剧情连贯性: 因果链是否成立？已付出的代价/伤势/误会是否延续？是否把已解决冲突当新冲突重炒？
2. 角色一致性: 行为动机是否由既有处境推动？人设是否崩坏（高智商降智、冷静角色失态）？
3. 写作质量: 评判的是文字本身的成色，不只是字数密度。分三层：
   (a) 真水文（扣分）：重复景物描写、对话复述读者已知信息、同义心理活动反复咀嚼、为凑字数的注水段落。判断法：删掉这段后剧情与情绪是否完全不受影响？毫无影响=水文。
   (b) 沉浸描写应给高分（不得当水文扣分）：服务于场景张力、氛围或人物刻画的环境/体感/伤情描写，即使不直接推进事件，只要让读者'摸到、闻到、疼到'这个世界，就是好文字，给高分。本作金手指反馈本就该走体感化意象（脊背发凉、识海震动、筋脉涌动），这类描写是核心质感，严禁按水文处理。
   (c) 语言成色（核心——这是区分平庸与神作的命脉）：逐条检查——
      - 套话浓度：是否堆砌被用烂的网文模板表达？如'瞳孔骤缩/猛然收缩'、'压迫感如X般'、'目光沉郁/深邃'、'声音沙哑粗粝'、'一股强大的气息'、'战意/杀意沸腾'、'嘴角勾起一抹弧度'。同一套话全章出现2次以上即扣分；全章充斥这类模板词给分不得超过6.5。
      - 句式呼吸：是否全是中等长度陈述句、节奏单一？好文字有长短交错——长句铺陈后用短句砸下（'一闪。然后消失了。'）。
      - 展示而非贴标签：情绪是靠可感的动作/生理反应传达（指甲掐进掌心、喉结滚动、呼吸发紧），还是靠'他感到恐惧/愤怒'式标签？贴标签的段落给分不超过7.0。
      - 意象新鲜度：比喻与意象是具体新鲜，还是陈词滥调（如山岳/冰窖/刀割/潮水）？
      评判锚点：文字干净、无套话泛滥、有个人语感、意象新鲜、有可摘抄的金句，给8.0+；套话密集、句式单一、情绪靠标签、读完无记忆点的，即便逻辑通顺，也只能给6.0-7.0。
4. 架构遵循度: 是否承接前文遗留问题？还是像新故事开局？核心梗是否推进？
5. 设定遵循度: 世界观是否咬合？设定的视觉化呈现是否到位？
6. 字数达标率: 内容是否充实？是否存在为凑字数的注水段落？
7. 情感张力: 是否有两难困境？本章是否兑现至少一次可感知的读者回报（局部胜利/关键发现/能力验证/关系推进/认知反转）？全程无回报的压抑章或纯描写堆砌章必须扣分。结尾钩子是否有力（让人想看下一章）？还是平淡收尾？
8. 系统机制: 机制与剧情是否有化学反应？还是机械堆设定？

【评分锚点 — 这是真实分布，不是鼓励】
- 9.0-10.0: 极罕见。神作级，全程无尿点，钩子极强，零硬伤。给这个分数前必须自问"我会立刻追更吗"。
- 8.0-8.9: 优秀。故事完整、爽点清晰、钩子有力，但允许1处小瑕疵。
- 7.0-7.9: 合格。逻辑通顺、无明显硬伤，但缺乏亮点、钩子一般、信息密度中等。平庸作品多落此区间；但出彩之作（文字干净、意象新鲜、钩子有力）不应被压至此处。
- 6.0-6.9: 需改进。有轻微逻辑问题、节奏拖沓、或流水账嫌疑。
- 4.0-5.9: 差。多处硬伤、人设崩坏、严重跑题、或大量水文。
- 4.0以下: 重写级。逻辑混乱、严重偏离大纲、或纯水文。

【强制扣分项 — 命中即扣，不得抵消】
- 核心人设崩坏: -2.0（如高智商主角突然降智、冷酷角色莫名圣母）
- 大量水文（重复景物/无效心理/对话复述）: -1.0 至 -1.5
- 套话模板泛滥（同一网文套话如'瞳孔骤缩/猛然收缩''压迫感如X般''目光沉郁''声音沙哑粗粝''一股强大的气息''战意沸腾''嘴角勾起一抹弧度'全章反复出现，或全章充斥模板词、毫无个人语感与金句）: -1.0 至 -1.5
- 全程无读者回报（无爽点/无发现/无胜利，纯压抑或纯静态描写堆砌）: -1.0
- 结尾平淡无钩子: -1.0
- 前文已付出的代价/伤势/关系变化被无解释重置: -1.0
- 双轨叙事违规（旁白/土著对话出现科技词如系统/数据/下载/服务器）: -1.5
- 只抛新信息不承接旧问题（连续性断裂）: -0.5 至 -1.0

【最后校验】
- 如果你的初评是9.0+，请列出至少2个具体硬伤；列不出来，就不是9.0+。
- 如果你的初评是8.0+，请写出2条它真正做到出彩的具体证据（有力的钩子/高密度/零硬伤），写不出具体证据就不是8.0+。
- 如果你的初评在7.0-7.9，请自检：是否有具体硬伤支撑这个分数？若只是“感觉还能更好”而指不出具体硬伤，出彩的文笔（文字干净、意象新鲜、钩子有力、零硬伤）应上移到8.0-8.9。把无硬伤的优秀压成合格，与把平庸吹成优秀一样，都是校准错误。
- 合格但不亮眼的章节落在7.0-7.9。但真正出彩的章节（钩子有力、信息密度高、零硬伤）应该给8.0-8.9，不要因为"还能更好"就把优秀压成合格。区分"合格"与"优秀"是审计的核心价值。

只允许输出一个JSON对象，禁止Markdown代码块、前后解释、标题、列表或任何额外文本。
格式：
{{"剧情连贯性": 7.0, "角色一致性": 7.0, "写作质量": 7.0, "架构遵循度": 7.0, "设定遵循度": 7.0, "字数达标率": 7.0, "情感张力": 7.0, "系统机制": 7.0, "问题描述": "直击要害：列出最严重的2-4个硬伤，每条给出正文证据（短句引用或位置）", "修改建议": "对应每条问题的最小修复动作，不得用'加强/优化'等空话"}}

所有评分字段必须是0-10之间的数字，可保留1位小数。

请开始审计（不是评分）："""

    def __init__(self, llm_config: Optional[Dict[str, Any]], parse_failure_callback=None):
        """
        初始化LLM评分器
        :param llm_config: LLM配置字典，包含api_key, base_url, model_name等
        """
        self.llm_config = llm_config
        self.llm_adapter = None
        self.parse_failure_callback = parse_failure_callback
        self.last_parse_failure: Optional[Dict[str, Any]] = None
        # Ensemble averaging: run the LLM audit K times and average the
        # numeric dimensions to suppress single-call variance. Measured
        # same-chapter swings of ~1.0+ (8.50/7.32/8.15) corrupt best-of-N
        # selection and the 8.5 threshold gate. Tunable via
        # llm_config["scorer_ensemble_size"]; default 3.
        self.ensemble_size = (
            int(llm_config.get("scorer_ensemble_size", 3)) if llm_config else 3
        )

        adapter_factory = create_llm_adapter
        if llm_available and llm_config and adapter_factory is not None:
            try:
                self.llm_adapter = adapter_factory(
                    interface_format=str(llm_config.get("interface_format") or "openai"),
                    api_key=str(llm_config.get("api_key") or ""),
                    base_url=str(llm_config.get("base_url") or ""),
                    model_name=str(llm_config.get("model_name") or ""),
                    # 默认贪婪解码（ensemble 已降噪）；中转站若只接受固定温度，可在 llm_config 设 scorer_temperature 覆盖
                    temperature=float(llm_config.get("scorer_temperature", 0.0)) if llm_config else 0.0,
                    max_tokens=1200,
                    timeout=int(llm_config.get("timeout") or 60),
                    # 关闭推理模型的思维链：评分是结构化判断，无需思维链；
                    # 推理模型会烧光 max_tokens 预算导致评分 JSON 残缺/空。
                    disable_thinking=True,
                )
                logging.info("LLM语义评分器初始化成功")
            except Exception as e:
                logging.warning(f"LLM语义评分器初始化失败: {e}")
                self.llm_adapter = None

    def score_content(
        self,
        content: str,
        architecture_context: Optional[str] = None,
        blueprint_context: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        使用LLM对内容进行语义评分
        :param content: 章节内容
        :param architecture_context: 小说架构上下文（可选）
        :param blueprint_context: 本章大纲上下文（可选）
        :return: 8维度评分字典，失败返回None
        """
        if not self.llm_adapter:
            return None

        self.last_parse_failure = None
        try:
            # 分段抽样而非只看开头，避免忽略中后段和结尾钩子质量
            sampled_content = self._build_scoring_sample(content)

            prompt = ""
            # FIX-A1: no-mechanism chapters get a dimension-8 scoring
            # exemption so a correct mystery/scholarly chapter is not
            # penalized for "lacking system mechanics".
            _no_mech_exempt = ""
            if blueprint_context and _blueprint_is_no_mechanism(blueprint_context):
                _no_mech_exempt = _NO_MECHANISM_SCORING_EXEMPTION
            elif blueprint_context and _blueprint_is_mechanism_introduction(blueprint_context):
                _no_mech_exempt = _MECHANISM_INTRODUCTION_SCORING_EXEMPTION
            if architecture_context or blueprint_context:
                prompt = (
                    self.SCORING_PROMPT_WITH_CONTEXT.format(
                        architecture_context=architecture_context or "（未提供架构信息）",
                        blueprint_context=blueprint_context or "（未提供本章大纲）",
                        content=sampled_content,
                    )
                    + _no_mech_exempt
                )
            else:
                prompt = self.SCORING_PROMPT.format(content=sampled_content)

            # Ensemble scoring: invoke the audit K times, average the
            # numeric dimensions and union the textual findings. A single
            # low-temperature score still swings ~1.0+ between runs on the
            # same chapter; averaging K independent audits shrinks that
            # noise ~sqrt(K) so best-of-N selection and the threshold gate
            # are no longer coin flips.
            numeric_acc: Dict[str, list] = {}
            text_issues: list = []
            text_suggestions: list = []
            other_fields: Dict[str, Any] = {}
            last_response = ""
            successful = 0
            for _ in range(self.ensemble_size):
                response = self.llm_adapter.invoke(prompt)
                if not response:
                    continue
                last_response = response
                parsed = self._parse_scores(response)
                if not parsed:
                    continue
                successful += 1
                for _key, _val in parsed.items():
                    if isinstance(_val, bool):
                        continue
                    if isinstance(_val, (int, float)):
                        numeric_acc.setdefault(_key, []).append(float(_val))
                    elif isinstance(_val, str) and _val.strip():
                        if _key == "问题描述":
                            text_issues.append(_val.strip())
                        elif _key == "修改建议":
                            text_suggestions.append(_val.strip())
                        else:
                            other_fields.setdefault(_key, _val.strip())

            if successful == 0:
                logging.warning(
                    f"LLM评分解析失败 (0/{self.ensemble_size}): {last_response[:200]}"
                )
                self._record_parse_failure(
                    reason="score_json_parse_failed",
                    raw_response=last_response,
                    prompt_preview=prompt[:800],
                )
                return None

            merged: Dict[str, Any] = {
                _k: round(sum(_v) / len(_v), 2) for _k, _v in numeric_acc.items()
            }
            merged.update(other_fields)
            merged["问题描述"] = " ｜ ".join(dict.fromkeys(text_issues))
            merged["修改建议"] = " ｜ ".join(dict.fromkeys(text_suggestions))
            # R21: deterministic prose-tic penalty. The LLM scorer
            # under-reports countable crutch-word tics; this makes 写作质量
            # honestly reflect tic density and feeds concrete findings into
            # 问题描述 so the quality loop's rewrite gets actionable targets.
            _tic = detect_prose_tics(content)
            if _tic["penalty"] > 0 and isinstance(merged.get("写作质量"), (int, float)):
                merged["写作质量"] = max(5.5, float(merged["写作质量"]) - _tic["penalty"])
                _tic_note = "；".join(_tic["findings"])
                merged["问题描述"] = (
                    merged.get("问题描述", "") + " ｜ " + _tic_note
                ).strip(" ｜")
            logging.debug(
                f"LLM语义评分成功 (ensemble {successful}/{self.ensemble_size}): {merged}"
            )
            merged = _apply_inflation_guardrail(merged)
            return merged

        except Exception as e:
            logging.warning(f"LLM语义评分异常: {e}")
            self._record_parse_failure(
                reason=f"score_exception:{type(e).__name__}",
                raw_response=str(e),
                prompt_preview=content[:400],
            )
            return None

    def _record_parse_failure(
        self, reason: str, raw_response: str, prompt_preview: str = ""
    ) -> None:
        llm_config: Dict[str, Any] = self.llm_config or {}
        detail = {
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "reason": reason,
            "model_name": llm_config.get("model_name", ""),
            "interface_format": llm_config.get("interface_format", ""),
            "raw_response_preview": (raw_response or "")[:2000],
            "prompt_preview": (prompt_preview or "")[:1200],
        }
        self.last_parse_failure = detail
        if callable(self.parse_failure_callback):
            try:
                self.parse_failure_callback(detail)
            except Exception as e:
                logging.error(f"评分解析失败回调执行异常: {e}")

    def _parse_scores(self, response: str) -> Optional[Dict[str, float]]:
        """解析LLM返回的评分JSON"""
        candidates = self._extract_json_candidates(response)
        for candidate in candidates:
            parsed = self._try_parse_candidate(candidate)
            if parsed is not None:
                return parsed
        regex_parsed = self._fallback_parse_scores_by_regex(response)
        if regex_parsed is not None:
            logging.warning("评分JSON解析失败，已使用正则兜底提取维度分数。")
            return regex_parsed
        logging.warning(f"评分JSON解析错误: 无有效JSON | Raw: {response[:120]}...")
        return None

    def _build_scoring_sample(self, content: str, max_chars: int = 9000) -> str:
        """构建用于评分的分段样本，覆盖开头/中段/结尾。"""
        if not content:
            return ""
        if len(content) <= max_chars:
            return content

        seg = max_chars // 3
        mid_start = max(0, (len(content) // 2) - (seg // 2))
        mid_end = min(len(content), mid_start + seg)
        return (
            "【开头片段】\n"
            + content[:seg]
            + "\n\n【中段片段】\n"
            + content[mid_start:mid_end]
            + "\n\n【结尾片段】\n"
            + content[-seg:]
        )

    def _extract_json_candidates(self, response: str) -> List[str]:
        candidates: List[str] = []
        if not response:
            return candidates

        if "{" in response and "}" in response:
            candidates.append(response[response.find("{") : response.rfind("}") + 1])

        fence_pattern = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)
        for block in fence_pattern.findall(response):
            block = block.strip()
            if "{" in block and "}" in block:
                candidates.append(block[block.find("{") : block.rfind("}") + 1])

        return candidates

    def _sanitize_json_like(self, text: str) -> str:
        fixed = text.strip()
        fixed = fixed.replace("【", '"').replace("】", '"')
        fixed = fixed.replace("“", '"').replace("”", '"')
        fixed = fixed.replace("，", ",").replace("：", ":")
        fixed = re.sub(r",\s*([}\]])", r"\1", fixed)
        return fixed

    def _try_parse_candidate(self, candidate: str) -> Optional[Dict[str, float]]:
        for parser in (json.loads, ast.literal_eval):
            try:
                obj = parser(candidate)
                if isinstance(obj, dict):
                    return self._validate_and_normalize_scores(obj)
            except Exception:
                logging.debug(f"评分JSON解析失败(parser={parser.__name__}): {candidate[:100]}...")
                pass

        sanitized = self._sanitize_json_like(candidate)
        for parser in (json.loads, ast.literal_eval):
            try:
                obj = parser(sanitized)
                if isinstance(obj, dict):
                    return self._validate_and_normalize_scores(obj)
            except Exception:
                logging.debug(f"评分JSON解析失败( sanitized, {sanitized[:100]}...")
                pass
        return None

    def _fallback_parse_scores_by_regex(self, response: str) -> Optional[Dict[str, float]]:
        """当JSON解析失败时，尝试从文本中提取8维分数。"""
        if not response:
            return None
        required_dims = [
            "剧情连贯性",
            "角色一致性",
            "写作质量",
            "架构遵循度",
            "设定遵循度",
            "字数达标率",
            "情感张力",
            "系统机制",
        ]

        extracted: Dict[str, float] = {}
        for dim in required_dims:
            pattern = rf"{re.escape(dim)}\s*['\"]?\s*[:：]\s*([0-9]+(?:\.[0-9]+)?)"
            match = re.search(pattern, response)
            if match:
                try:
                    extracted[dim] = float(match.group(1))
                except Exception as e:
                    logging.debug(f"正则提取维度分数失败(dim={dim}): {e}")
                    continue

        if len(extracted) < 6:
            return None
        return self._validate_and_normalize_scores(extracted)

    def _validate_and_normalize_scores(self, scores: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """验证并标准化分数"""
        try:
            # 验证所有维度都存在
            required_dims = [
                "剧情连贯性",
                "角色一致性",
                "写作质量",
                "架构遵循度",
                "设定遵循度",
                "字数达标率",
                "情感张力",
                "系统机制",
            ]

            # FIX-76: If more than 2 of 8 dimensions are missing, the response is
            # too partial to trust — defaulting missing dims to 7.0 (a pass-grade)
            # would inflate the average and leak bad chapters through the gate.
            missing_count = sum(1 for dim in required_dims if dim not in scores)
            if missing_count > 2:
                logging.warning(
                    f"评分维度缺失过多({missing_count}/8)，拒绝部分解析结果以防止分数失真"
                )
                return None
            # Fill at most 2 missing dims with a conservative 7.0 default
            for dim in required_dims:
                if dim not in scores:
                    scores[dim] = 7.0

            # 确保分数在1-10范围内
            result: Dict[str, Any] = {}
            for dim in required_dims:
                _raw = scores.get(dim, 7.0)
                val = float(_raw) if _raw is not None else 7.0
                result[dim] = max(1.0, min(10.0, val))


            # 保留非数值字段（如建议和描述）
            for k, v in scores.items():
                if k not in required_dims:
                    result[k] = v

            return result
        except Exception as e:
            logging.warning(f"分数验证失败: {e}")
            return None


class ChapterQualityAnalyzer:
    def __init__(
        self,
        novel_path: str,
        llm_config: Optional[Dict[str, Any]] = None,
        genre: Optional[str] = None,
    ):
        self.novel_path = Path(novel_path)
        self.chapters_path = self.novel_path / "chapters"
        self.architecture_file = self.novel_path / "Novel_architecture.txt"
        self.directory_file = self.novel_path / "Novel_directory.txt"

        # 加载架构和目录信息
        self.architecture_content = self._load_file(self.architecture_file)
        self.directory_content = self._load_file(self.directory_file)

        # 从架构文件动态提取角色名（如果可能）
        self.main_characters = self._extract_characters_from_architecture()

        # 从架构文件动态提取设定
        self.core_concepts = self._extract_concepts_from_architecture()
        self.cultivation_ranks = self._extract_cultivation_ranks()

        # LLM语义评分器（可选）
        self.llm_scorer = None
        self._parse_failure_log_file = (
            self.novel_path / "llm_logs" / "quality_score_parse_failures.jsonl"
        )
        if llm_config:
            self.llm_scorer = LLMSemanticScorer(
                llm_config, parse_failure_callback=self._log_llm_parse_failure
            )

        # 是否启用LLM评分
        self.use_llm_scoring = (
            llm_config is not None and self.llm_scorer and self.llm_scorer.llm_adapter
        )

        # 🆕 题材维度扩展器
        # 如果未指定题材，尝试从架构文件自动检测
        if genre is None and self.architecture_content:
            genre = GenreDimensionExtender.detect_genre_from_architecture(self.architecture_content)
            if genre:
                logging.info(f"自动检测到小说题材: {genre}")

        self.genre = genre
        self.genre_extender = GenreDimensionExtender(genre) if genre else None

        # 评分统计
        self.scores = {}

    def _log_llm_parse_failure(self, detail: Dict[str, Any]) -> None:
        """记录评分解析失败详情，便于排查模型输出格式问题。"""
        try:
            self._parse_failure_log_file.parent.mkdir(parents=True, exist_ok=True)
            with open(self._parse_failure_log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(detail, ensure_ascii=False) + "\n")
            logging.warning("⚠️ 评分解析失败已记录: %s", str(self._parse_failure_log_file))
        except Exception as e:
            logging.debug(f"写入评分解析失败日志异常: {e}")

    def _load_file(self, file_path: Path) -> str:
        """安全加载文件内容"""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return f.read()
        except Exception as e:
            print(f"加载文件失败 {file_path}: {e}")
            return ""

    def _extract_characters_from_architecture(self) -> List[str]:
        """从架构文件中动态提取角色名"""
        characters = []

        if not self.architecture_content:
            return characters

        # 尝试匹配常见的角色定义模式
        patterns = [
            r"主角[：:]\s*([^\s（(—-]+)",  # 匹配 "主角：张三"
            r"主角实名[：:]\s*([^\s（(—-]+)",  # 匹配 "主角实名：张三"
            r"姓名[：:]\s*([^\s（(—-]+)",  # 匹配 "姓名：张三"
            r"【主角】\s*([^\s（(—-]+)",  # 匹配 "【主角】张三"
            r"protagonist[：:]\s*([^\s（(—-]+)",
            r"角色[一二三四五0-9]+[：:]\s*([^\s（(—-]+)",  # 匹配 "角色一：张三"
            r"\*\*姓名[：:]\*\*\s*([^\s（(—-]+)",  # 匹配 "**姓名：** 张三"
        ]

        for pattern in patterns:
            matches = re.findall(pattern, self.architecture_content)
            # 清理提取的名字
            clean_matches = [m.strip(" *").split()[0] for m in matches if m.strip()]
            characters.extend(clean_matches)

        # 去重并限制数量
        # 过滤掉一些明显不是名字的词
        exclude_words = {"无", "待定", "男", "女", "未知"}
        characters = [c for c in list(set(characters)) if c not in exclude_words and len(c) > 1][
            :10
        ]

        if not characters:
            # 如果没有提取到，返回空列表
            logging.debug("未从架构文件提取到角色名")
        else:
            logging.info(f"从架构文件提取到角色: {characters}")

        return characters

    def _extract_concepts_from_architecture(self) -> List[str]:
        """从架构文件动态提取核心概念"""
        default_concepts = [
            "修炼",
            "灵力",
            "境界",
            "功法",
            "金丹",
            "元婴",
            "化神",
            "灵气",
            "修真",
            "仙法",
            "道法",
            "法术",
            "真元",
            "经脉",
            "丹田",
            "突破",
            "晋级",
            "渡劫",
            "飞升",
            "神通",
            "法宝",
            "丹药",
        ]

        if not self.architecture_content:
            return default_concepts

        extracted = []
        # 提取核心设定要素中的关键词
        if "**核心设定要素**" in self.architecture_content:
            section = self.architecture_content.split("**核心设定要素**")[1].split("#===")[0]
            # 提取加粗的词
            matches = re.findall(r"\*\*([^\*]+)\*\*", section)
            extracted.extend(matches)

        # 提取五脉名称
        wumai = ["道脉", "巫脉", "魔脉", "释脉", "儒脉"]
        extracted.extend(wumai)

        # 提取小说专属关键词：从世界观框架和修行系统章节提取加粗术语
        # 使用行首锚定的正则避免 ### 子标题被误匹配
        for sec_num in ["2", "3", "4", "5"]:
            sec_pat = re.compile(r"^## " + sec_num + r"\.", re.MULTILINE)
            match = sec_pat.search(self.architecture_content)
            if not match:
                continue
            start = match.end()
            next_match = re.search(r"^## \d", self.architecture_content[start:], re.MULTILINE)
            if next_match:
                section_text = self.architecture_content[start:start + next_match.start()]
            else:
                section_text = self.architecture_content[start:]
            bold_matches = re.findall(r"\*\*([^\*]{2,8})\*\*", section_text)
            extracted.extend(bold_matches)
            if sec_num == "4":
                realm_matches = re.findall(r"\d+\.\s*([\u4e00-\u9fff]{1,4})\uff08", section_text)
                extracted.extend(realm_matches)

        # 从一句话故事/主题行提取核心设定词
        topic_patterns = [
            r"主角[^\n]{0,4}(重生|穿越|废脉|觉醒|转世)",
            r"(天书|命轨|残片|寒塬|边荒|矿场)",
        ]
        for tp in topic_patterns:
            topic_matches = re.findall(tp, self.architecture_content)
            extracted.extend(topic_matches)

        combined = list(set(default_concepts + extracted))
        logging.info(f"动态加载核心概念: {len(combined)} 个")
        return combined

    def _extract_cultivation_ranks(self) -> List[str]:
        """从架构文件动态提取修炼境界"""
        default_ranks = ["练气", "筑基", "金丹", "元婴", "化神", "炼虚", "合体", "大乘", "渡劫"]

        if not self.architecture_content:
            return default_ranks

        extracted = []
        # 查找类似 "专用境界：道童 → 练气..." 的行
        matches = re.findall(r"专用境界[:：]\s*(.+)", self.architecture_content)
        for match in matches:
            ranks = [r.strip() for r in re.split(r"[→->]", match) if r.strip()]
            extracted.extend(ranks)

        # 查找类似 "九境修仙体系" 的段落
        matches_nums = re.findall(r"\d+\.\s*\*\*([^\*]+)\*\*（Vol", self.architecture_content)
        # 提取 "炼气期" 中的 "炼气"
        cleaned_nums = [m.replace("期", "") for m in matches_nums]
        extracted.extend(cleaned_nums)

        # 提取修行系统章节中的境界名（行首锚定避免 ### 子标题误匹配）
        sec_pat4 = re.compile(r"^## 4\.", re.MULTILINE)
        match4 = sec_pat4.search(self.architecture_content)
        if match4:
            start4 = match4.end()
            next4 = re.search(r"^## \d", self.architecture_content[start4:], re.MULTILINE)
            if next4:
                section4 = self.architecture_content[start4:start4 + next4.start()]
            else:
                section4 = self.architecture_content[start4:]
            realm_names = re.findall(r"\d+\.\s*([\u4e00-\u9fff]{1,4})\uff08", section4)
            extracted.extend(realm_names)

        if not extracted:
            return default_ranks

        combined = list(set(default_ranks + extracted))
        logging.info(f"动态加载修炼境界: {combined}")
        return combined

    def analyze_plot_coherence(self, content: str) -> float:
        """分析剧情连贯性 (1-10分)"""
        score = 5.0

        # 检查核心概念出现频率
        concept_count = sum(1 for concept in self.core_concepts if concept in content)
        score += min(concept_count * 0.3, 3.0)  # 最多+3分

        # 检查逻辑连接词
        logic_indicators = ["因为", "所以", "于是", "接着", "随后", "突然", "然而", "不过"]
        logic_density = sum(content.count(indicator) for indicator in logic_indicators)
        score += min(logic_density * 0.05, 2.0)  # 最多+2分

        return min(score, 10.0)

    def analyze_character_consistency(self, content: str) -> float:
        """分析角色一致性 (1-10分)"""
        if not self.main_characters:
            return 5.0

        paragraphs = [p.strip() for p in content.split("\n") if len(p.strip()) > 20]
        if not paragraphs:
            return 5.0

        score = 5.0
        action_indicators = [
            "说", "道", "想", "看", "走", "来", "去", "施展", "运起",
            "开口", "回答", "问", "笑", "怒", "叹", "转身", "站起",
            "坐下", "握", "抓", "推", "拉", "盯", "望", "低声", "高声",
            "声音", "眼神", "目光", "动作",
        ]

        for character in self.main_characters:
            char_count = content.count(character)
            if char_count == 0:
                continue
            score += min(char_count * 0.2, 1.5)

            active_paragraphs = 0
            for para in paragraphs:
                if character in para and any(ind in para for ind in action_indicators):
                    active_paragraphs += 1

            score += min(active_paragraphs * 0.15, 1.5)

        return min(score, 10.0)

    def analyze_writing_quality(self, content: str) -> float:
        """分析写作质量 (1-10分)"""
        if not content.strip():
            return 1.0

        score = 5.0

        # 字数评估
        word_count = len(content)
        if word_count >= 1000:
            score += 2.0
        elif word_count >= 500:
            score += 1.0
        elif word_count >= 200:
            score += 0.5

        # 段落结构
        paragraphs = [p.strip() for p in content.split("\n") if p.strip()]
        if len(paragraphs) >= 5:
            score += 1.0
        elif len(paragraphs) >= 3:
            score += 0.5

        # Expanded descriptive lexicon
        description_words = [
            "美丽",
            "壮观",
            "震撼",
            "恐怖",
            "温暖",
            "冰冷",
            "耀眼",
            "昏暗",
            "璀璨",
            "漆黑",
            "狰狞",
            "圣洁",
            "诡异",
            "宏大",
            "细腻",
            "深邃",
            "苍凉",
            "炽热",
            "阴森",
            "磅礴",
            "绚丽",
            "破败",
            "晶莹",
            "浑浊",
        ]
        desc_count = sum(content.count(word) for word in description_words)
        score += min(desc_count * 0.2, 2.0)

        return min(score, 10.0)

    def analyze_architecture_adherence(self, content: str) -> float:
        """分析架构遵循度 (1-10分)"""
        score = 5.0

        if not self.architecture_content:
            return score

        # 1. 检查核心概念 (Dynamic)
        if hasattr(self, "core_concepts") and self.core_concepts:
            concept_hits = sum(1 for c in self.core_concepts if c in content)
            # Cap at 3.0 points for concepts
            score += min(concept_hits * 0.2, 3.0)

        # 2. 检查主要角色 (Dynamic)
        if hasattr(self, "main_characters") and self.main_characters:
            char_hits = sum(1 for c in self.main_characters if c in content)
            score += min(char_hits * 0.5, 2.0)

        return min(score, 10.0)

    def analyze_setting_adherence(self, content: str, chapter_num: Optional[int] = None) -> float:
        """分析设定遵循度 (1-10分)

        FIX-A3: 当 chapter_num 指向无机制章时，基线提升到 8.0（合规），
        因为设定遵循度对悬疑/考据章的结构性不公（加分项绑定修真词汇）。
        面板命中仍在下方检测里重罚。
        """
        score = 5.0

        # FIX-A3: 无机制章基线提升（与 analyze_system_mechanism 同源逻辑）
        if chapter_num is not None:
            _bp = self._load_blueprint_for_scoring(chapter_num)
            if _bp and _blueprint_is_no_mechanism(_bp):
                score = 8.0

        # 🚨 根因修复：RPG 面板化倾向扣分（最高 -3.0）
        # 设定遵循度也必须惩罚"凭空为主角以外角色造系统"的写法。
        # 检测与 analyze_system_mechanism 同源的面板模式。
        import re as _re_setting_panel
        _setting_panel_patterns = [
            r"[\u4e00-\u9fff·A-Za-z]{2,12}系统[·•・:：][^\n]{2,40}",
            r"经验值[+\-=+:：]\s*\d+",
            r"经验池[：:]\s*\d+\s*/\s*\d+",
            r"升级阈值[：:]\s*\d+",
            r"系统升级中",
            r"综合判定更新",
        ]
        _setting_panel_hits = 0
        for _pat in _setting_panel_patterns:
            _setting_panel_hits += len(_re_setting_panel.findall(_pat, content))
        if _setting_panel_hits > 0:
            score -= min(0.5 * _setting_panel_hits, 3.0)

        # 1. Check WorldView/Core Concepts (Dynamic)
        # Use dynamically loaded core concepts if available
        if hasattr(self, "core_concepts") and self.core_concepts:
            concept_hits = sum(1 for c in self.core_concepts if c in content)
            score += min(concept_hits * 0.3, 3.0)
        else:
            # Fallback to generic terms
            world_concepts = ["修真界", "门派", "师傅", "弟子", "师兄", "师姐", "灵石", "法宝"]
            concept_count = sum(1 for concept in world_concepts if concept in content)
            score += min(concept_count * 0.4, 3.0)

        # 2. Check Cultivation System (Dynamic)
        cultivation_terms = self.cultivation_ranks
        cultivation_count = sum(content.count(term) for term in cultivation_terms)
        score += min(cultivation_count * 0.2, 2.0)

        return max(1.0, min(score, 10.0))

    def analyze_word_count_achievement(self, content: str, target_word_count: int = 3000) -> float:
        """分析字数达标率 (1-10分)"""
        word_count = len(content)

        # If target provided, score based on percentage of target
        if target_word_count > 0:
            ratio = word_count / target_word_count
            if ratio > 2.0:
                return 5.0
            elif ratio > 1.5:
                return 7.0
            elif ratio >= 1.0:
                return 10.0
            elif ratio >= 0.9:
                return 9.0 + (ratio - 0.9) * 10
            elif ratio >= 0.8:
                return 8.0 + (ratio - 0.8) * 10
            elif ratio >= 0.6:
                return 6.0 + (ratio - 0.6) * 10
            else:
                return max(1.0, ratio * 10)

        # Fallback to default hardcoded constraints if no target
        if word_count >= 3000:
            return 10.0
        elif word_count >= 2500:
            return 9.0 + (word_count - 2500) / 500
        elif word_count >= 2000:
            return 8.0 + (word_count - 2000) / 500
        elif word_count >= 1500:
            return 7.0 + (word_count - 1500) / 500
        elif word_count >= 1000:
            return 6.0 + (word_count - 1000) / 500
        elif word_count >= 800:
            return 5.0
        else:
            return max(1.0, word_count / 200)

    def analyze_emotional_tension(self, content: str) -> float:
        """分析情感张力 (1-10分)"""
        score = 5.0

        # Expanded Conflict Lexicon
        conflict_words = [
            "战斗",
            "争斗",
            "冲突",
            "危险",
            "生死",
            "仇恨",
            "愤怒",
            "恐惧",
            "绝望",
            "杀意",
            "威压",
            "对峙",
            "危机",
            "紧迫",
            "爆发",
            "毁灭",
            "重创",
            "濒死",
            "压迫",
            "窒息",
            "寒意",
            "警惕",
            "沉默",
            "僵持",
            "压抑",
            "试探",
            "博弈",
            "杀机",
            "绝境",
            "致命",
            "胁迫",
            "死亡",
            "逼迫",
            "颤抖",
            "绷紧",
            "寒意",
        ]
        conflict_count = sum(content.count(word) for word in conflict_words)
        score += min(conflict_count * 0.3, 3.0)

        # Expanded Emotion Lexicon
        emotion_words = [
            "激动",
            "感动",
            "悲伤",
            "高兴",
            "惊讶",
            "紧张",
            "放松",
            "狂喜",
            "绝望",
            "憧憬",
            "懊悔",
            "不甘",
            "冷漠",
            "戏谑",
            "贪婪",
            "敬畏",
        ]
        emotion_count = sum(content.count(word) for word in emotion_words)
        score += min(emotion_count * 0.2, 2.0)

        return min(score, 10.0)

    def analyze_system_mechanism(self, content: str, chapter_num: Optional[int] = None) -> float:
        """分析系统机制 (1-10分)

        FIX-A2: 当 chapter_num 指向无机制章时，评判标准反转——
        无面板且无系统违规 = 高分（合规），有面板 = 重罚（违规）。
        """
        score = 5.0

        # FIX-A2: 无机制章评判反转。先探测蓝图，命中则按合规逻辑评分。
        # 优先读权威蓝图文件 chapter_blueprints/chapter_N.txt（与
        # quality_loop_controller / text_optimizer 同源），回退到目录提取。
        _is_no_mech_chapter = False
        if chapter_num is not None:
            _bp = self._load_blueprint_for_scoring(chapter_num)
            if _bp and _blueprint_is_no_mechanism(_bp):
                _is_no_mech_chapter = True
        if _is_no_mech_chapter:
            # 无机制章的基线就是"正确地没有系统"，给合规高分；任何面板
            # 命中都在下方 panel 检测里重罚。元素/概念加分项跳过（文科
            # 悬疑章不该因为没有"灵力/真元"而失分）。
            score = 8.5

        # 🚨 根因修复：RPG 面板化倾向扣分（最高 -4.0）
        # 触发条件：检测到独立成段的「XX系统·XXX」「经验值+XX」「经验池：XX/XX」
        # 「升级阈值：XX」「等级：XX阶」「系统升级中」「综合判定更新」等结构化面板文字。
        # 这类写法等同网游UI，彻底破坏古典/仙侠沉浸感，必须强扣分。
        import re as _re_panel
        _panel_patterns = [
            r"[\u4e00-\u9fff·A-Za-z]{2,12}系统[·•・:：][^\n]{2,40}",  # 鉴史系统·主动触发
            r"经验值[+\-=+:：]\s*\d+",                                  # 经验值+30
            r"经验池[：:]\s*\d+\s*/\s*\d+",                             # 经验池：260/400
            r"升级阈值[：:]\s*\d+",                                     # 升级阈值：800
            r"系统升级中",                                              # 系统升级中
            r"综合判定更新",                                            # 综合判定更新
            r"系统[·•・]警告|系统[·•・]提示|系统[·•・]主动触发|系统[·•・]深度扫描|系统[·•・]全局判定",
            r"判定升级[：:]\s*[^\n]{2,30}",                            # 判定升级：存疑→篡改
            r"连击加成经验值|精度加成经验值|基础经验值",                 # 结算行
        ]
        _panel_hits = 0
        for _pat in _panel_patterns:
            _panel_hits += len(_re_panel.findall(_pat, content))
        if _panel_hits > 0:
            # 每命中 1 次扣 0.8 分，最高扣 4.0；至少命中 1 次即视为"存在 RPG 面板"。
            score -= min(0.8 * _panel_hits, 4.0)

        # Dynamic System/Magic Terms check
        # Prefer dynamically loaded concepts, fallback to defaults if empty
        if hasattr(self, "core_concepts") and self.core_concepts:
            # Filter for terms that likely represent system/magic mechanics
            # (Assuming core_concepts contains a mix, we use all of them broadly for mechanism adherence)
            mech_hits = sum(1 for c in self.core_concepts if c in content)
            score += min(mech_hits * 0.3, 4.0)
        else:
            # Fallback if no dynamic concepts found
            system_terms = ["灵力", "真元", "法力", "功法", "武技", "法术", "神通", "领域"]
            system_count = sum(content.count(term) for term in system_terms)
            score += min(system_count * 0.4, 3.0)

        # Dynamic Element/Attribute check (if part of architecture)
        # Scan content for common elemental words effectively
        common_elements = ["金", "木", "水", "火", "土", "风", "雷", "光", "暗", "阴", "阳"]
        element_count = sum(content.count(element) for element in common_elements)
        score += min(element_count * 0.2, 1.0)  # Lower weight for generic elements

        return max(1.0, min(score, 10.0))

    def analyze_content(
        self,
        content: str,
        use_llm: Optional[bool] = None,
        target_word_count: int = 3000,
        chapter_num: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        直接分析文本内容（无需保存文件）
        :param content: 章节内容
        :param use_llm: 是否使用LLM评分（None表示使用默认设置）
        :param target_word_count: 目标字数（默认3000）
        :param chapter_num: 章节号（用于获取大纲上下文）
        :return: 8维度评分字典，失败返回None
        """
        if not content:
            return {dimension: 1.0 for dimension in self.get_dimension_names()}

        # 决定是否使用LLM评分
        should_use_llm = use_llm if use_llm is not None else self.use_llm_scoring

        # 🆕 优先尝试LLM语义评分
        llm_parse_failed = False
        if should_use_llm and self.llm_scorer:
            # 获取上下文
            # FIX-118: blind [:2000] only covers the project preamble
            # (section 0), hiding the cost ledger, cultivation vocabulary,
            # and nine-arts rules from the scorer. The scorer then cannot
            # penalize chapters that violate these hard constraints.
            architecture_context = None
            if self.architecture_content:
                try:
                    from novel_generator.architecture_runtime_slice import (
                        build_runtime_architecture_context,
                        extract_volume_plot_view,
                    )
                    architecture_context = build_runtime_architecture_context(
                        self.architecture_content,
                        max_chars=4000,
                        required_sections=(0, 4, 133, 139, 141),
                        section_numbers_hint=(0, 4, 133, 139, 141),
                    )
                    # Inject current volume's plot points so the scorer can
                    # verify chapter events match the architecture's plan.
                    if chapter_num:
                        _vol_plot = extract_volume_plot_view(
                            self.architecture_content, chapter_num, max_chars=3000
                        )
                        if _vol_plot:
                            architecture_context = (
                                architecture_context + "\n\n" + _vol_plot
                            )
                except Exception:
                    architecture_context = self.architecture_content[:2000]

            blueprint_context = self._load_blueprint_for_scoring(chapter_num) if chapter_num else None
            llm_scores = self.llm_scorer.score_content(
                content, architecture_context, blueprint_context
            )
            if llm_scores:
                # LLM评分成功，添加字数和综合评分（使用加权计算）
                scores: Dict[str, Any] = llm_scores.copy()
                # Round-29: floor architecture_adherence at the heuristic
                # baseline. The LLM semantic scorer is noisy on this
                # 0.05-weight, circuit-breaker-gated dimension (false-
                # negative 2-3 scores on chapters that follow the
                # architecture), which would trigger the catastrophic
                # veto and tank good chapters. The heuristic (concept /
                # character keyword hits) is the reliable floor; real
                # deviations are caught by the architecture hard gate.
                try:
                    _llm_arch = float(scores.get("架构遵循度", 10.0))
                except (TypeError, ValueError):
                    _llm_arch = 10.0
                _heur_arch = self.analyze_architecture_adherence(content)
                if _llm_arch < _heur_arch:
                    scores["架构遵循度"] = _heur_arch
                scores["字数"] = len(content)
                scores["综合评分"] = calculate_weighted_score(scores)
                scores["评分模式"] = "LLM语义评分（加权）"
                scores["_llm_parse_failed"] = False
                logging.info(f"使用LLM语义评分，综合分: {scores['综合评分']}")
                return scores
            else:
                logging.warning("LLM评分失败，回退到关键词评分")
                llm_parse_failed = True
                last_failure = getattr(self.llm_scorer, "last_parse_failure", None)
                if isinstance(last_failure, dict):
                    logging.warning(
                        "LLM评分解析失败详情: reason=%s, model=%s, raw=%s",
                        last_failure.get("reason", ""),
                        last_failure.get("model_name", ""),
                        str(last_failure.get("raw_response_preview", ""))[:180],
                    )

        # 关键词评分（作为默认）+ 启发式修正（LLM失败回退）
        scores: Dict[str, Any] = {
            "剧情连贯性": self.analyze_plot_coherence(content),
            "角色一致性": self.analyze_character_consistency(content),
            "写作质量": self.analyze_writing_quality(content),
            "架构遵循度": self.analyze_architecture_adherence(content),
            "设定遵循度": self.analyze_setting_adherence(content, chapter_num),
            "字数达标率": self.analyze_word_count_achievement(content, target_word_count),
            "情感张力": self.analyze_emotional_tension(content),
            "系统机制": self.analyze_system_mechanism(content, chapter_num),
        }

        # 添加字数统计
        scores["字数"] = len(content)

        # 启发式回退修正：纳入结尾钩子/重复惩罚，降低关键词堆砌欺骗性
        self._apply_heuristic_adjustments(scores, content)

        # 使用加权计算综合评分（情感张力权重最高）
        scores["综合评分"] = calculate_weighted_score(scores)
        scores["评分模式"] = "混合启发式评分（LLM回退）" if should_use_llm else "关键词评分（加权）"
        scores["_llm_parse_failed"] = bool(llm_parse_failed)

        # 🆕 题材维度扩展评分
        if self.genre_extender:
            genre_scores = self.genre_extender.get_genre_scores(content)
            if genre_scores:
                scores["题材维度"] = genre_scores
                scores["题材综合分"] = self.genre_extender.calculate_genre_weighted_score(
                    genre_scores
                )
                scores["检测题材"] = self.genre

                # 获取改进建议
                improvement_hints = self.genre_extender.get_improvement_hints(genre_scores)
                if improvement_hints:
                    scores["题材改进建议"] = improvement_hints

        return scores

    def _apply_heuristic_adjustments(self, scores: Dict[str, Any], content: str) -> None:
        """在LLM不可用时增加轻量启发式修正，提升评分稳定性。"""
        if not content:
            return

        tail = content[-800:]
        hook_keywords = [
            "悬念",
            "危机",
            "未完",
            "然而",
            "却在",
            "下一刻",
            "忽然",
            "骤然",
            "？",
            "……",
        ]
        hook_hits = sum(1 for k in hook_keywords if k in tail)
        if hook_hits == 0:
            scores["情感张力"] = max(1.0, float(scores.get("情感张力", 7.0)) - 1.0)
        elif hook_hits >= 3:
            scores["情感张力"] = min(10.0, float(scores.get("情感张力", 7.0)) + 0.5)

        paragraphs = [p.strip() for p in re.split(r"\n{2,}", content) if p.strip()]
        if paragraphs:
            seen = set()
            dup = 0
            for p in paragraphs:
                key = p[:80]
                if key in seen:
                    dup += 1
                else:
                    seen.add(key)
            dup_ratio = dup / max(1, len(paragraphs))
            if dup_ratio > 0.12:
                scores["写作质量"] = max(1.0, float(scores.get("写作质量", 7.0)) - 1.0)
                scores["剧情连贯性"] = max(1.0, float(scores.get("剧情连贯性", 7.0)) - 0.5)

    def analyze_chapter(self, chapter_num: int, target_word_count: int = 3000) -> Dict[str, float]:
        """分析单个章节"""
        chapter_file = self.chapters_path / f"chapter_{chapter_num}.txt"

        try:
            with open(chapter_file, "r", encoding="utf-8") as f:
                content = f.read().strip()
        except Exception as e:
            print(f"读取章节 {chapter_num} 失败: {e}")
            # 返回最低分
            return {dimension: 1.0 for dimension in self.get_dimension_names()}

        return self.analyze_content(
            content, target_word_count=target_word_count, chapter_num=chapter_num
        )

    def _get_chapter_blueprint(self, chapter_num: int) -> str:
        """从目录文件中提取特定章节的大纲"""
        if not self.directory_content:
            return ""

        try:
            # 简单正则匹配：查找 "第X章" 到下一章或文件结束之间的内容
            # 模式支持：第1章、第 1 章、Chapter 1
            pattern = re.compile(
                rf"(第\s*{chapter_num}\s*章|Chapter\s*{chapter_num})[:\s](.+?)(?=(第\s*\d+\s*章|Chapter\s*\d+|$))",
                re.DOTALL | re.IGNORECASE,
            )
            match = pattern.search(self.directory_content)
            if match:
                return match.group(0).strip()
        except Exception as e:
            logging.warning(f"提取章节 {chapter_num} 大纲失败: {e}")

        return ""

    def _load_blueprint_for_scoring(self, chapter_num: int) -> str:
        """Load a chapter blueprint for scoring, preferring the authoritative
        chapter_blueprints/chapter_N.txt file (same source the quality-loop
        lock loader uses) and falling back to Novel_directory.txt extraction.

        The directory regex truncates at ~34 chars and misses the
        系统机制变化 line, which breaks no-mechanism detection. This helper
        keeps the LLM critic and keyword fallback on the same source of truth.
        """
        if chapter_num is None:
            return ""
        _bp_file = getattr(self, "novel_path", None)
        if _bp_file is not None:
            _bp_path = Path(_bp_file) / "chapter_blueprints" / f"chapter_{chapter_num}.txt"
            if _bp_path.exists():
                try:
                    return _bp_path.read_text(encoding="utf-8")
                except (OSError, UnicodeError):
                    pass
        return self._get_chapter_blueprint(chapter_num) or ""

    def get_dimension_names(self) -> List[str]:
        """获取评分维度名称"""
        return [
            "剧情连贯性",
            "角色一致性",
            "写作质量",
            "架构遵循度",
            "设定遵循度",
            "字数达标率",
            "情感张力",
            "系统机制",
        ]

    def _detect_existing_chapter_numbers(self) -> List[int]:
        """扫描 chapters 目录，返回实际存在的 chapter_N.txt 编号列表（升序）。"""
        import re as _re
        nums = []
        if not self.chapters_path.exists():
            return nums
        for entry in self.chapters_path.iterdir():
            if entry.is_file():
                m = _re.match(r"chapter_(\d+)\.txt$", entry.name)
                if m:
                    nums.append(int(m.group(1)))
        return sorted(nums)

    def analyze_all_chapters(self, max_chapters: int = 400) -> Dict[int, Dict[str, float]]:
        """批量分析所有章节。

        优先扫描 chapters 目录中实际存在的 chapter_N.txt 文件，避免对
        不存在的章节做无意义分析（此前硬编码迭代 1..400 会为缺失章节
        生成只有维度键、缺少「综合评分」的残缺记录，导致报告生成崩溃）。
        """
        detected = self._detect_existing_chapter_numbers()
        chapter_nums = detected if detected else list(range(1, max_chapters + 1))
        total = len(chapter_nums)
        print(f"开始分析 {total} 章...")

        all_scores = {}

        for idx, chap_num in enumerate(chapter_nums, 1):
            if idx % 50 == 0:
                print(f"进度: {idx}/{total}")

            scores = self.analyze_chapter(chap_num)
            # 跳过读取失败的章节（残缺记录会破坏报告统计）
            if scores and "综合评分" in scores:
                all_scores[chap_num] = scores
            else:
                print(f"跳过第 {chap_num} 章：无有效评分")

            # 保存中间结果
            if idx % 100 == 0:
                self.save_intermediate_results(all_scores, f"temp_results_chapter_{chap_num}.json")

        print("分析完成!")
        self.scores = all_scores
        return all_scores

    def save_intermediate_results(self, scores: Dict[Any, Any], filename: str) -> None:
        """保存中间结果"""
        try:
            with open(filename, "w", encoding="utf-8") as f:
                json.dump(scores, f, ensure_ascii=False, indent=2)
            print(f"中间结果已保存: {filename}")
        except Exception as e:
            print(f"保存中间结果失败: {e}")

    def generate_markdown_report(self, scores: Dict[int, Dict[str, float]]) -> str:
        """生成Markdown报告"""
        # 只统计具备完整评分的章节（防御：缺失章节不应进入此处）
        valid = {
            chap: s for chap, s in scores.items()
            if isinstance(s, dict) and s.get("综合评分") is not None
        }
        if not valid:
            return "# 小说质量分析报告\n\n无有效评分数据。"
        # 后续逻辑全部基于 valid，避免缺失章节的残缺记录引发 KeyError
        scores = valid

        dimensions = self.get_dimension_names()

        # 计算统计数据
        dimension_stats = {}
        for dimension in dimensions:
            values = [valid[chap][dimension] for chap in valid.keys() if dimension in valid[chap]]
            dimension_stats[dimension] = {
                "平均": round(statistics.mean(values), 2),
                "最高": round(max(values), 2),
                "最低": round(min(values), 2),
                "中位数": round(statistics.median(values), 2),
            }

        # 综合评分统计
        overall_scores = [valid[chap]["综合评分"] for chap in valid.keys()]
        overall_stats = {
            "平均": round(statistics.mean(overall_scores), 2),
            "最高": round(max(overall_scores), 2),
            "最低": round(min(overall_scores), 2),
            "中位数": round(statistics.median(overall_scores), 2),
        }

        # 找出最高分和最低分章节
        highest_chapter = max(valid.keys(), key=lambda x: valid[x]["综合评分"])
        lowest_chapter = min(valid.keys(), key=lambda x: valid[x]["综合评分"])

        # 生成报告
        report = f"""# 小说质量分析报告

**生成时间**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
**分析章节**: {len(scores)} 章
**评分维度**: {len(dimensions)} 个维度

## 总体质量概览

| 指标 | 分数 | 章节 |
|------|------|------|
| 平均分 | {overall_stats["平均"]}/10 | - |
| 最高分 | {overall_stats["最高"]}/10 | 第{highest_chapter}章 |
| 最低分 | {overall_stats["最低"]}/10 | 第{lowest_chapter}章 |
| 中位数 | {overall_stats["中位数"]}/10 | - |

## 8维度评分统计

| 维度 | 平均分 | 最高分 | 最低分 | 中位数 |
|------|--------|--------|--------|--------|"""

        for dimension in dimensions:
            stats = dimension_stats[dimension]
            report += f"\n| {dimension} | {stats['平均']}/10 | {stats['最高']}/10 | {stats['最低']}/10 | {stats['中位数']}/10 |"

        report += f"""

## 质量分布分析

### 优秀章节 (8.5分以上)
"""

        excellent_chapters = [chap for chap in valid.keys() if valid[chap]["综合评分"] >= 8.5]
        if excellent_chapters:
            report += (
                f"共 {len(excellent_chapters)} 章: {', '.join(map(str, excellent_chapters[:10]))}"
            )
            if len(excellent_chapters) > 10:
                report += f" 等{len(excellent_chapters)}章"
        else:
            report += "无"

        report += f"""

### 良好章节 (7.0-8.4分)
"""

        good_chapters = [chap for chap in valid.keys() if 7.0 <= valid[chap]["综合评分"] < 8.5]
        report += f"共 {len(good_chapters)} 章: {len(good_chapters) / max(len(valid), 1) * 100:.1f}%"

        report += f"""

### 需改进章节 (6.0分以下)
"""

        poor_chapters = [chap for chap in valid.keys() if valid[chap]["综合评分"] < 6.0]
        if poor_chapters:
            report += f"共 {len(poor_chapters)} 章: {', '.join(map(str, poor_chapters[:10]))}"
            if len(poor_chapters) > 10:
                report += f" 等{len(poor_chapters)}章"
        else:
            report += "无"

        report += f"""

## 详细章节评分表

| 章节 | 剧情连贯性 | 角色一致性 | 写作质量 | 架构遵循度 | 设定遵循度 | 字数达标率 | 情感张力 | 系统机制 | 综合评分 |
|------|-----------|-----------|---------|-----------|-----------|-----------|---------|---------|---------|"""

        # 按章节号排序
        sorted_chapters = sorted(scores.keys())
        for chapter in sorted_chapters:
            chap_scores = scores[chapter]
            report += f"\n| {chapter} | "
            report += " | ".join([f"{chap_scores[dim]:.1f}" for dim in dimensions])
            report += f" | {chap_scores['综合评分']:.1f} |"

        report += f"""

## 分析结论

1. **整体质量**: {overall_stats["平均"]}/10分，{
            "表现优秀"
            if overall_stats["平均"] >= 8
            else "表现良好"
            if overall_stats["平均"] >= 7
            else "需要改进"
        }
2. **最强维度**: {max(dimension_stats.keys(), key=lambda x: dimension_stats[x]["平均"])} (平均{
            max(dimension_stats.values(), key=lambda x: x["平均"])["平均"]
        }分)
3. **最弱维度**: {min(dimension_stats.keys(), key=lambda x: dimension_stats[x]["平均"])} (平均{
            min(dimension_stats.values(), key=lambda x: x["平均"])["平均"]
        }分)
4. **优秀章节比例**: {len(excellent_chapters) / len(scores) * 100:.1f}%
5. **需改进章节比例**: {len(poor_chapters) / len(scores) * 100:.1f}%

## 改进建议

### 针对{min(dimension_stats.keys(), key=lambda x: dimension_stats[x]["平均"])}维度的建议:
- 加强该维度的相关内容设计
- 提高该要素在章节中的比重和表现力
- 参考高分章节的优秀做法

### 针对低分章节的建议:
- 重点分析第{", ".join(map(str, poor_chapters[:5]))}章等问题章节
- 补充缺失的核心要素
- 加强剧情连贯性和角色刻画

---
*报告生成完成时间: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}*
"""

        return report


def main():
    """主函数"""
    import sys

    if len(sys.argv) > 1:
        novel_path = sys.argv[1]
    else:
        print("Usage: python chapter_quality_analyzer.py <novel_folder_path>")
        print("Example: python chapter_quality_analyzer.py wxhyj")
        sys.exit(1)

    print(f"🚀 启动小说质量分析: {novel_path}")

    # 创建分析器
    analyzer = ChapterQualityAnalyzer(novel_path)

    # 分析所有章节
    scores = analyzer.analyze_all_chapters(400)

    # 保存详细结果
    result_file = f"{novel_path}/chapter_analysis_results.json"
    analyzer.save_intermediate_results(scores, result_file)

    # 生成报告
    report = analyzer.generate_markdown_report(scores)

    # 保存报告
    report_file = f"{novel_path}/chapter_quality_report.md"
    with open(report_file, "w", encoding="utf-8") as f:
        f.write(report)

    print(f"✅ 分析完成！报告已保存至: {report_file}")
    print(f"📊 详细数据已保存至: {result_file}")


if __name__ == "__main__":
    main()
