# prompts/constraints.py
# -*- coding: utf-8 -*-
"""
公共约束模块 - 只定义一次，所有prompt引用
"""

# ============== 格式约束 ==============
FORMAT_CONSTRAINTS = """
【正文输出契约】
1. 只输出可直接保存的章节标题与完整正文，不输出分析、计划、自检、说明或致歉。
2. 第一行固定为“第X章 标题名”，第二行起为连续正文。
3. 禁止Markdown、代码块、项目符号、分节小标题和作者注释。
4. 禁止遗留模板占位符、JSON字段、提示词标签、“本章完/待续”等附加文本。
"""

# ============== 字数约束模板 ==============
WORD_COUNT_TEMPLATE = """
【字数区间】
- 目标为{word_number}字，合格区间为目标的90%-120%。
- 偏短时只补充能推进冲突、关系、信息、决策或后果的内容。
- 偏长时删除重复事实、无效寒暄、同义心理活动和装饰性描写。
- 禁止为凑字数复述前情或重复解释设定。
"""

# ============== 语言纯度约束 ==============
LANGUAGE_PURITY = """
【语言规范】
1. 严格使用纯中文写作：所有内容必须使用中文表达，禁止中英文混用
2. 专有名词除外：品牌名、人名、地名等专有名词可保持原文
3. 零容忍省略：绝对禁止使用任何形式的省略表达

❌ 禁止：
- "他 suddenly 站了起来" → ✅ "他突然站了起来"
- "由于篇幅限制，此处省略..." → ✅ 完整写出

🔄 常见替换：
suddenly→突然 | quickly→迅速 | slowly→缓缓 | carefully→仔细
"""

# ============== 反重复约束 ==============
ANTI_REPETITION = """
【反重复约束】
1. 已展示过的奖励清单、属性面板、功法说明、觉醒宣言和地点全景，后续只保留本章需要的变化与后果。
2. 同一事实不得由旁白、心理和对话连续重复；保留信息最强的一次表达。
3. 重返旧场景时只写发生变化或影响人物行动的细节，不复制首次描写。
4. 回顾前情最多用完成当前判断所需的最短信息，并立即进入新行动。
5. 每个主要场景必须新增至少一项：信息、阻力、关系、资源、选择、风险或代价。
"""

# ============== 组合函数 ==============
def get_common_constraints(word_number: int = 3500) -> str:
    """获取组合后的公共约束"""
    return (
        FORMAT_CONSTRAINTS + 
        WORD_COUNT_TEMPLATE.format(word_number=word_number) + 
        LANGUAGE_PURITY
    )

def get_chapter_constraints(word_number: int = 3500, include_anti_repetition: bool = False) -> str:
    """获取章节生成约束"""
    constraints = get_common_constraints(word_number)
    if include_anti_repetition:
        constraints += ANTI_REPETITION
    return constraints
