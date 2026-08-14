# -*- coding: utf-8 -*-
"""
叙事纯净度验证器 (HARD GATE)
检查旁白中：数据流词汇 + 百分比数值 + 乱码/无意义文本

三层检测：
1. 科技/数据流词汇（正则匹配已知违禁词）
2. 百分比/精确数值（修仙文应用模糊表述）
3. 乱码检测（jieba分词 — 连续单字token过多则判定为乱码）
"""

import logging
import re
from typing import Any, Dict, List

logger = logging.getLogger(__name__)

_jieba_available = False
try:
    import jieba
    _jieba_available = True
except ImportError:
    pass

_BANNED_PATTERNS: List[tuple[str, str]] = [
    (r"\d+\.?\d*\s*%", "百分比数值"),
    (r"系统提示", "旁白系统提示"),
    (r"系统警告", "旁白系统警告"),
    (r"系统备注", "旁白系统备注"),
    (r"系统评级", "旁白系统评级"),
    (r"系统资源", "旁白系统资源"),
    (r"天书系统(?!的|残页|虚影|投影)", "旁白天书系统"),
    (r"运转效率", "旁白运转效率"),
    (r"效率[下降降低提升升高]+(至|到)?\d+", "效率数值变化"),
    (r"灵力运转速度降低\d+", "灵力数值化"),
    (r"灵力浓度.*?以.*?速度(下降|降低|减少)", "灵力浓度数值化"),
    (r"(压制|封禁).*?效率[：:]?\s*\d+\.?\d*\s*%", "压制效率百分比"),
    (r"灵力运转效率[：:]?\s*\d+\.?\d*\s*%", "灵力效率百分比"),
    (r"灵力(压制)?效率[：:]?\s*\d+", "灵力效率数值"),
    (r"趋避反应", "伪科学术语"),
    (r"参数值?", "旁白参数"),
    (r"模块化", "旁白模块化"),
    (r"数据库", "旁白数据库"),
    (r"服务器", "旁白服务器"),
    (r"带宽", "旁白带宽"),
    (r"下载", "旁白下载"),
    (r"生命值\d+", "生命值数值"),
    (r"灵气值\d+", "灵气值数值"),
    (r"共鸣度\d+", "共鸣度数值"),
    # FIX-72/FIX-85: HUD/cyberpunk system-interface vocabulary.
    # FIX-85 removed cultivation-ambiguous terms (共振源/应答模式/持续回响模式/
    # 活跃度/置信度/变量) that mirrored the FIX-83/84 false-positive class:
    # they are legitimate xianxia narrative words, not system contamination.
    # FIX-94: Removed '目标方位' and '距您约' — these are classical-vocabulary
    # terms (military bearing / polite distance estimate) legitimately used in
    # diegetic system panels that employ classical units (丈/息/时辰/阶). They
    # are NOT game-like HUD vocabulary.
    # FIX-96: Add the genuinely modern game-UI terms that had no rules before.
    # These are unambiguous modern game/software vocabulary with no legitimate
    # classical usage — they must always be caught.
    (r"进度条", "游戏界面词汇"),
    (r"加载中", "游戏界面词汇"),
    (r"数据流", "数据流词汇"),
    (r"检测到", "游戏播报词汇"),
    (r"系统启动", "游戏播报词汇"),
    (r"正在加载", "游戏界面词汇"),
    # FIX-131: HUD label terms found in production chapters (CH4/CH11).
    # These form diegetic system panels but use modern UI vocabulary.
    (r"宿主状态", "系统面板HUD词汇"),
    (r"感知半径", "系统面板HUD词汇"),
    (r"灵韵负荷", "系统面板HUD词汇"),
    (r"危险评估", "系统面板HUD词汇"),
    (r"任务追踪", "系统面板HUD词汇"),
    # FIX-131: residual sci/tech terms found across CH10/15-17/19/20.
    (r"残石脉冲", "伪科技复合词"),
    # FIX-RPG-PANEL-2: ch28-style hard RPG panels. The LLM emits full-panel
    # blocks using alternate system names (残石禁统) plus 叮—— sound effects
    # and RPG data rows. These are unambiguous game-UI elements with no
    # legitimate classical usage.
    (r"叮[—–-]+", "面板音效"),
    (r"残石禁统", "面板系统名"),
    (r"[\u4e00-\u9fff]{1,8}禁统[·•・：:—–-]", "面板模组标题"),
    (r"物种名称\s*[：:]", "面板数据行"),
    (r"弱点\s*[：:][^\n]{2,40}", "面板弱点数据"),
    (r"残石共鸣需求\s*[：:]", "面板共鸣数据"),
    (r"代价预估\s*[：:]?", "面板代价数据"),
    (r"战斗记录\s*[：:]?", "面板战斗记录"),
    (r"深层辨识\s*[（(]", "面板辨识模组"),
    (r"深层共振\s*[：:]", "面板共振模组"),
    (r"远程感知\s*[：:]", "面板感知模组"),
    (r"渊源扫描\s*[：:]", "面板扫描模组"),
    (r"气脉共鸣\s*[：:]", "面板气脉模组"),
    (r"环境感知\s*[：:]", "面板环境模组"),
    (r"危险预警\s*[：:]?", "面板预警模组"),
    (r"溯源模组", "面板溯源模组"),
    (r"[\u4e00-\u9fff]{2,8}模组(?:自动)?激活", "面板模组激活"),
    # FIX-PROSE-SYSTEM: prose-level system-as-detection-tool for non-protagonist
    # characters. The LLM generates narrative-level "系统在她...震/系统给出核验
    # 方向/系统会替她完成交叉核验" when blueprints say "无新增机制". The sanitizer
    # strips panel UI tokens but cannot remove prose-level system references
    # without destroying the sentence. These patterns detect them so they flow
    # into rewrite feedback as concrete line-level targets.
    # Negative lookbehind excludes protagonist system names (命轨/天书/残石/残篇/
    # 残碑) which use the same detection verbs but belong to the protagonist.
    (r"(?<!命轨)(?<!天书)(?<!残石)(?<!残篇)(?<!残碑)系统给出", "非主角系统分析输出"),
    (r"(?<!命轨)(?<!天书)(?<!残石)(?<!残篇)(?<!残碑)系统确认", "非主角系统判定"),
    (r"(?<!命轨)(?<!天书)(?<!残石)(?<!残篇)(?<!残碑)系统会替", "系统代劳"),
    (r"(?<!命轨)(?<!天书)(?<!残石)(?<!残篇)(?<!残碑)系统在.{0,8}(?:震|震动|震颤|记录|给出|念出|触碰|放下|确认)", "非主角系统反馈"),
    (r"(?<!命轨)(?<!天书)(?<!残石)(?<!残篇)(?<!残碑)系统(?:已经|就在|再次)?.{0,12}(?:预扫描|预判)", "非主角系统预扫描"),
    (r"(?<!命轨)(?<!天书)(?<!残石)(?<!残篇)(?<!残碑)系统(?:已经|就在|再次)?.{0,8}(?:捕捉|扫描).{0,4}(?:信息|数据|异常|水印|密度|波动|痕迹|特征|细节)", "非主角系统扫描特定目标"),
    (r"[二三]阶系统", "系统等级化"),
    (r"(?<!命轨)(?<!天书)(?<!残石)(?<!残篇)(?<!残碑)系统在.{0,8}感知域", "系统感知域"),
    (r"(?<!命轨)(?<!天书)(?<!残石)(?<!残篇)(?<!残碑)系统把.{0,8}(?:速度|判断)", "系统增强代劳"),
    # --- narrative_purity_modern_mgmt_terms : 136.4 modern management/business/game-mechanic vocab ---
    # These are NOT HUD/data-flow terms (covered above); they are modern
    # 管理/商业/司法/游戏机制 words that leak into classical-style prose and
    # have plausible classical replacements per architecture 136.4.
    (r"\bKPI\b", "现代考核词KPI"),
    (r"外挂", "现代游戏词外挂"),
    (r"爆点", "现代游戏词爆点"),
    (r"爽点", "现代游戏词爽点"),
    (r"脚本", "现代软件词脚本"),
    (r"后门", "现代软件词后门"),
    (r"直播", "现代媒介词直播"),
    (r"净收益", "现代财务词净收益"),
    (r"投资", "现代商业词投资"),
    (r"案例", "现代司法词案例"),
    (r"模型", "现代科技词模型"),
    (r"复核", "现代司法词复核"),
    # Round-17: modern financial/gambling vocab (136.4) -- backstop for
    # terms the clean step may miss or leave as residual.
    (r"收账", "现代财务词收账"),
    (r"抵押品", "现代财务词抵押品"),
    (r"清偿", "现代财务词清偿"),
]

_PANEL_PAIRS: List[tuple[str, str]] = [
    (r"【", r"】"),
    (r"\[系统\]", r"\[/系统\]"),
]

_COMMON_CHARS = set(
    "的了是在有不这中他上为和就也都要说我去到个会着没看好"
    "自己那如过被把给以可下后人年生时事想样用她也里天"
    "大心面手头眼身到出来进去看听说想动站坐走跑打把被"
    "让使由向往从向朝着跟与及或并但是然而虽然如果因为"
    "所以不过而且然并且还也又都就只才已曾经将要正将"
    "我的你是他她它们这那个些么什如何为里外地间"
)


def _strip_panels(text: str) -> str:
    result = text
    for open_pat, close_pat in _PANEL_PAIRS:
        pattern = open_pat + r"[^" + close_pat + r"]*" + close_pat
        result = re.sub(pattern, "", result, flags=re.DOTALL)
    return result


def _get_context(text: str, start: int, end: int, window: int = 30) -> str:
    s = max(0, start - window)
    e = min(len(text), end + window)
    snippet = text[s:e].replace("\n", " ").strip()
    if s > 0:
        snippet = "..." + snippet
    if e < len(text):
        snippet = snippet + "..."
    return snippet


def _detect_gibberish(text: str) -> List[tuple[str, int, int]]:
    """检测无意义汉字组合。

    使用jieba分词：连续15个以上单字token（无法组成有效词）判定为乱码。
    jieba不可用时降级为字符多样性检测。
    """
    if _jieba_available:
        return _detect_gibberish_jieba(text)
    return _detect_gibberish_entropy(text)


def _detect_gibberish_jieba(text: str) -> List[tuple[str, int, int]]:
    spans: List[tuple[str, int, int]] = []
    tokens = list(jieba.tokenize(text))
    consecutive_single = 0
    run_start_idx = -1

    for i, (word, start, end) in enumerate(tokens):
        is_cjk_single = len(word) == 1 and "\u4e00" <= word <= "\u9fff"
        if is_cjk_single:
            if consecutive_single == 0:
                run_start_idx = i
            consecutive_single += 1
        else:
            if consecutive_single >= 15:
                rp = tokens[run_start_idx][1]
                ep = tokens[i - 1][2]
                snippet = text[rp:ep]
                if len(snippet) <= 60:
                    spans.append((snippet[:40], rp, ep))
            consecutive_single = 0

    if consecutive_single >= 15 and run_start_idx >= 0:
        rp = tokens[run_start_idx][1]
        ep = tokens[-1][2]
        snippet = text[rp:ep]
        if len(snippet) <= 60:
            spans.append((snippet[:40], rp, ep))

    return spans


def _detect_gibberish_entropy(text: str) -> List[tuple[str, int, int]]:
    """降级检测：无jieba时，仅捕捉整段编码乱码（mojibake）。

    FIX-73: 原实现（window=12, unique>=11, 无常用字）在合法文学中文上
    产生海量误报（13章约3000处），把正常描写句误判为乱码，向质量闭环
    注入虚假重写反馈。校准证明：高唯一性的文学中文与mojibake在字符
    统计上无法区分（潮汐起落盈亏消涨 vs 鍙欎簨绾噣搴），唯一可靠信号
    是词典分词（jieba）。

    本回退检测器仅作为"整段编码损坏"的兜底网，采用极保守阈值：
      - window=32（足够长，正常句必然含常用字/重复字）
      - 100%唯一（完全无重复字符）
      - 零常用字（连一个的/了/在/不/他/她…都没有）
    三者同时满足才判为乱码。校准：20章误报从~3000降至3（均为本就违规
    的HUD显示文本），整段mojibake仍可靠捕捉。短片段mojibake（<32字）
    本检测器不覆盖，依赖jieba词典路径或_BANNED_PATTERNS。

    正确的首选路径是 jieba 词典分词（见 _detect_gibberish_jieba）。
    """
    spans: List[tuple[str, int, int]] = []
    cjk = [(i, ch) for i, ch in enumerate(text) if "\u4e00" <= ch <= "\u9fff"]
    window = 32
    i = 0
    while i <= len(cjk) - window:
        chars = [c for _, c in cjk[i : i + window]]
        unique = len(set(chars))
        if unique == window:  # 100% unique, no repeats at all
            common = sum(1 for c in chars if c in _COMMON_CHARS)
            if common == 0:  # zero common chars -> very likely mojibake
                rp = cjk[i][0]
                ep = cjk[i + window - 1][0] + 1
                snippet = text[rp:ep]
                if len(snippet) <= 80:
                    spans.append((snippet[:40], rp, ep))
                i += window
                continue
        i += 1
    return spans


def validate_narrative_purity(chapter_text: str) -> Dict[str, Any]:
    violations: List[str] = []
    contexts: List[str] = []

    narrative = _strip_panels(chapter_text)

    for pattern, label in _BANNED_PATTERNS:
        for match in re.finditer(pattern, narrative):
            violations.append(f"{label}: '{match.group()}'")
            contexts.append(_get_context(narrative, match.start(), match.end()))

    for snippet, start, end in _detect_gibberish(narrative):
        violations.append(f"乱码文本: '{snippet[:30]}'")
        contexts.append(_get_context(narrative, start, end))

    passed = len(violations) == 0
    if not passed:
        logger.warning(
            "叙事纯净度检查未通过：发现 %d 处违规（前5：%s）",
            len(violations),
            "; ".join(violations[:5]),
        )

    return {
        "violations": violations,
        "contexts": contexts,
        "passed": passed,
        "total": len(violations),
    }
