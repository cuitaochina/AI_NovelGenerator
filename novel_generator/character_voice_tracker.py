# -*- coding: utf-8 -*-
"""
角色声音一致性追踪器 (Character Voice Tracker)
追踪每个角色的语言特征（口癖、语气、句式），检测不同角色说话过于相似的问题。
"""

import re
import json
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional
from collections import Counter

logger = logging.getLogger(__name__)


class CharacterVoiceTracker:
    """角色声音指纹追踪器"""

    VOICE_DB_FILE = ".voice_fingerprints.json"

    # 常见语气词分类
    MODAL_PARTICLES = {
        "强势": ["哼", "哈", "呸", "嘁", "切"],
        "温和": ["呢", "吧", "啊", "呀", "嘛", "哦"],
        "傲慢": ["不过如此", "蝼蚁", "可笑", "区区", "也配"],
        "谨慎": ["或许", "可能", "也许", "似乎", "恐怕"],
        "热血": ["定要", "必须", "一定", "绝不", "誓要"],
    }

    def __init__(self, novel_path: str):
        self.novel_path = Path(novel_path)
        self.voice_db_file = self.novel_path / self.VOICE_DB_FILE
        self._voice_db = self._load_voice_db()
        self._architecture_profiles = self._load_architecture_profiles()

    def _load_voice_db(self) -> Dict[str, Any]:
        """加载语音指纹数据库"""
        if self.voice_db_file.exists():
            try:
                with open(self.voice_db_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, json.JSONDecodeError) as e:
                logger.warning(f"加载语音指纹库失败: {e}")
        return {"characters": {}, "updated_chapter": 0}

    def _save_voice_db(self):
        """保存语音指纹数据库"""
        try:
            with open(self.voice_db_file, "w", encoding="utf-8") as f:
                json.dump(self._voice_db, f, ensure_ascii=False, indent=2)
        except (OSError, json.JSONDecodeError) as e:
            logger.error(f"保存语音指纹库失败: {e}")

    def _load_architecture_profiles(self) -> Dict[str, Dict]:
        """从架构文件加载角色语言画像"""
        profiles = {}
        arch_file = self.novel_path / "architecture.json"
        if not arch_file.exists():
            arch_file = self.novel_path / "novel_architecture.txt"
        if arch_file.exists():
            try:
                content = arch_file.read_text(encoding="utf-8")
                # 尝试提取角色说话风格描述
                char_patterns = [
                    r"(?:角色|人物)[：:]\s*(\S{2,6}).*?(?:说话|语气|口头禅|性格)[：:]\s*(.+?)(?:\n|$)",
                    r"(\S{2,6}).*?(?:说话风格|语言特点)[：:]\s*(.+?)(?:\n|$)",
                ]
                for pattern in char_patterns:
                    matches = re.findall(pattern, content)
                    for name, style in matches:
                        profiles[name] = {"expected_style": style.strip()}
            except (OSError, UnicodeDecodeError) as e:
                logger.debug(f"加载架构角色画像失败: {e}")
        return profiles

    def extract_dialogues(self, content: str) -> Dict[str, List[str]]:
        """从章节内容中提取各角色的对话。
        返回: {角色名: [对话1, 对话2, ...]}

        引号字符类覆盖 ASCII 双引号、弯引号“”、CJK 角引号「」『』。
        角色归属采用尽力匹配：在引号前后的窗口中查找
        “NAME + 说/道/…”或“引号 + NAME + 说/道”等归属模式；
        无法归属的对话归入“未知说话人”。
        """
        dialogues: Dict[str, List[str]] = {}

        # FIX 69(A): 必须包含弯引号“”(0x201c/0x201d)，
        # 旧的字符类只有 [0x22, 0x22, 0x300c]，漏掉弯引号，
        # 导致 ch3（35 对弯引号）提取出 0 条对话。
        quote_open = "[\"\u201c\u300c\u300e]"
        quote_close = "[\"\u201d\u300d\u300f]"
        speech_re = re.compile(quote_open + r"(.+?)" + quote_close, re.DOTALL)

        # FIX 69(B): 角色名只匹配汉字 [一-鿿]，避免旧的 \S{2,6}
        # 把“他没有”“他没有把话”等叙述当成角色名。
        cn_name = r"[一-鿿]{2,4}"
        # FIX 69(C): 放宽归属要求，不再要求“NAME说道：”的冒号。
        said_verbs = r"(?:说道|说|道|喝道|冷笑道|怒道|笑道|叹道|低声道|沉声道|沉喝道|问|答|喊|低声问|冷声问)"
        # 归属模式 A：NAME + 动词 紧贴在引号前
        attr_before_re = re.compile(r"(" + cn_name + r")\s*" + said_verbs + r"\s*[，,。！？\n]?\s*$")
        # 归属模式 B：引号后紧接 NAME + 动词
        attr_after_re = re.compile(r"^\s*[，,。！？\n]?\s*(" + cn_name + r")\s*(?:" + said_verbs + r")")

        for match in speech_re.finditer(content):
            dialogue = match.group(1).strip()
            if len(dialogue) < 2:
                continue
            before = content[max(0, match.start() - 30):match.start()]
            after = content[match.end():min(len(content), match.end() + 25)]
            name = None
            m = attr_before_re.search(before)
            if m:
                name = m.group(1)
            else:
                m = attr_after_re.search(after)
                if m:
                    name = m.group(1)
            # 过滤掉明显是叙述而非角色名的误匹配。
            if name and re.search(r"(没有|不是|不会|不能|已经|什么|怎么|那么|他的|她的|这个|那个|他们|她们|自己|他没|她没|它在|他在|她在|矮壮|高瘦|胖子|瘦子|老头|老者)", name):
                name = None
            key = name if name else "未知说话人"
            dialogues.setdefault(key, []).append(dialogue)

        return dialogues

    def analyze_voice_features(self, dialogues: List[str]) -> Dict[str, Any]:
        """分析一组对话的语言特征"""
        if not dialogues:
            return {}

        all_text = "".join(dialogues)
        features = {
            "avg_length": sum(len(d) for d in dialogues) / len(dialogues),
            "modal_particles": {},
            "question_ratio": sum(1 for d in dialogues if "？" in d or "?" in d) / len(dialogues),
            "exclamation_ratio": sum(1 for d in dialogues if "！" in d or "!" in d)
            / len(dialogues),
            "total_dialogues": len(dialogues),
        }

        # 统计语气词类别
        for category, particles in self.MODAL_PARTICLES.items():
            count = sum(all_text.count(p) for p in particles)
            if count > 0:
                features["modal_particles"][category] = count

        return features

    def compute_similarity(self, features_a: Dict, features_b: Dict) -> float:
        """计算两个角色语音特征的相似度 (0-1)"""
        if not features_a or not features_b:
            return 0.0

        similarity = 0.0
        weights_total = 0.0

        # 1. 平均句长相似度 (权重0.3)
        len_a = features_a.get("avg_length", 0)
        len_b = features_b.get("avg_length", 0)
        if len_a > 0 and len_b > 0:
            len_sim = 1.0 - min(abs(len_a - len_b) / max(len_a, len_b), 1.0)
            similarity += 0.3 * len_sim
            weights_total += 0.3

        # 2. 语气词类别分布相似度 (权重0.4)
        particles_a = features_a.get("modal_particles", {})
        particles_b = features_b.get("modal_particles", {})
        all_categories = set(list(particles_a.keys()) + list(particles_b.keys()))
        if all_categories:
            overlap = sum(1 for c in all_categories if c in particles_a and c in particles_b)
            particle_sim = overlap / len(all_categories)
            similarity += 0.4 * particle_sim
            weights_total += 0.4

        # 3. 问句/感叹句比例相似度 (权重0.3)
        q_diff = abs(features_a.get("question_ratio", 0) - features_b.get("question_ratio", 0))
        e_diff = abs(
            features_a.get("exclamation_ratio", 0) - features_b.get("exclamation_ratio", 0)
        )
        tone_sim = 1.0 - (q_diff + e_diff) / 2
        similarity += 0.3 * tone_sim
        weights_total += 0.3

        return similarity / weights_total if weights_total > 0 else 0.0

    def update_voice_db(self, content: str, chapter_num: int):
        """从新章节更新语音指纹库"""
        dialogues = self.extract_dialogues(content)

        for char_name, char_dialogues in dialogues.items():
            if len(char_dialogues) < 2:
                continue  # 对话太少不足以分析

            features = self.analyze_voice_features(char_dialogues)

            if char_name not in self._voice_db["characters"]:
                self._voice_db["characters"][char_name] = {
                    "features_history": [],
                    "latest_features": features,
                }

            char_data = self._voice_db["characters"][char_name]
            char_data["latest_features"] = features
            char_data["features_history"].append({"chapter": chapter_num, "features": features})
            # 最多保留最近20章的特征
            char_data["features_history"] = char_data["features_history"][-20:]

        self._voice_db["updated_chapter"] = chapter_num
        self._save_voice_db()

    def check_voice_consistency(self, content: str, chapter_num: int) -> List[str]:
        """
        检查章节中角色声音的一致性问题
        返回: 问题描述列表
        """
        issues = []
        dialogues = self.extract_dialogues(content)

        if len(dialogues) < 2:
            return issues

        current_features = {}
        for char_name, char_dialogues in dialogues.items():
            if len(char_dialogues) >= 2:
                current_features[char_name] = self.analyze_voice_features(char_dialogues)

        # 检测1: 不同角色之间的相似度过高
        char_names = list(current_features.keys())
        for i in range(len(char_names)):
            for j in range(i + 1, len(char_names)):
                name_a, name_b = char_names[i], char_names[j]
                sim = self.compute_similarity(current_features[name_a], current_features[name_b])
                if sim > 0.8:
                    issues.append(
                        f"'{name_a}'和'{name_b}'的说话方式过于相似(相似度{sim:.0%})，"
                        f"建议赋予不同的语气/口癖/句式长度"
                    )

        # 检测2: 与历史特征偏离过大
        for char_name, features in current_features.items():
            if char_name in self._voice_db.get("characters", {}):
                history = self._voice_db["characters"][char_name].get("latest_features", {})
                if history:
                    drift = 1.0 - self.compute_similarity(features, history)
                    if drift > 0.5:
                        issues.append(
                            f"'{char_name}'本章说话风格与历史差异较大(偏移{drift:.0%})，"
                            f"请检查是否偏离人设"
                        )

        return issues

    def generate_voice_warning_prompt(self) -> str:
        """
        生成角色声音差异化提醒prompt，用于注入章节生成前。

        分析语音指纹库中各角色的相似度，返回中文提醒prompt。
        若角色数少于2或无相似度问题，返回空字符串。

        Returns:
            str: 中文格式的警告prompt，或空字符串
        """
        characters = self._voice_db.get("characters", {})
        char_names = list(characters.keys())

        # 角色数不足2，无需提醒
        if len(char_names) < 2:
            return ""

        # 检测相似度过高的角色对
        similar_pairs = []
        for i in range(len(char_names)):
            for j in range(i + 1, len(char_names)):
                name_a, name_b = char_names[i], char_names[j]
                features_a = characters[name_a].get("latest_features", {})
                features_b = characters[name_b].get("latest_features", {})
                if not features_a or not features_b:
                    continue
                sim = self.compute_similarity(features_a, features_b)
                if sim > 0.7:  # 预警阈值（低于0.8）
                    similar_pairs.append({"names": (name_a, name_b), "similarity": sim})

        # 无问题则返回空字符串
        if not similar_pairs:
            return ""

        # 构建提醒prompt
        lines = ["【🎭 角色声音差异化提醒】"]
        lines.append("检测到以下角色对说话方式过于相似：")
        for pair in similar_pairs:
            name_a, name_b = pair["names"]
            sim = pair["similarity"]
            lines.append(f"  • {name_a} ↔ {name_b}: 相似度 {sim:.0%}")

        lines.append("\n建议措施：")
        lines.append("  • 赋予不同的语气/口癖/句式长度")
        lines.append("  • 在对话中加入独特的语言标记")

        # 引用架构画像（如有）
        if self._architecture_profiles:
            referenced = []
            for pair in similar_pairs:
                for name in pair["names"]:
                    if name in self._architecture_profiles:
                        style = self._architecture_profiles[name].get("expected_style", "")
                        if style:
                            referenced.append(f"  • {name}架构设定: {style}")
            if referenced:
                lines.append("\n参考架构角色画像：")
                lines.extend(referenced)

        return "\n".join(lines)
