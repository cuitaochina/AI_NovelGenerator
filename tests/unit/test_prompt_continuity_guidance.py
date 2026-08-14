from __future__ import annotations

import prompt_definitions
import prompts


def test_chapter_prompts_include_continuity_priority_guidance() -> None:
    # first chapter 仍含【连续性执行优先级】section
    assert "【连续性执行优先级】" in prompts.first_chapter_draft_prompt
    # next chapter 措辞由「【核心约束：反重复与剧情连续性】」精简为「【连续性硬约束】」
    assert "【连续性硬约束】" in prompts.next_chapter_draft_prompt
    # 「不得像重启剧情一样另起炉灶」→ 精简为「不得含糊重置」
    assert "不得含糊重置" in prompts.next_chapter_draft_prompt


def test_summary_prompts_preserve_long_horizon_state() -> None:
    # summarize_recent_chapters: 「保留优先级（高于文采润色）」→「只保留会约束当前章节行动的已成立事实」
    assert "只保留会约束当前章节行动的已成立事实" in prompts.summarize_recent_chapters_prompt
    # summary_prompt: 「长期信息保留优先级」→「只记录持续影响后文的信息」
    assert "只记录持续影响后文的信息" in prompts.summary_prompt
    # summary_prompt: 「规则与代价变化」→「资源/能力/代价变化」
    assert "资源/能力/代价变化" in prompts.summary_prompt
    # knowledge_search_prompt: 措辞调整
    assert "未解决冲突、承诺、误会、债务、伏笔和持续代价" in prompts.knowledge_search_prompt
    # knowledge_filter_prompt: 「长期连续性价值」→「提供新增约束」
    assert "提供新增约束" in prompts.knowledge_filter_prompt
    # knowledge_filter_prompt: 「每个分类最多保留3条」→「最多保留10条」
    assert "最多保留10条" in prompts.knowledge_filter_prompt


def test_character_state_prompt_filters_transient_noise() -> None:
    # update_character_state_prompt 必须含一次性噪声过滤规则（A3-1 已补回）
    assert "只保留对后续仍有影响的物品、能力、关系、事件" in prompts.update_character_state_prompt
    assert "避免无限累积流水账" in prompts.update_character_state_prompt


def test_blueprint_and_runtime_guides_emphasize_continuity() -> None:
    # chunked_chapter_blueprint_prompt: 必须含跨章延续约束
    assert "跨章延续" in prompt_definitions.chunked_chapter_blueprint_prompt
    # STEP2_GUIDED_STRICT_BLUEPRINT_PROMPT: 「连续性铁律」→「跨章连续」
    assert "跨章连续" in prompt_definitions.STEP2_GUIDED_STRICT_BLUEPRINT_PROMPT
    # COT_INSTRUCTIONS: 「既有设定一致性」必须存在（A3-2 已补回）
    assert "既有设定一致性" in prompt_definitions.COT_INSTRUCTIONS
    # TWO_TRACK_NARRATIVE_RULE: 「不得无解释重置」→「不得因轨道切换而重置」
    assert "不得因轨道切换而重置" in prompt_definitions.TWO_TRACK_NARRATIVE_RULE


def test_snowflake_prompts_encode_long_form_pressure() -> None:
    # core_seed_prompt: 「若失败将失去什么」→「失败损失或不可逆代价」
    assert "失败损失或不可逆代价" in prompts.core_seed_prompt
    # character_dynamics_prompt: 「压力源、债务、限制或执念」→「持续压力：...」
    assert "持续压力：债务、伤势、身份风险、承诺、执念或资源瓶颈" in prompts.character_dynamics_prompt
    # world_building_prompt: 「避免百科全书式堆砌静态设定」→「不写百科全书式地理、历史或术语清单」
    assert "不写百科全书式地理、历史或术语清单" in prompts.world_building_prompt
    # plot_architecture_prompt: 「每幕都必须承接上一阶段留下的后果」→「每个阶段由上一阶段结果触发」
    assert "每个阶段由上一阶段结果触发" in prompts.plot_architecture_prompt
