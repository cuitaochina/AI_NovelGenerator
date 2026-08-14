# prompt_definitions.py
# -*- coding: utf-8 -*-
"""
统一提示词定义（Phase-2 精简版）

设计目标：
1. 章节/摘要/雪花/角色状态等核心提示词统一来自 prompts/（单一真相源）。
2. 保留运行中仍在使用的“专用提示词”（蓝图批量生成、角色导入、风格增强）。
3. 保留历史兼容别名，避免脚本与旧调用崩溃。
"""

from __future__ import annotations

import prompts as _canonical_prompts
from collections.abc import Callable
from importlib import import_module


# ============================================================================
# 语言纯度辅助（兼容）
# ============================================================================
def _resolve_language_purity() -> tuple[Callable[[str], str], bool]:
    try:
        module = import_module("language_purity_prompt")
        func: Callable[[str], str] = module.add_language_purity_constraints
        if callable(func):
            return func, True
    except Exception:
        pass

    def fallback(prompt: str) -> str:
        return prompt + "\n\n🚨 语言要求：严格使用纯中文写作，禁止中英文混用（专有名词除外）。"

    return fallback, False


add_language_purity_constraints, LANGUAGE_PURITY_AVAILABLE = _resolve_language_purity()


# ============================================================================
# 来自 prompts/ 的核心运行时提示词与配置（单一真相源）
# ============================================================================
FORMAT_CONSTRAINTS = _canonical_prompts.FORMAT_CONSTRAINTS
WORD_COUNT_TEMPLATE = _canonical_prompts.WORD_COUNT_TEMPLATE
LANGUAGE_PURITY = _canonical_prompts.LANGUAGE_PURITY
ANTI_REPETITION = _canonical_prompts.ANTI_REPETITION
get_common_constraints = _canonical_prompts.get_common_constraints
get_chapter_constraints = _canonical_prompts.get_chapter_constraints

ENDING_STYLES = _canonical_prompts.ENDING_STYLES
BATTLE_STYLE_POOL = _canonical_prompts.BATTLE_STYLE_POOL
CULTIVATION_PROGRESS_MAP = _canonical_prompts.CULTIVATION_PROGRESS_MAP
get_cultivation_constraint = _canonical_prompts.get_cultivation_constraint
VILLAIN_DIALOGUE_STYLES = _canonical_prompts.VILLAIN_DIALOGUE_STYLES
VOLUME_MAPPING = _canonical_prompts.VOLUME_MAPPING
get_volume_info = _canonical_prompts.get_volume_info
set_cultivation_progress_map = _canonical_prompts.set_cultivation_progress_map
set_volume_mapping = _canonical_prompts.set_volume_mapping
get_active_cultivation_progress_map = _canonical_prompts.get_active_cultivation_progress_map
get_active_volume_mapping = _canonical_prompts.get_active_volume_mapping
load_cultivation_mapping_from_file = _canonical_prompts.load_cultivation_mapping_from_file
auto_load_cultivation_from_architecture = _canonical_prompts.auto_load_cultivation_from_architecture
extract_realms_from_architecture = _canonical_prompts.extract_realms_from_architecture
set_realm_names = _canonical_prompts.set_realm_names
get_realm_names = _canonical_prompts.get_realm_names
load_volume_mapping_from_file = _canonical_prompts.load_volume_mapping_from_file

first_chapter_draft_prompt = _canonical_prompts.first_chapter_draft_prompt
next_chapter_draft_prompt = _canonical_prompts.next_chapter_draft_prompt
summarize_recent_chapters_prompt = _canonical_prompts.summarize_recent_chapters_prompt
knowledge_search_prompt = _canonical_prompts.knowledge_search_prompt
knowledge_filter_prompt = _canonical_prompts.knowledge_filter_prompt
summary_prompt = _canonical_prompts.summary_prompt

core_seed_prompt = _canonical_prompts.core_seed_prompt
character_dynamics_prompt = _canonical_prompts.character_dynamics_prompt
world_building_prompt = _canonical_prompts.world_building_prompt
plot_architecture_prompt = _canonical_prompts.plot_architecture_prompt

create_character_state_prompt = _canonical_prompts.create_character_state_prompt
update_character_state_prompt = _canonical_prompts.update_character_state_prompt

SCORING_PROMPT = _canonical_prompts.SCORING_PROMPT
IMPROVEMENT_PROMPT = _canonical_prompts.IMPROVEMENT_PROMPT
QUALITY_CONFIG = _canonical_prompts.QUALITY_CONFIG
HOOK_SYSTEM = _canonical_prompts.HOOK_SYSTEM
PACING_FORMULA = _canonical_prompts.PACING_FORMULA
get_rhythm_position = _canonical_prompts.get_rhythm_position


# ============================================================================
# 章节风格增强模块（chapter.py / quality_loop_controller.py 运行依赖）
# ============================================================================
COT_INSTRUCTIONS = """
【场景规划原则】
在内部规划时先确定：开场硬状态、本章必须事件、关键选择、失败后果和结尾状态；不要输出思考过程。
场景按“目标 → 阻力 → 行动 → 结果”连接，后一场景必须由前一结果触发。
约束冲突时依次服从：已完成正文事实 > 核心设定与持续代价 > 本章蓝图硬锚点 > 风格偏好。
既有设定一致性：人物状态、能力代价、关系立场、世界规则和资源归属在无明确事件改变前必须保持不变。
"""

SUBTEXT_GUIDE = """【对话与潜台词·升维指南】

**核心原则：每一句对话必须至少完成推进事件、暴露立场、制造信息差或改变关系中的一项。**

**潜台词构建法**：
- 双方目标不一致是潜台词的土壤。一方想套信息，一方想藏底牌。
- 潜台词不等于隐晦——读者应该能感觉到"话里有话"，但角色可以装作没听出来。

**技法示例**：
- 答非所问：A问"你从哪里来"，B答"今天的月色不错"。B在回避，也在暗示自己有秘密。
- 条件交换：表面是合作提议，实际是威胁——"我可以帮你，但你需要先给我一个信任的理由"。
- 动作泄密：对话中穿插无意识动作——手指收紧、目光偏移、呼吸节奏改变——暴露真实态度。
- 沉默的力量：在关键时刻让角色选择不说话，比任何对白都更有压迫感。

**禁用模式**：
- 禁止角色自说自话、各讲各的（除非刻意表现鸡同鸭讲）。
- 禁止对话只是复述旁白已知信息（对话必须提供新信息或新视角）。
- 禁止"你..."、"这..."式的故弄玄虚（真正的潜台词靠内容而非省略号）。
"""

LITERARY_STYLE_GUIDE = """【叙事表达·升维指南】

**核心原则：清晰优先于华丽，但S级文笔要求两者兼备。**

**通感与感官层次**：
- 同一场景至少调动3种以上感官（视觉+听觉+触觉/嗅觉/味觉）。
- 差：他感到很痛。
- 好：断裂的肋骨在夹板下研磨，每一次呼吸都像有人拿锈钉往骨缝里钉。
- 差：空气很难闻。
- 好：腐甜气息粘在舌根上，像陈年浓墨打翻后沉淀了百年的浊味。

**句式节奏控制**：
- 动作/危机段落：短句（3-10字），断句密集，制造窒息感。
- 情感/氛围段落：长句铺陈，意象层叠，制造沉浸感。
- 悬念转折处：先长后短——一个长句铺陈常态，紧接一个短句打破它。

**展示而非讲述（Show Don't Tell）**：
- 差：他非常紧张。
- 好：他的拇指无意识地搓着食指第二关节，这个动作他只在等待猎物入套时才会做。
- 差：她很高冷。
- 好：她没有问"你为什么在这里"——她把这个问题和搜身的权力一起，留给了另一个部门。

**白描与留白**：
- 高手不解释情绪，只写动作和环境，让读者自己体会。
- 差：他内心十分悲伤。
- 好：他将灰烬扫进砚台，与残墨混在一起，看不出痕迹。

**禁用表达清单**：
- 禁止：突然、猛然、忽然（用具体动作替代）
- 禁止：不禁、忍不住（直接写动作）
- 禁止：心想、暗想（用动作或对话呈现思考）
- 禁止：十分、非常、极其（用具体的程度描写替代）
"""

CULTURAL_DEPTH_GUIDE = """
【世界观语言一致性】
旁白和人物对白应使用符合项目时代、地域、职业与文化背景的词汇；不是所有项目都默认仙侠语体。
现代、技术或系统术语只有在设定允许时出现；否则转换为世界内角色能够理解的感知和概念。
文化质感来自制度、习俗、资源、身份礼法和人物选择的具体影响，不靠生僻词堆砌。
"""

TWO_TRACK_NARRATIVE_RULE = """
【内外轨叙事】
内轨：仅用于角色认知、推断或设定允许的系统反馈；角色推断不得被旁白自动认证为客观事实。
外轨：只呈现世界中可观察的行动、对白、环境与后果，语言服从项目世界观。
内外轨共享同一事实账本：人物位置、伤势、资源、关系、能力限制和代价不得因轨道切换而重置。

【系统面板语言约束（硬约束）】
即使在内轨（主角内心、系统面板）中，也绝对禁止使用以下表述方式：
- 禁止：生命值、百分比、进度条、等级、经验值、属性值、评分、评级等RPG/游戏化数值
- 禁止：载体、变量、模块、编码、样本、算法、协议、缓存、指令集等科技/编程词汇
- 禁止：时间轴、空间轴、断层网络、切面、数据流、微观粗糙度、阈值、频率、反馈、核心驱动、匹配成功率、行为模式分析等现代物理/计算/材料学词汇
- 禁止：原始档、版本一致、协查等现代档案管理术语（改为"母本""吻合无差""会同勘验"）
- 禁止：物理撕裂、粗糙度、颗粒度等工业/材料术语（改为"蛮力撕扯""滞涩""细微凹凸"）
- 禁止：检测到、加载中、正在扫描、初始化、系统启动等流程播报语言
正确写法：用体感、意象和仙侠语境传达系统反馈。例如：
  - "生命值百分之四" -> "生机仅余一缕游丝"
  - "载体评估中" -> "残碑探查此身根骨"
  - "综合战力评估：无可评估" -> "此身废脉，不堪一战"
  - "信息交叉验证" -> "将各方情报于心中反复推演"
  - "样本量不足" -> "所见太少，尚不足以断定"
系统反馈应以结果为导向，用古风化意象传达，不依赖游戏化界面或数据报表。
"""


# ============================================================================
# 蓝图模板（7节标准）
# ============================================================================
BLUEPRINT_FORMAT_V3 = """\
第{chapter_number}章 - [章节标题]

## 1. 基础元信息
章节序号：第{chapter_number}章
章节标题：[指向关键事件/选择/意象的标题]
定位：[卷/幕/阶段]
本章功能：[使用推进、揭示、迫使、兑现、恶化、转折等动词描述]
字数区间：[目标字数的90%-120%]
出场角色：[姓名 + 本章目标]

## 2. 冲突与执行目标
开场状态：[地点/时间/人物状态/上一章遗留后果]
必须发生的事件：[正文不可省略的具体事件]
核心冲突：[双方目标 + 阻力 + 风险]
关键选择：[谁在什么压力下做出什么选择]
失败后果：[目标失败或行动受阻时立即产生的代价]

## 3. 场景链
场景1：[目标 -> 阻力 -> 行动 -> 结果]
场景2：[由场景1结果触发 -> 新行动 -> 新变化]
高潮场景：[关键反制/决定/兑现]
转场依据：[时间、地点或目标变化的因果]

## 4. 伏笔与信息差
植入伏笔：[可观察细节 -> 预计作用/回收范围]
回收伏笔：[前文伏笔 -> 本章兑现方式；无则写无]
信息差：[谁知道什么 / 谁误判什么 / 误判如何影响行动]
不得提前揭示：[必须留到后文的信息]

## 5. 人物与关系变化
关键角色弧：[开场立场 -> 触发事件 -> 结尾立场]
关系变化：[角色A与角色B由何状态变为何状态，并给出证据事件]
能力/资源变化：[获得、损失、转移、暴露、受限]
情感线：[仅在架构要求时填写；否则写本章不涉及]

## 6. 结尾状态
冲突结果：[胜/负/局部完成/转移，以及具体结果]
角色终态：[位置、伤势、心理、资源、关系]
未解决事项：[最多3项，必须能传递到后章]
结尾事件：[正文最后必须落到的动作、发现、危险或决定]

## 7. 执行与验收
蓝图硬锚点：[必须在正文落地的事件、选择、结果、伏笔、结尾]
允许变体：[台词、描写、局部顺序等可调整项]
禁止事项：[不得复活/重置/改名/无代价升级等具体禁项]
验收条件：[3-5条可直接核查的完成标准]
"""

BLUEPRINT_EXAMPLE_V3 = """\
第1章 - 雪地里的第三道足迹

## 1. 基础元信息
章节序号：第1章
章节标题：雪地里的第三道足迹
定位：第一卷·危机初现 / 开篇
本章功能：迫使沈砚暴露观察能力，并把失踪案从意外推进为有人操控的追杀。
字数区间：3600-4800字
出场角色：沈砚（活着离开山道）；陆巡（夺回证物并灭口）；药童阿禾（隐瞒目击事实）

## 2. 冲突与执行目标
开场状态：暴雪封山，沈砚带伤护送药箱；山道前方留有陆巡伪造的坠崖痕迹。
必须发生的事件：沈砚从第三道足迹判断现场另有生还者，并在陆巡搜身前将带血铜片藏入药箱夹层。
核心冲突：沈砚要保住证物和性命；陆巡要在援兵抵达前夺回铜片，风险是伪造失踪案败露。
关键选择：沈砚明知返回会暴露行踪，仍决定带阿禾离开，因为阿禾见过袭击者的刀鞘纹样。
失败后果：证物被夺，阿禾被灭口，沈砚会被定为凶手。

## 3. 场景链
场景1：沈砚检查坠崖痕迹 -> 发现脚印方向与风雪覆盖矛盾 -> 判断有人布置现场 -> 拾得带血铜片。
场景2：陆巡借搜救之名封锁山道 -> 试探沈砚是否捡到东西 -> 沈砚利用药箱破损制造假线索 -> 陆巡暂时误判。
高潮场景：阿禾因恐惧说漏刀鞘细节，陆巡拔刀；沈砚引落积雪阻断山道，带阿禾逃入废弃驿站。
转场依据：雪崩切断退路，二人只能进入驿站寻找另一条下山路线。

## 4. 伏笔与信息差
植入伏笔：铜片背面的半枚鹤纹 -> 后续指向城中缉事司；阿禾对药箱夹层过于熟悉 -> 暗示其隐瞒身份。
回收伏笔：无。
信息差：沈砚知道现场至少有第三人；陆巡以为铜片仍在雪地；阿禾认出刀鞘却谎称没看清。
不得提前揭示：鹤纹所属组织和阿禾真实来历。

## 5. 人物与关系变化
关键角色弧：沈砚从只求自保 -> 发现阿禾会被灭口 -> 决定承担额外风险保护证人。
关系变化：沈砚与阿禾由临时同行变为互相提防的共逃者，证据是沈砚救她但拒绝交还药箱。
能力/资源变化：沈砚获得铜片但伤势加重；陆巡失去现场控制但确认沈砚可疑。
情感线：本章不涉及。

## 6. 结尾状态
冲突结果：沈砚局部逃脱，但被陆巡确认持有线索。
角色终态：沈砚与阿禾困在废弃驿站；沈砚右腿伤势恶化；铜片仍藏在药箱夹层；双方互不完全信任。
未解决事项：陆巡如何绕过雪崩；铜片来源；阿禾为何熟悉夹层。
结尾事件：驿站地板下传来三下规律敲击，阿禾立刻捂住沈砚手中的灯。

## 7. 执行与验收
蓝图硬锚点：第三道足迹、铜片藏入夹层、阿禾说漏刀鞘、雪崩断路、驿站三下敲击。
允许变体：具体台词、搜身过程、雪崩触发动作和局部场景顺序。
禁止事项：不得揭示鹤纹组织；不得让沈砚伤势自动消失；不得让陆巡无理由放弃追杀。
验收条件：前300字出现暴雪山道与伪造痕迹；沈砚的判断有可观察证据；陆巡至少实施一次有效试探；沈砚保护阿禾付出伤势代价；正文最后落在驿站敲击声。
"""

# 历史兼容别名
BLUEPRINT_FEW_SHOT_EXAMPLE = BLUEPRINT_EXAMPLE_V3
ENHANCED_BLUEPRINT_TEMPLATE = BLUEPRINT_FORMAT_V3


# ============================================================================
# 蓝图批量生成提示词（strict_blueprint_generator 等依赖）
# 必填字段：novel_architecture/chapter_list/n/m/total_chapters/blueprint_example
# ============================================================================
chunked_chapter_blueprint_prompt = """\
请为小说生成第{n}章到第{m}章的详细章节目录。

任务范围：
- 起始章节：第{n}章
- 结束章节：第{m}章
- 共{total_chapters}章（严格按顺序生成，不多不少）

小说设定：
{novel_architecture}

已有章节（用于衔接）：
{chapter_list}

参考范例（仅学习结构深度，严禁抄袭剧情）：
{blueprint_example}

硬性规则：
1. 只生成第{n}章到第{m}章，章节连续且不多不少。
2. 每章完整包含模板规定的7节，字段不得省略；无相关内容时明确写“无/本章不涉及”。
3. 标题格式固定为“第X章 - 标题”，标题必须指向本章关键事件、选择或意象。
4. 每章至少给出一个必须发生的事件、一个关键选择、一个失败后果和一个可传递的结尾状态。
5. 场景之间必须由前一场景结果触发，不得用互不相干的事件列表充数。
6. 角色伤势、位置、资源、关系、承诺、误会与能力代价必须跨章延续；解除时写清过程。
7. 已解决冲突不得重新包装；升级时写清新增原因、对手反制和新增代价。
8. 伏笔必须描述可观察载体和预计作用，不写“埋下伏笔”“留下悬念”等空话。
9. 情感线只在架构或章节任务要求时安排，不得为了模板完整机械插入。
10. 每章列出3-5条可直接核查的正文验收条件，禁止“加强张力”“提升文笔”等抽象措辞。

输出时严格遵循 BLUEPRINT_FORMAT_V3 的7节数字格式，不输出分析、说明或模板外文字。
"""


# ============================================================================
# Step2 运行时主链路提示词（novel_generator/blueprint.py 依赖）
# 必填字段：start_chapter/end_chapter/chapter_count/context_guide/chapter_list/
#           user_guidance/blueprint_example
# ============================================================================
STEP2_GUIDED_STRICT_BLUEPRINT_PROMPT = """\
你是小说蓝图执行架构师。请为《{novel_title}》生成第{start_chapter}章到第{end_chapter}章的可执行蓝图，共{chapter_count}章。

【生成指南：事实与主线约束】
{context_guide}

【已有章节：仅用于连续性】
{chapter_list}

【用户指导】
{user_guidance}

【结构参考：只学习字段，不复制剧情】
{blueprint_example}

【事实优先级】
1. 已完成正文中明确成立的事实与后果。
2. 小说架构和生成指南中的核心设定、主线目标与禁改项。
3. 已有蓝图中尚未被正文否定的安排。
4. 用户风格偏好与参考示例。
若来源冲突，保留高优先级事实，并用兼容方案完成低优先级功能；不得复活角色、重置关系、转移道具或取消代价。

【逐章执行规则】
1. 章节编号必须从{start_chapter}连续到{end_chapter}，不多、不少、不重复。
2. 每章严格使用 BLUEPRINT_FORMAT_V3 的7节结构，每个节标题只出现一次；无相关内容时写“无/本章不涉及”。
3. 每章必须定义：开场状态、必须发生的事件、关键选择、失败后果、结尾状态和3-5条验收条件。
4. 场景组成因果链：前一场景的结果必须触发后一场景的目标或阻力，禁止并列事件堆砌。
5. 角色位置、伤势、资源、关系、承诺、误会、能力限制和已知信息必须跨章连续；变化要标明触发事件。
6. 每章至少推进一个既有问题；未回收时说明其如何继续发酵，不得把已解决冲突重新包装。
7. 新角色、新能力、新地点和新规则只有在服务当前冲突时引入，并同时写明限制、代价或后续接口。
8. 伏笔必须包含可观察载体、误导/信息差和预计作用，不写“埋下神秘伏笔”等空话。
9. 情感互动只在架构、人物关系或本章功能需要时安排，不得机械插入女性角色或修罗场。
10. 标题必须指向本章关键事件、选择或意象，并避免与已有标题重复。

【批次连续性】
- 第{start_chapter}章的开场状态必须承接已有章节最后状态；若无前文，明确写开篇建立项。
- 批次内每章的结尾状态必须成为下一章开场状态的输入。
- 批次最后一章仍需有阶段性结果，同时留下可执行的后续压力或目标。

【输出契约】
- 只输出第{start_chapter}章到第{end_chapter}章的蓝图，不输出分析、说明、自检或模板外文本。
- 禁止出现TODO、TBD、[object Object]、省略号代写、“后续类似”或未替换占位符。
- 不设置机械篇幅要求；以字段具体、因果完整、可供正文执行为验收标准。

请按顺序输出完整蓝图：
"""


# ============================================================================
# UI 角色导入提示词（ui/role_library.py 依赖）
# ============================================================================
Character_Import_Prompt = """\
你是角色资料证据提取器。请从输入文本中提取具名且可能持续影响剧情的角色，不补充文本未明确的信息。

【输入文本】
{content}

【提取规则】
1. 保留原始姓名、别名和称谓，不根据同音字合并角色；无法确认是否同一人时分别记录并标注待核验。
2. 区分客观事实、角色自述、他人评价和传闻；后3类不得直接写成客观事实。
3. 物品记录持有者、状态、用途和来源；能力记录效果、触发条件、范围、限制和代价。
4. 关系必须给出依据事件；仅有推测时标记“未确认”。
5. 未提及字段写“未知”，不得根据题材惯例补全。
6. 纯路人、无名群体和没有后续作用的一次性人物不导入。

仅输出：
角色名：
├──姓名与称谓：本名｜别名/称谓｜是否确认同一身份
├──身份与阵营：客观身份｜公开身份｜阵营
├──生死与位置：状态｜地点｜时间锚点
├──身体与目标：身体状态｜当前目标｜持续伤势/代价
├──物品与资源：名称｜持有状态｜用途｜来源
├──能力：名称｜效果｜触发条件｜范围｜限制/代价
├──关系网：对方｜关系｜依据事件｜是否确认
├──角色认知：认知/主张｜来源｜可信状态
└──待核验项：矛盾、未知或身份疑点
"""


# ============================================================================
# 质量注入模块（保留兼容）
# ============================================================================
three_layer_hook_system = """
【钩子管理】
即时钩子：结尾落到具体未完成动作、新危险、新发现或不可撤销决定。
阶段钩子：本章至少推进一条既有目标、冲突、关系或代价，不得只重复提醒。
长期钩子：只在已有主线需要时植入可观察载体，并记录误导、作用和预计回收范围。
钩子不能替代本章阶段性结果，也不能靠突然出现的陌生威胁制造悬念。
"""

rhythm_breathing_control = """
【节奏控制】
节奏由信息价值和行动压力决定：关键选择、反制和后果展开写；移动、重复解释和无变化过程压缩写。
连续高压后安排用于决策或关系变化的短暂缓冲，但缓冲段仍需产生信息增量。
"""

rhythm_position_precision = """
【节奏定位】
优先服从卷幕功能、当前冲突和蓝图，不以章节号机械决定铺垫、爆发或回落。
若本章承担铺垫，必须产生新变量；若承担爆发，必须有前置积累；若承担回落，必须保留后果与下一步压力。
"""

perspective_switching_guide = """
【视角一致性】
默认保持当前视角。只有当新视角提供当前视角无法获得的关键信息，并且转场边界清楚时才切换。
同一场景不得在多个角色内心之间跳转；观察者反应优先通过外部动作和对白呈现。
"""

prose_density_control = """
【信息密度】
展开关键选择、有效反制和持续后果；压缩移动、重复解释、无变化过程与同义心理活动。
每个主要段落应至少推进事件、信息、关系、目标或风险中的一项。
"""

female_lead_ecological_niche = """
【重要角色主动性】
任何性别的重要角色都应有独立目标、可用手段和主动选择，其行动会改变主线状态，而非只承担奖励、见证或被救功能。
"""

female_lead_behavior_norms = """
【角色反应差异化】
角色反应由身份、目标、关系和压力决定，避免重复使用惊呼、担心、崇拜、嘲讽或等待营救等模板。
"""

word_count_enforcement = """
【篇幅控制】
以目标字数的90%-120%为合格区间；偏短只补充信息增量，偏长优先删除重复和装饰内容。
"""

correct_writing_examples = """
【可验证写法】
用人物行动、对手反制和结果变化证明推进；用具体证据呈现判断，不用“局势更加紧张”“关系发生变化”等评价替代事件。
"""

supporting_character_interaction = """
【配角使用原则】
配角只在其目标、信息或行动能改变当前场景时参与；不得为满足出场指标强插反馈，也不得让配角只负责赞叹主角。
"""

shuangpoint_writing_guide = """
【读者回报】
根据蓝图兑现局部胜利、关键发现、关系推进、能力验证或认知变化；回报须有铺垫并产生后果，不机械插入打脸或升级。
"""

top_tier_quality_checklist = """
【交付前验收】
- 硬事实、人物状态和持续代价是否一致。
- 本章必须事件、关键选择和结尾状态是否落地。
- 每个主要场景是否产生新信息或新后果。
- 对话是否推进事件、立场、信息差或关系。
- 是否存在重复解释、无铺垫能力、格式污染或未替换占位符。
"""

quality_control_injection = """
{three_layer_hook_system}
{rhythm_breathing_control}
{rhythm_position_precision}
{perspective_switching_guide}
{prose_density_control}
{female_lead_ecological_niche}
{female_lead_behavior_norms}
{word_count_enforcement}
{correct_writing_examples}
{supporting_character_interaction}
{shuangpoint_writing_guide}
{top_tier_quality_checklist}
"""


__all__ = [
    # prompts 源
    "FORMAT_CONSTRAINTS", "WORD_COUNT_TEMPLATE", "LANGUAGE_PURITY", "ANTI_REPETITION",
    "get_common_constraints", "get_chapter_constraints",
    "ENDING_STYLES", "BATTLE_STYLE_POOL", "CULTIVATION_PROGRESS_MAP",
    "get_cultivation_constraint", "VILLAIN_DIALOGUE_STYLES", "VOLUME_MAPPING", "get_volume_info",
    "set_cultivation_progress_map", "set_volume_mapping",
    "get_active_cultivation_progress_map", "get_active_volume_mapping",
    "load_cultivation_mapping_from_file", "load_volume_mapping_from_file",
    "first_chapter_draft_prompt", "next_chapter_draft_prompt",
    "summarize_recent_chapters_prompt", "knowledge_search_prompt", "knowledge_filter_prompt", "summary_prompt",
    "core_seed_prompt", "character_dynamics_prompt", "world_building_prompt", "plot_architecture_prompt",
    "create_character_state_prompt", "update_character_state_prompt",
    "SCORING_PROMPT", "IMPROVEMENT_PROMPT", "QUALITY_CONFIG", "HOOK_SYSTEM", "PACING_FORMULA",
    "get_rhythm_position",
    # 本文件专用
    "COT_INSTRUCTIONS", "SUBTEXT_GUIDE", "LITERARY_STYLE_GUIDE", "CULTURAL_DEPTH_GUIDE",
    "TWO_TRACK_NARRATIVE_RULE",
    "BLUEPRINT_FORMAT_V3", "BLUEPRINT_EXAMPLE_V3", "BLUEPRINT_FEW_SHOT_EXAMPLE",
    "ENHANCED_BLUEPRINT_TEMPLATE", "chunked_chapter_blueprint_prompt",
    "STEP2_GUIDED_STRICT_BLUEPRINT_PROMPT",
    "Character_Import_Prompt",
    "three_layer_hook_system", "rhythm_breathing_control", "rhythm_position_precision",
    "perspective_switching_guide", "prose_density_control", "female_lead_ecological_niche",
    "female_lead_behavior_norms", "word_count_enforcement", "correct_writing_examples",
    "supporting_character_interaction", "shuangpoint_writing_guide",
    "top_tier_quality_checklist", "quality_control_injection",
    "add_language_purity_constraints", "LANGUAGE_PURITY_AVAILABLE",
]
