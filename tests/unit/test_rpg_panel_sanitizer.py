# -*- coding: utf-8 -*-
"""FIX-RPG-PANEL: Regression test for deterministic RPG system-panel removal."""
from __future__ import annotations

from novel_generator.quality_loop_controller import QualityLoopController


PANEL_CHAPTER = (
    "第25章 执笔者之问\n\n"
    "顾砚秋在烛灯下校勘《承平实录》。\n\n"
    "鉴史系统·主动触发。\n\n"
    "她的指尖划过纸面，感到一阵异样的凉意。\n\n"
    "鉴史系统·判定中——\n\n"
    "文本鉴定精度经验值+30。\n\n"
    "系统等级经验值+50。\n\n"
    "校勘者经验池：260/400。\n\n"
    "距下一次系统升级（鉴史·三阶）：150经验值。\n\n"
    "判定升级：存疑→篡改。\n\n"
    "顾砚秋收起卷册，目光沉静。\n"
)


def test_sanitize_strips_rpg_panel_standalone_lines() -> None:
    cleaned, count = QualityLoopController._sanitize_external_track_terms(PANEL_CHAPTER)
    assert count > 0
    assert "鉴史系统·主动触发" not in cleaned
    assert "鉴史系统·判定中" not in cleaned
    assert "经验值+30" not in cleaned
    assert "经验池：260/400" not in cleaned
    assert "判定升级：存疑" not in cleaned
    assert "校勘者经验池" not in cleaned


def test_sanitize_preserves_narrative_prose() -> None:
    cleaned, _ = QualityLoopController._sanitize_external_track_terms(PANEL_CHAPTER)
    assert "顾砚秋在烛灯下校勘《承平实录》" in cleaned
    assert "她的指尖划过纸面" in cleaned
    assert "顾砚秋收起卷册" in cleaned


def test_sanitize_strips_system_upgrade_block() -> None:
    content = (
        "顾砚秋凝神。\n\n"
        "系统升级中——\n\n"
        "当前等级：鉴史·二阶\n"
        "目标等级：鉴史·三阶\n"
        "升级进度：510/400。\n\n"
        "顾砚秋缓缓吐出一口气。\n"
    )
    cleaned, count = QualityLoopController._sanitize_external_track_terms(content)
    assert count > 0
    assert "系统升级中" not in cleaned
    assert "当前等级：鉴史" not in cleaned
    assert "目标等级：鉴史" not in cleaned
    assert "升级进度：510" not in cleaned
    assert "顾砚秋缓缓吐出一口气" in cleaned


def test_sanitize_strips_experience_settlement_lines() -> None:
    content = (
        "她看向卷册。\n\n"
        "基础经验值：+160（每处+10）\n"
        "精度加成经验值：+40\n"
        "连击加成经验值：+50\n\n"
        "她收回视线。\n"
    )
    cleaned, count = QualityLoopController._sanitize_external_track_terms(content)
    assert count > 0
    assert "基础经验值" not in cleaned
    assert "精度加成经验值" not in cleaned
    assert "连击加成经验值" not in cleaned
    assert "她看向卷册" in cleaned
    assert "她收回视线" in cleaned


def test_sanitize_no_false_positive_on_clean_prose() -> None:
    clean = (
        "秦昭野站在断碑前。风雪割面。\n"
        "左腿微微打着颤。疲倦如潮水涌来。\n"
    )
    cleaned, _ = QualityLoopController._sanitize_external_track_terms(clean)
    assert "秦昭野站在断碑前" in cleaned
    assert "风雪割面" in cleaned
    assert "左腿微微打着颤" in cleaned
