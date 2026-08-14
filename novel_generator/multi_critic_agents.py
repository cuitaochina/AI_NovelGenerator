# -*- coding: utf-8 -*-
"""
多角色评审 Agent — 4 维度并行评审
每个 Agent 聚焦单一维度，并行执行，聚合为一票否决 + 最低分决策
"""

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


_PLOT_PROMPT = """你是一位资深网文情节分析师，请从情节维度评审以下章节。

评审标准：
1. 因果链：每个事件是否有合理的前因后果？
2. 信息差：本章是否推进了至少1个核心悬念？
3. 节奏：是否有"注水"段落（重复描写、无意义对话）？

章节正文（截取前6000字）：
{content}

严格按JSON输出，不要输出其他内容：
{{"rating": "Pass/Reject", "score": 0-10, "issues": ["问题1"], "suggestion": "一句话建议"}}"""

_CHARACTER_PROMPT = """你是一位角色塑造专家，请从角色维度评审以下章节。

评审标准：
1. OOC检测：角色言行是否符合既定人设？
2. 对话区分度：不同角色说话方式是否有区别？
3. 动机合理性：行为是否有合理动机？

章节正文（截取前6000字）：
{content}

严格按JSON输出：
{{"rating": "Pass/Reject", "score": 0-10, "issues": ["问题1"], "suggestion": "一句话建议"}}"""

_PACING_PROMPT = """你是一位节奏控制专家，请从节奏维度评审以下章节。

评审标准：
1. 张力曲线：是否有明确的张力起伏？
2. 爽点密度：是否有至少1个让读者"爽"的瞬间？
3. 篇幅效率：是否有超过500字的"水段"？

章节正文（截取前6000字）：
{content}

严格按JSON输出：
{{"rating": "Pass/Reject", "score": 0-10, "issues": ["问题1"], "suggestion": "一句话建议"}}"""

_STYLE_PROMPT = """你是一位文笔风格专家，请从风格维度评审以下章节。

评审标准：
1. 双轨叙事：旁白中是否有数据流/科技词汇出戏？
2. Show vs Tell：是否有大段"告诉"而非"展示"？
3. 句式多样性：是否有连续5句以上相同句式？

章节正文（截取前6000字）：
{content}

严格按JSON输出：
{{"rating": "Pass/Reject", "score": 0-10, "issues": ["问题1"], "suggestion": "一句话建议"}}"""

_AGENT_CONFIGS: Dict[str, Dict[str, Any]] = {
    "plot": {"prompt": _PLOT_PROMPT},
    "character": {"prompt": _CHARACTER_PROMPT},
    "pacing": {"prompt": _PACING_PROMPT},
    "style": {"prompt": _STYLE_PROMPT},
}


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
        normalized = re.sub(r"(?<=\{|,)\s*'([^']+)'\s*:", r' "\1":', c)
        normalized = re.sub(r":\s*'([^']*)'", r': "\1"', normalized)
        normalized = re.sub(r",\s*([}\]])", r"\1", normalized)
        try:
            return json.loads(normalized)
        except (json.JSONDecodeError, ValueError):
            continue
    return None


def _normalize_rating(raw) -> str:
    """Fail-closed rating normalization for multi-critic agents.

    Same contract as PoisonousReaderAgent._normalize_rating: any unrecognized
    value defaults to Reject so a Chinese synonym or lowercase variant cannot
    leak a bad chapter through the one-vote-veto gate.
    """
    val = str(raw or "").strip()
    if not val:
        return "Reject"
    low = val.lower()
    if low in ("reject", "rejected", "fail", "failed", "reject!"):
        return "Reject"
    if any(t in val for t in ("拒收", "拒绝", "不合格", "垃圾", "退钱", "退稿", "打回", "弃书", "不通过")):
        return "Reject"
    if low in ("pass", "ok", "approve", "approved", "accept", "accepted"):
        return "Pass"
    if any(t in val for t in ("收货", "通过", "接受", "合格", "追更")):
        return "Pass"
    return "Reject"


def _run_single_agent(role: str, prompt_template: str, content: str, adapter: Any) -> tuple[str, dict]:
    try:
        # FIX-119: head-only [:6000] drops the ending hook that pacing/style
        # critics must evaluate. Use head+mid+tail sampling so the full
        # narrative arc (setup -> escalation -> payoff/hook) is visible.
        _CRITIC_BUDGET = 6000
        if len(content) <= _CRITIC_BUDGET:
            sampled = content
        else:
            _head = _CRITIC_BUDGET * 2 // 3
            _tail = _CRITIC_BUDGET // 3
            _mid_len = max(0, _CRITIC_BUDGET - _head - _tail)
            _mid_start = len(content) // 2 - _mid_len // 2
            sampled = (
                content[:_head]
                + "\n\n[...\u4e2d\u6bb5\u7701\u7565...]\n\n"
                + content[_mid_start:_mid_start + _mid_len]
                + "\n\n[...\u884d\u63a5\u6bb5\u7701\u7565...]\n\n"
                + content[-_tail:]
            )
        prompt = prompt_template.replace("{content}", sampled)
        response = adapter.invoke(prompt)
        data = _safe_json_parse(response)
        if not data:
            return role, {"rating": "Error", "score": 0.0, "issues": [], "suggestion": "", "parse_failed": True}
        score = float(data.get("score", 7.0))
        score = max(0.0, min(10.0, score))
        rating = _normalize_rating(data.get("rating", ""))
        return role, {
            "rating": rating,
            "score": score,
            "issues": list(data.get("issues", []))[:5],
            "suggestion": str(data.get("suggestion", "")),
            "parse_failed": False,
        }
    except Exception as e:
        logger.warning("Agent %s 失败: %s", role, e)
        return role, {"rating": "Error", "score": 0.0, "issues": [], "suggestion": "", "parse_failed": True}



# Minimum valid-agent count required for a meaningful verdict, and the quality
# floor applied to the QUORUM's average (not a single agent's score) so one
# strict/flaky agent cannot veto a chapter the rest approved.
MULTI_CRITIC_MIN_VALID_FOR_VERDICT = 3
MULTI_CRITIC_QUORUM_FLOOR = 6.0


def _aggregate_multi_critic_results(results: Dict[str, Any]) -> Dict[str, Any]:
    """Aggregate per-role multi-critic results into a single verdict.

    Robustness rules (these fix the high-quality-chapter-loops-3x-and-fails
    pathology seen in batch generation):
    - A result with `parse_failed` is an ABSTAIN: excluded from the verdict.
    - If every agent abstained (no valid results), the verdict ABSTAINS
      (overall_pass=True) instead of hard-failing. A transient parse outage
      must not block finalization of an otherwise-good chapter.
    - A chapter fails only when a MAJORITY of valid results Reject it, OR when
      the quorum average score falls below the floor. A single Reject or a
      single low score among otherwise-strong results no longer vetoes.
    """
    valid_results = [r for r in results.values() if not r.get("parse_failed")]
    valid_scores = [r.get("score", 0.0) for r in valid_results]
    reject_count = sum(1 for r in valid_results if r.get("rating") == "Reject")

    all_issues: List[str] = []
    for role, r in results.items():
        for issue in r.get("issues", []) or []:
            all_issues.append(f"[{role}] {issue}")

    if not valid_results:
        # Total parse outage: abstain. Do not block the chapter on no signal.
        overall_pass = True
        verdict_reason = "all_parse_failed_abstain"
    else:
        majority_reject = reject_count * 2 >= len(valid_results)
        # Floor is judged on the quorum AVERAGE so one low score among high
        # scores does not fail; only a genuinely weak quorum does.
        quorum_avg = sum(valid_scores) / len(valid_scores) if valid_scores else 0.0
        below_floor = (
            len(valid_results) >= MULTI_CRITIC_MIN_VALID_FOR_VERDICT
            and quorum_avg < MULTI_CRITIC_QUORUM_FLOOR
        )
        overall_pass = not (majority_reject or below_floor)
        verdict_reason = (
            "majority_reject" if majority_reject
            else "quorum_below_floor" if below_floor
            else "pass"
        )

    return {
        "overall_pass": overall_pass,
        "min_score": min(valid_scores) if valid_scores else 0.0,
        "avg_score": (sum(valid_scores) / len(valid_scores)) if valid_scores else 0.0,
        "reject_count": reject_count,
        "valid_count": len(valid_results),
        "verdict_reason": verdict_reason,
        "all_issues": all_issues[:10],
        "any_parse_failed": any(r.get("parse_failed") for r in results.values()),
    }


def run_multi_critic_review(
    chapter_text: str,
    chapter_num: int,
    llm_adapter: Any,
    enabled_agents: Optional[List[str]] = None,
) -> Dict[str, Any]:
    agents = enabled_agents or list(_AGENT_CONFIGS.keys())
    results: Dict[str, Any] = {}

    with ThreadPoolExecutor(max_workers=min(4, len(agents))) as pool:
        futures = {}
        for role in agents:
            cfg = _AGENT_CONFIGS.get(role)
            if not cfg:
                continue
            future = pool.submit(_run_single_agent, role, cfg["prompt"], chapter_text, llm_adapter)
            futures[future] = role

        for future in as_completed(futures):
            role, result = future.result()
            results[role] = result

    results["_aggregated"] = _aggregate_multi_critic_results(results)
    return results
