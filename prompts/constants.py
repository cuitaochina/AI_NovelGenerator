# prompts/constants.py
# -*- coding: utf-8 -*-
"""
常量配置模块 - 修为体系、战斗风格、反派风格等

重要说明（项目通用化）：
======================
``CULTIVATION_PROGRESS_MAP`` 和 ``VOLUME_MAPPING`` 的默认值特定于《五行混元诀》
项目（5 卷 / 400 章 / 练气→筑基→金丹→元婴→化神→渡劫→飞升）。

其他小说项目应在生成启动时通过 ``set_volume_mapping()`` 和
``set_cultivation_progress_map()`` 注入项目特定映射，或调用
``load_volume_mapping_from_file()`` / ``load_cultivation_mapping_from_file()``
从 JSON 文件加载。这两个 setter 会全局覆盖默认值，影响后续所有
``get_volume_info()`` 和 ``get_cultivation_constraint()`` 调用。

JSON 格式参见 ``load_volume_mapping_from_file`` / ``load_cultivation_mapping_from_file``
的 docstring。
"""

import json
import os
from typing import Any, Dict, Optional, Tuple

# ============== 结尾风格 ==============
ENDING_STYLES = [
    "悬念式结尾：在章节末尾抛出一个新的谜团、危机或未解之谜，引发读者强烈的好奇心。",
    "总结式结尾：对本章发生的事件进行简短的内心独白或情感升华，展现主角的成长或感悟。",
    "场景式结尾：以一个富有画面感、意境深远的场景描写作为结束，烘托氛围，留下余韵。",
    "对话式结尾：以一段意味深长的对话或一句掷地有声的台词结束，戛然而止，更有力度。",
    "反转式结尾：在最后时刻揭示一个意想不到的事实或反转，颠覆读者的预期。"
]

# ============== 战斗风格策略池 ==============
BATTLE_STYLE_POOL = [
    {
        "name": "正面硬刚",
        "description": "以力破巧，展现绝对实力碾压。特点：一招制敌、力量对比鲜明、观察者震惊反应。",
        "keywords": ["碾压", "秒杀", "一拳", "力量差距"],
        "writing_guide": "重点描写力量爆发瞬间、敌人的震惊表情、旁观者的哗然反应"
    },
    {
        "name": "以巧破力",
        "description": "利用敌人弱点，四两拨千斤。特点：观察→分析→精准打击、智取而非力取。",
        "keywords": ["弱点", "破绽", "巧妙", "精准"],
        "writing_guide": "重点描写主角的观察分析过程、找到破绽的顿悟瞬间、精准一击的描写"
    },
    {
        "name": "团队协作",
        "description": "多人配合作战，各展所长。特点：角色分工、配合默契、互相掩护。",
        "keywords": ["配合", "掩护", "分工", "协同"],
        "writing_guide": "重点描写队员之间的默契配合、各自能力的展现、团队羁绊的体现"
    },
    {
        "name": "环境利用",
        "description": "利用地形、天气等环境因素制胜。特点：环境描写丰富、战术灵活。",
        "keywords": ["地形", "陷阱", "环境", "借势"],
        "writing_guide": "重点描写环境细节、主角如何观察并利用环境、出其不意的战术效果"
    },
    {
        "name": "心理博弈",
        "description": "攻心为上，以气势、言语、计谋瓦解对手。特点：对话交锋、心理描写丰富。",
        "keywords": ["威慑", "试探", "心理", "气势"],
        "writing_guide": "重点描写双方的心理活动、言语交锋、气势对碰、心理防线的崩溃"
    }
]

# ============== 修为进度管理 ==============
# 根据400章规划，匹配5卷分卷结构
# ⚠️ 注意：此默认值特定于《五行混元诀》。其他项目应通过 set_cultivation_progress_map() 注入。
CULTIVATION_PROGRESS_MAP: Dict[Tuple[int, int], Tuple[str, str]] = {
    # 第一卷：系统觉醒篇 (1-80章) - 练气到筑基
    (1, 20): ("练气初期", "练气后期"),
    (21, 50): ("练气后期", "筑基初期"),
    (51, 80): ("筑基初期", "筑基中期"),

    # 第二卷：宗门争霸篇 (81-160章) - 筑基到金丹
    (81, 120): ("筑基中期", "筑基后期"),
    (121, 160): ("筑基圆满", "金丹初期"),

    # 第三卷：复仇之路篇 (161-240章) - 金丹到元婴
    (161, 200): ("金丹初期", "金丹中期"),
    (201, 240): ("金丹后期", "元婴初期"),

    # 第四卷：统一天下篇 (241-320章) - 元婴到化神
    (241, 280): ("元婴初期", "元婴中期"),
    (281, 320): ("元婴后期", "化神初期"),

    # 第五卷：飞升成仙篇 (321-400章) - 化神到渡劫飞升
    (321, 360): ("化神初期", "化神后期"),
    (361, 388): ("化神圆满", "渡劫期"),
    (389, 400): ("渡劫期", "飞升成仙"),
}

# Runtime override（None = 使用上方 CULTIVATION_PROGRESS_MAP 默认值）
_runtime_cultivation_progress_map: Optional[Dict[Tuple[int, int], Tuple[str, str]]] = None


def set_cultivation_progress_map(mapping: Optional[Dict[Tuple[int, int], Tuple[str, str]]]) -> None:
    """注入项目特定的修为进度映射（全局覆盖默认值）。

    Args:
        mapping: 形如 ``{(1, 20): ("练气初期", "练气后期"), ...}`` 的字典；
            传入 ``None`` 重置为默认值。

    Example:
        >>> set_cultivation_progress_map({
        ...     (1, 30): ("凡人", "炼气"),
        ...     (31, 100): ("炼气", "筑基"),
        ... })
        >>> get_cultivation_constraint(15)["current_realm"]
        '凡人'
    """
    global _runtime_cultivation_progress_map
    _runtime_cultivation_progress_map = mapping


def get_active_cultivation_progress_map() -> Dict[Tuple[int, int], Tuple[str, str]]:
    """返回当前生效的修为进度映射（runtime override 优先于默认）。"""
    if _runtime_cultivation_progress_map is not None:
        return _runtime_cultivation_progress_map
    return CULTIVATION_PROGRESS_MAP


def load_cultivation_mapping_from_file(path: str) -> bool:
    """从 JSON 文件加载修为进度映射并调用 ``set_cultivation_progress_map``。

    JSON 格式（键 "start-end"，值为 [current_realm, max_realm] 二元数组）::

        {
            "1-20": ["练气初期", "练气后期"],
            "21-50": ["练气后期", "筑基初期"]
        }

    Args:
        path: JSON 文件路径。

    Returns:
        ``True`` 加载成功；``False`` 文件不存在或解析失败（保留原映射，不抛异常）。
    """
    if not os.path.exists(path):
        return False
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        mapping: Dict[Tuple[int, int], Tuple[str, str]] = {}
        for key, value in raw.items():
            start_str, end_str = str(key).split("-", 1)
            mapping[(int(start_str), int(end_str))] = (str(value[0]), str(value[1]))
        set_cultivation_progress_map(mapping)
        return True
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return False


def get_cultivation_constraint(chapter_num: int) -> dict:
    """根据章节号返回修为约束。

    优先使用 runtime override（通过 ``set_cultivation_progress_map`` 或
    ``load_cultivation_mapping_from_file`` 设置）；否则使用默认的
    《五行混元诀》CULTIVATION_PROGRESS_MAP。
    """
    active_map = get_active_cultivation_progress_map()
    for (start, end), (current, max_realm) in active_map.items():
        if start <= chapter_num <= end:
            return {
                "current_realm": current,
                "max_realm": max_realm,
                "constraint_text": f"【修为锁定】主角当前境界应在【{current}】附近，本章最多可突破至【{max_realm}】，禁止跳级！"
            }
    return {"current_realm": "自由", "max_realm": "自由", "constraint_text": ""}

# ---- 项目特定境界体系自动提取（P0修复：防止硬编码练气/筑基污染其他项目）----

_runtime_realm_names: Optional[list[str]] = None


def set_realm_names(names: Optional[list[str]]) -> None:
    """设置项目特定的境界名称列表。"""
    global _runtime_realm_names
    _runtime_realm_names = list(names) if names else None


def get_realm_names() -> Optional[list[str]]:
    """返回当前生效的境界名称列表。"""
    return _runtime_realm_names


def extract_realms_from_architecture(arch_text: str) -> list[str]:
    """从架构文本自动提取境界名称。"""
    if not arch_text:
        return []

    import re as _re

    section_start = -1
    for marker_kw in ("通用九境", "修行体系", "境界体系", "境界划分", "修炼体系"):
        idx = arch_text.find(marker_kw)
        if idx >= 0:
            section_start = idx
            break

    if section_start < 0:
        return []

    # Search only within the realm definition section.
    # FIX-81: Removed bare "三轨" as a stop-keyword. It appears INSIDE realm
    # descriptions (e.g. realm #8 归真: "三轨主副关系完成归一"), which truncated
    # the section before the final realm (执笔) was reached, silently dropping
    # it. Keep only true section-boundary markers; "三轨九术" is retained because
    # it names the following subsection, not inline prose.
    section_end = len(arch_text)
    for stop_kw in ("跨境边界", "字段口径", "#### 4.1.1", "### 4.2", "### 4.3", "三轨九术"):
        stop_idx = arch_text.find(stop_kw, section_start + 50)
        if 0 <= stop_idx < section_end:
            section_end = stop_idx

    section_text = arch_text[section_start:section_end]

    pattern = r"(?:^|\n)\s*(\d+)[\.\u3001)]\s*([\u4e00-\u9fa5]{1,6})(?:[\uff08(])"
    matches = _re.findall(pattern, section_text)

    if len(matches) < 3:
        pattern2 = r"(?:^|\n)\s*(\d+)[\.\u3001)]\s*([\u4e00-\u9fa5]{1,6})\s*(?:\n|$)"
        matches = _re.findall(pattern2, section_text)

    # Only accept sequentially numbered items (1,2,3,...)
    realms: list[str] = []
    expected = 1
    for num_str, name in matches:
        try:
            num = int(num_str)
        except ValueError:
            continue
        if num == expected:
            name = name.strip()
            if len(name) <= 6:
                realms.append(name)
                expected += 1
        elif num == 1 and expected > 2:
            break

    return realms


def auto_load_cultivation_from_architecture(
    arch_text: str,
    total_chapters: int = 1500,
) -> bool:
    """从架构文本自动提取境界体系，构建 cultivation_progress_map 并注入。

    解决“默认硬编码练气/筑基体系污染其他项目”的根本问题。

    Returns:
        ``True`` 成功提取并注入；``False`` 提取失败（保留原映射）。
    """
    realms = extract_realms_from_architecture(arch_text)
    if len(realms) < 2:
        return False

    set_realm_names(realms)

    num_realms = len(realms)
    chapters_per_realm = max(1, total_chapters // num_realms)

    mapping: Dict[Tuple[int, int], Tuple[str, str]] = {}
    for i in range(num_realms):
        start = i * chapters_per_realm + 1
        end = (i + 1) * chapters_per_realm if i < num_realms - 1 else total_chapters
        mapping[(start, end)] = (f"{realms[i]}初段", f"{realms[i]}圆满")

    set_cultivation_progress_map(mapping)
    return True


# ============== 反派对话风格 ==============
VILLAIN_DIALOGUE_STYLES = {
    "阴阳怪气": {
        "description": "语带讽刺，表面客气实则尖酸",
        "example_patterns": ["哟，这不是...吗？", "真是令人...意外啊"],
        "prompt_guide": "反派说话时语带嘲讽，表面客气实则尖酸刻薄"
    },
    "粗犷直接": {
        "description": "直来直去，语言粗犷，充满暴力威胁",
        "example_patterns": ["给我滚！", "找死！"],
        "prompt_guide": "反派说话直来直去，语言粗犷有力"
    },
    "心机深沉": {
        "description": "话中有话，城府极深",
        "example_patterns": ["不知...是否有兴趣？", "我倒有一个提议..."],
        "prompt_guide": "反派说话话中有话，城府极深"
    },
    "狂傲自大": {
        "description": "目中无人，极度自信",
        "example_patterns": ["区区蝼蚁...", "你也配？"],
        "prompt_guide": "反派说话目中无人，极度自信傲慢"
    }
}

# ============== 分卷结构映射 ==============
# 根据 Novel_architecture.txt 定义，用于生成时动态校正
# ⚠️ 注意：此默认值特定于《五行混元诀》（5 卷 / 400 章）。其他项目应通过
#    ``set_volume_mapping()`` 或 ``load_volume_mapping_from_file()`` 注入项目特定映射。
VOLUME_MAPPING: Dict[Tuple[int, int], Dict[str, Any]] = {
    (1, 80): {
        "volume": "第一卷",
        "name": "系统觉醒篇",
        "subacts": {
            (1, 27): "子幕1：觉醒触发",
            (28, 67): "子幕2：初试锋芒",
            (68, 80): "子幕3：声名鹊起"
        }
    },
    (81, 160): {
        "volume": "第二卷",
        "name": "宗门争霸篇",
        "subacts": {
            (81, 107): "子幕1：暗流涌动",
            (108, 147): "子幕2：群雄逐鹿",
            (148, 160): "子幕3：霸业初成"
        }
    },
    (161, 240): {
        "volume": "第三卷",
        "name": "复仇之路篇",
        "subacts": {
            (161, 187): "子幕1：真相初现",
            (188, 227): "子幕2：血海深仇",
            (228, 240): "子幕3：尘埃落定"
        }
    },
    (241, 320): {
        "volume": "第四卷",
        "name": "统一天下篇",
        "subacts": {
            (241, 267): "子幕1：势力雏形",
            (268, 307): "子幕2：纵横捭阖",
            (308, 320): "子幕3：天下归心"
        }
    },
    (321, 400): {
        "volume": "第五卷",
        "name": "飞升成仙篇",
        "subacts": {
            (321, 347): "子幕1：天劫将至",
            (348, 387): "子幕2：灭世浩劫",
            (388, 400): "子幕3：飞升仙界"
        }
    }
}

# Runtime override（None = 使用上方 VOLUME_MAPPING 默认值）
_runtime_volume_mapping: Optional[Dict[Tuple[int, int], Dict[str, Any]]] = None


def set_volume_mapping(mapping: Optional[Dict[Tuple[int, int], Dict[str, Any]]]) -> None:
    """注入项目特定的分卷映射（全局覆盖默认值）。

    Args:
        mapping: 形如::

            {
                (1, 80): {
                    "volume": "第一卷",
                    "name": "觉醒篇",
                    "subacts": {(1, 27): "子幕1：开端", ...}
                },
                ...
            }

        的字典；传入 ``None`` 重置为默认值。
    """
    global _runtime_volume_mapping
    _runtime_volume_mapping = mapping


def get_active_volume_mapping() -> Dict[Tuple[int, int], Dict[str, Any]]:
    """返回当前生效的分卷映射（runtime override 优先于默认）。"""
    if _runtime_volume_mapping is not None:
        return _runtime_volume_mapping
    return VOLUME_MAPPING


def load_volume_mapping_from_file(path: str) -> bool:
    """从 JSON 文件加载分卷映射并调用 ``set_volume_mapping``。

    JSON 格式（键 "start-end"，值为含 volume/name/subacts 的对象）::

        {
            "1-80": {
                "volume": "第一卷",
                "name": "觉醒篇",
                "subacts": {
                    "1-27": "子幕1：开端",
                    "28-80": "子幕2：成长"
                }
            }
        }

    Args:
        path: JSON 文件路径。

    Returns:
        ``True`` 加载成功；``False`` 文件不存在或解析失败（保留原映射，不抛异常）。
    """
    if not os.path.exists(path):
        return False
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        mapping: Dict[Tuple[int, int], Dict[str, Any]] = {}
        for key, value in raw.items():
            start_str, end_str = str(key).split("-", 1)
            range_key = (int(start_str), int(end_str))
            subacts_raw = value.get("subacts", {}) or {}
            subacts: Dict[Tuple[int, int], str] = {}
            for sub_key, sub_name in subacts_raw.items():
                sub_start, sub_end = str(sub_key).split("-", 1)
                subacts[(int(sub_start), int(sub_end))] = str(sub_name)
            mapping[range_key] = {
                "volume": str(value.get("volume", "")),
                "name": str(value.get("name", "")),
                "subacts": subacts,
            }
        set_volume_mapping(mapping)
        return True
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        return False


def get_volume_info(chapter_num: int) -> dict:
    """
    根据章节号获取正确的分卷信息

    优先使用 runtime override（通过 ``set_volume_mapping`` 或
    ``load_volume_mapping_from_file`` 设置）；否则使用默认的
    《五行混元诀》VOLUME_MAPPING。

    Args:
        chapter_num: 章节号

    Returns:
        包含 volume, name, subact, full_position, position_text 的字典
    """
    active_map = get_active_volume_mapping()
    for (start, end), info in active_map.items():
        if start <= chapter_num <= end:
            # 获取子幕信息
            subact = "未知子幕"
            for (sub_start, sub_end), subact_name in info["subacts"].items():
                if sub_start <= chapter_num <= sub_end:
                    subact = subact_name
                    break

            return {
                "volume": info["volume"],
                "name": info["name"],
                "subact": subact,
                "full_position": f"{info['volume']}：{info['name']} - {subact}",
                "position_text": f"【分卷定位】当前第{chapter_num}章属于{info['volume']}·{info['name']}的{subact}阶段"
            }

    # 超出已配置范围（不再硬编码"第五卷+"，改为通用提示）
    return {
        "volume": "未配置",
        "name": "续章",
        "subact": "扩展内容",
        "full_position": "续章 - 扩展内容",
        "position_text": f"【分卷定位】第{chapter_num}章已超出已配置的卷章范围（如需配置请调用 set_volume_mapping）"
    }
