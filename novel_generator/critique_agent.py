#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
毒舌读者评论员 (Critic Agent - "键盘侠"版)
专门负责在生成后进行"情绪价值"和"阅读体验"的极限压力测试。
v3.1: 增强独立性 — 反共识策略防止自评偏见 (Fix 1.3)
"""

import logging
import json
import re
from typing import Dict, Any, Optional
from llm_adapters import create_llm_adapter
from novel_generator.common import write_llm_interaction_log, set_llm_log_context
from novel_generator.token_budget import estimate_tokens

# 🆕 Fix 1.3: 反共识前缀 — 当用同一LLM时注入，强制对抗性思维
ANTI_CONSENSUS_PREFIX = """【⚠️ 独立评审模式】
你的角色是"严格审稿人"。你的任务是精准定位问题，而非一味否定。请遵守以下原则：
1. **带着高标准审视**：请以挑剔的专业眼光阅读，但最终评分必须基于实际质量。
2. **对事不对人**：指出具体问题（哪段、哪句），而非空泛谩骂。
3. **公平评分**：文笔出色、剧情扎实、沉浸感强的章节可以给7-9分。只有真正存在严重问题的章节才给4-6分。垃圾才给4分以下。
4. **评分校准**：如果你找不到任何具体的剧情硬伤、逻辑漏洞或出戏问题，请给7分以上。不要为了"找茬"而强行压分。

"""


class PoisonousReaderAgent:
    """
    毒舌读者 Agent
    人设：S级网文老书虫，挑剔，毒舌，没耐心。
    职责：
    1. 喷水文：如果觉得注水，直接开喷。
    2. 找逻辑硬伤：反派降智？主角圣母？直接喷。
    3. 测爽点：看完这一章，如果没有"追更"的冲动，就是失败。
    """

    # 毒舌 Prompt
    CRITIC_PROMPT = """你是一位拥有20年书龄的【资深网文老书虫】。你阅书无数，眼光极高，嘴巴极毒。你最讨厌三件事：1. 剧情注水（骗钱）；2. 逻辑弱智（侮辱智商）；3. 仙侠文旁白里冒出现代游戏界面（如HP数值、百分比、进度条、加载中、数据流、服务器）。

现在，请你试读以下这章新出的网文。请完全抛弃客套，用最犀利、最直白、甚至带点攻击性的语言（贴吧/书评区风格）进行点评。

【阅读内容】
{content}

【点评维度】
1. **期待感 (Hook)**：看完这章，我是否迫不及待想看下一章？如果我内心毫无波澜，甚至想弃书，请直说。
2. **信息密度 (Density)**：有没有废话？有没有为了凑字数而写的景物描写？有没有车轱辘话？
3. **逻辑智商 (Logic)**：角色是不是弱智？反派是不是无脑嘲讽？主角是不是圣母？
4. **爽点 (Cool Factor)**：这章爽不爽？憋屈不憋屈？
5. **沉浸感 (Immersion)**：检查沉浸感，但区分"现代游戏界面"与"古典化系统描写"。
   - **出戏（可扣分甚至拒收）**：旁白中出现现代游戏/编程词汇（HP数值、百分比、进度条、加载中、数据流、下载、服务器、Bug、CPU、能量槽）。
   - **允许（不算出戏）**：本作的"金手指/系统"设定通过古典化意象呈现——例如天书残石以丈、息、时辰、阶、重等古典单位描述方位、距离、等级。这类描写属于系统流小说的合法叙事手段，**不得因此拒收**。
   - 判定：仅当旁白出现明确的现代游戏界面词汇时才扣分；用古典单位度量的系统描写视为合格。

【判定标准】
- **收货 (Pass)**：虽然有小毛病，但总体好看，我会追更。
- **拒收 (Reject)**：垃圾，退钱！我不看了。（注水、逻辑硬伤、或严重出戏）

【输出格式】(JSON)
{{
    "rating": "Pass/Reject",  // 只有这两个选项
    "score": 7.5, // 0-10分，低于6.0分建议直接切书
    "toxic_comment": "（针对本章具体问题的犀利点评，不要套模板）", // 毒舌短评
    "improvement_demand": "（针对本章具体问题给出可执行的修改要求，不要套模板）" // 修改要求
}}

请开始你的表演（点评）："""

    def __init__(self, llm_config: Dict[str, Any], is_independent: bool = False):
        """
        初始化毒舌读者
        :param llm_config: LLM配置
        :param is_independent: 是否使用独立LLM（非生成用同一模型）
        """
        self.llm_config = llm_config
        self.is_independent = is_independent
        self.llm_adapter = None
        if llm_config:
            try:
                self.llm_adapter = create_llm_adapter(
                    interface_format=llm_config.get("interface_format", "openai"),
                    api_key=llm_config.get("api_key", ""),
                    base_url=llm_config.get("base_url", ""),
                    model_name=llm_config.get("model_name", ""),
                    temperature=0.8,  # 🆕 提高temperature增加评判多样性
                    # Round-20b: critic feedback was being truncated at
                    # the old hard cap of 1200 (9.8% of real responses),
                    # discarding the real rating/score. Honor the config
                    # and raise the default so the 4-field JSON + detailed
                    # multi-point feedback can complete.
                    max_tokens=int(
                        llm_config.get("critic_max_tokens")
                        or llm_config.get("max_tokens")
                        or 2048
                    ),
                    timeout=llm_config.get("timeout", 60),
                    # R37: 毒舌输出结构化 JSON，关 thinking 避免烧预算。
                    disable_thinking=True,
                )
                mode_label = "独立模式" if is_independent else "共用模式(含反共识策略)"
                logging.info(f"😠 毒舌读者(Critic Agent) 已上线 [{mode_label}]，随时准备开喷。")
            except (RuntimeError, ValueError, TypeError, OSError, TimeoutError, Exception) as e:
                logging.warning(f"毒舌读者初始化失败: {e}")

    def critique_chapter(
        self,
        content: str,
        *,
        chapter_num: Optional[int] = None,
        project_path: Optional[str] = None,
        stage: str = "critic_agent",
        iteration: Optional[int] = None,
    ) -> Dict[str, Any]:
        """对章节进行毒舌点评"""
        if not self.llm_adapter:
            return {
                "rating": "Pass",
                "score": 7.0,
                "toxic_comment": "（评论员未上线，默认好评）",
                "parse_failed": False,
            }

        try:
            if chapter_num is not None or project_path:
                set_llm_log_context(
                    project_path=project_path if project_path else None,
                    chapter_num=chapter_num if chapter_num is not None else None,
                    model_name=self.llm_config.get("model_name", ""),
                    interface_format=self.llm_config.get("interface_format", ""),
                )

            truncated_content = self._sample_for_review(content, max_tokens=3000)
            prompt = self.CRITIC_PROMPT.format(content=truncated_content)

            # 🆕 Fix 1.3: 非独立模式时注入反共识前缀
            if not self.is_independent:
                prompt = ANTI_CONSENSUS_PREFIX + prompt

            response = self.llm_adapter.invoke(prompt)

            # 解析 JSON
            result = self._parse_json(response)
            if result:
                result = self._normalize_result(result)
                log_meta = {
                    "critic_mode": "independent"
                    if self.is_independent
                    else "shared_with_anti_consensus",
                    "rating": result.get("rating"),
                    "score": result.get("score"),
                    "parse_failed": bool(result.get("parse_failed", False)),
                }
                if iteration is not None:
                    log_meta["iteration"] = int(iteration)
                write_llm_interaction_log(
                    prompt=prompt,
                    response=str(response or ""),
                    stage=stage,
                    extra_meta=log_meta,
                )
                logging.info(f"😠 读者评价: [{result.get('rating')}] {result.get('toxic_comment')}")
                return result
            else:
                log_meta = {
                    "critic_mode": "independent"
                    if self.is_independent
                    else "shared_with_anti_consensus",
                    "rating": "Error",
                    "score": 0.0,
                    "parse_failed": True,
                }
                if iteration is not None:
                    log_meta["iteration"] = int(iteration)
                write_llm_interaction_log(
                    prompt=prompt,
                    response=str(response or ""),
                    stage=stage,
                    extra_meta=log_meta,
                )
                logging.warning("毒舌读者输出解析失败，标记为Error，不可放行")
                return {
                    "rating": "Error",
                    "score": 0.0,
                    "toxic_comment": "评审输出格式异常，不可放行。",
                    "improvement_demand": "评审解析失败，需人工审核或重试",
                    "parse_failed": True,
                }

        except (RuntimeError, ValueError, TypeError, OSError) as e:
            logging.error(f"毒舌点评出错: {e}")
            return {
                "rating": "Error",
                "score": 0.0,
                "toxic_comment": f"点评系统失效，不可放行: {e}",
                "improvement_demand": "点评系统失效，需人工审核或重试",
                "parse_failed": True,
            }

    def _parse_json(self, text: str) -> Optional[Dict]:
        """鲁棒 JSON 提取：支持 markdown code block、单引号 JSON、行内噪声。"""
        try:
            if not text:
                return None

            raw = text.strip()

            # 优先提取 ```json ... ``` 或 ``` ... ``` 代码块
            block_match = re.search(
                r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", raw, flags=re.IGNORECASE
            )
            if block_match:
                raw = block_match.group(1).strip()

            # 退化到首尾大括号切片
            if not raw.startswith("{") or not raw.endswith("}"):
                start = raw.find("{")
                end = raw.rfind("}")
                if start != -1 and end != -1 and start < end:
                    raw = raw[start : end + 1]

            # 先尝试标准 JSON
            try:
                parsed = json.loads(raw)
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                pass

            # 回退：将单引号键值对替换为双引号（保守替换）
            normalized = re.sub(r"(?<=\{|,)\s*'([^']+)'\s*:", r' "\1":', raw)
            normalized = re.sub(r":\s*'([^']*)'", r': "\1"', normalized)
            normalized = re.sub(r",\s*([}\]])", r"\1", normalized)
            parsed = json.loads(normalized)
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            pass
        # Truncation recovery: never discard the critic's real
        # judgment just because max_tokens cut the JSON short.
        recovered = self._recover_truncated_critic_json(text)
        if recovered is not None:
            return recovered
        return None

    @staticmethod
    def _recover_truncated_critic_json(text: str) -> Optional[Dict]:
        """Last-resort field recovery for truncated critic JSON.

        When the LLM hits max_tokens mid-response, the JSON object is never
        closed and the standard/normalized parsers return None. The critic's
        real rating, score, and (most valuable) improvement_demand are then
        discarded in favor of a blind fallback score. This method recovers
        the known schema fields via regex so the quality loop can still act
        on the critic's actual judgment.

        Schema (CritiqueAgent): rating(str), score(number),
        toxic_comment(str), improvement_demand(str).
        """
        if not text or "{" not in text:
            return None

        result: Dict = {"parse_failed": True, "_truncated_recovered": True}

        # rating: quoted string right after "rating":
        m = re.search(r'"rating"\s*:\s*"([^"]*)"', text)
        if m:
            result["rating"] = m.group(1).strip()

        # score: number right after "score":
        m = re.search(r'"score"\s*:\s*([0-9]+(?:\.[0-9]*)?)', text)
        if m:
            try:
                result["score"] = float(m.group(1))
            except ValueError:
                pass

        def _extract_string(field: str) -> str:
            # Match "field": "  then capture up to the next unescaped " (or end).
            # In truncated text the closing quote may be missing, so we fall
            # back to end-of-text and strip trailing JSON punctuation.
            mm = re.search(
                r'"' + field + r'"\s*:\s*"', text
            )
            if not mm:
                return ""
            rest = text[mm.end():]
            # Try to find the closing quote (not preceded by a backslash).
            close = re.search(r'(?<!\\)"', rest)
            if close:
                return rest[: close.start()]
            # Truncated: take to end, strip trailing noise.
            cleaned = rest.rstrip()
            for tail in ('```', '}', ']', ',', ' '):
                while cleaned.endswith(tail):
                    cleaned = cleaned[: -len(tail)].rstrip()
            return cleaned

        tc = _extract_string("toxic_comment")
        if tc:
            result["toxic_comment"] = tc
        demand = _extract_string("improvement_demand")
        if demand:
            result["improvement_demand"] = demand

        # Only return if we recovered at least one meaningful field.
        if "rating" in result or "score" in result or demand:
            return result
        return None

    @staticmethod
    def _normalize_rating(raw) -> str:
        """Normalize LLM rating to "Pass"/"Reject".

        Fail-closed: any unrecognized value defaults to "Reject" so a
        parsing oddity or Chinese synonym cannot leak a bad chapter through
        the critic gate.  Chinese pass/reject terms are mapped explicitly.
        """
        val = str(raw or "").strip()
        if not val:
            return "Reject"
        low = val.lower()
        # Reject terms — checked first so "不合格" wins over "合格".
        if low in ("reject", "rejected", "fail", "failed", "reject!"):
            return "Reject"
        if any(t in val for t in ("拒收", "拒绝", "不合格", "垃圾", "退钱", "退稿", "打回", "弃书", "不通过")):
            return "Reject"
        # Pass terms
        if low in ("pass", "ok", "approve", "approved", "accept", "accepted"):
            return "Pass"
        if any(t in val for t in ("收货", "通过", "接受", "合格", "追更")):
            return "Pass"
        # Truly unrecognized — fail-closed
        logging.warning(
            "critique_agent: 无法识别的评分值 %r，默认判定为 Reject（安全策略）", raw
        )
        return "Reject"

    def _normalize_result(self, result: Dict[str, Any]) -> Dict[str, Any]:
        """归一化评分结果，避免异常值影响门控。"""
        data = dict(result or {})
        rating = self._normalize_rating(data.get("rating", ""))
        data["rating"] = rating

        try:
            score = float(data.get("score", 7.5))
        except (ValueError, TypeError):
            score = 7.5
        data["score"] = max(0.0, min(10.0, score))
        data["toxic_comment"] = str(data.get("toxic_comment", "")).strip()
        data["improvement_demand"] = str(data.get("improvement_demand", "")).strip()
        data["parse_failed"] = False
        return data

    def _trim_to_token_budget(self, content: str, max_tokens: int = 2000) -> str:
        if not content:
            return content
        if estimate_tokens(content) <= max_tokens:
            return content
        paragraphs = content.split("\n")
        result_parts: list[str] = []
        current_tokens = 0
        for para in paragraphs:
            para_tokens = estimate_tokens(para)
            if current_tokens + para_tokens > max_tokens:
                break
            result_parts.append(para)
            current_tokens += para_tokens
        return "\n".join(result_parts)

    def _sample_for_review(self, content: str, max_tokens: int = 3000) -> str:
        """Three-segment sampling: beginning + middle + end for full-chapter coverage.

        Replaces old _trim_to_token_budget which only saw the first ~2000 tokens
        and missed mid/end chapter issues like RPG-UI panels and tech-term leaks.
        """
        if not content:
            return content
        if estimate_tokens(content) <= max_tokens:
            return content
        paragraphs = [p for p in content.split("\n") if p.strip()]
        if not paragraphs:
            return content
        total_paras = len(paragraphs)
        third = max(1, total_paras // 3)
        per_segment_budget = max_tokens // 3

        def _fill_segment(start: int, end: int, budget: int) -> list:
            result = []
            used = 0
            for i in range(start, min(end, total_paras)):
                para = paragraphs[i]
                pt = estimate_tokens(para)
                if used + pt > budget:
                    break
                result.append(para)
                used += pt
            return result

        beginning = _fill_segment(0, third, per_segment_budget)
        middle = _fill_segment(third, third * 2, per_segment_budget)
        ending = _fill_segment(third * 2, total_paras, per_segment_budget)

        parts = []
        if beginning:
            parts.append("\n".join(beginning))
        if middle:
            parts.append("\n[以下为章节中段,前文已省略]\n" + "\n".join(middle))
        if ending:
            parts.append("\n[以下为章节尾段,中间已省略]\n" + "\n".join(ending))

        return "\n".join(parts)
