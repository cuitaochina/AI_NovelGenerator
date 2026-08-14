# -*- coding: utf-8 -*-
"""Character uniqueness validator - detects overlapping character traits.

This validator checks if newly introduced characters have features too similar
to existing characters, helping prevent character confusion in long narratives.
It is WARNING-level (informational) and NOT a hard gate.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


# Character introduction patterns (一个黑衣女子, 一名白衣少女, 一位老者, etc.)
_ROLE_NOUNS = (
    "女子|少女|姑娘|老者|老人|老头|青年|少年|男子|汉子|书生|书童|道士|道姑|"
    "和尚|僧人|剑客|刀客|高手|强者|夫人|寡妇|丫鬟|侍女|弟子|长老|掌柜|伙计|"
    "医者|郎中|猎户|铁匠|樵夫|农夫|渔民|孩童|童子|婴孩|公子|少爷|小姐|王爷"
)
_INTRO_RE = re.compile(
    r"(一个|一名|一位|那[个名位]?)"
    r"([\u4e00-\u9fff]{0,4}?)"  # modifier (黑衣, 白衣, 年轻...) non-greedy
    r"(" + _ROLE_NOUNS + r")"  # role anchored on a noun whitelist
)

# Appearance feature patterns
_APPEARANCE_RE = re.compile(
    r"([\u4e00-\u9fff]{2,8}?)(穿|着|披|戴|身[穿披着]|一[身袭]|面容|容貌|长相|眉|眼|发|肤色)"
)

# Ability/power patterns
_ABILITY_RE = re.compile(
    r"([\u4e00-\u9fff]{1,6}?)(修炼|功法|武技|法术|灵力|内力|实力|能力|手段|秘术)"
)

# Character name extraction from state text (matches "角色名：" or "角色名:" patterns)
_CHAR_NAME_RE = re.compile(r"^([^\n:：]{2,8})[：:]\s*$", re.MULTILINE)


def _read_json_safe(path: Path, default: Any) -> Any:
    """Safely read JSON file, returning default on error."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


class CharacterUniquenessValidator:
    """Validates that new characters have distinct traits from existing ones.

    This validator loads existing character data from story ledger chapter records,
    then checks newly introduced characters against them for similarity. It uses
    regex-based feature extraction and Jaccard similarity for comparison.

    This is a WARNING-level validator - it returns informational warnings but
    does NOT block chapter generation.
    """

    def __init__(self, novel_path: str | None = None) -> None:
        """Initialize the validator.

        Args:
            novel_path: Path to the novel output directory containing story_ledger.
                       If None, validation will return empty warnings list.
        """
        self._novel_path = Path(novel_path) if novel_path else None
        self._similarity_threshold: float = 0.6
        # character_name -> {"features": [...], "abilities": [...]}
        self._existing_characters: dict[str, dict[str, list[str]]] = {}

        if self._novel_path:
            self._load_existing_characters()

    def _load_existing_characters(self) -> None:
        """Load all existing characters from story ledger chapter records."""
        if not self._novel_path:
            return

        ledger_path = self._novel_path / "story_ledger" / "chapters"
        if not ledger_path.exists():
            return

        for chapter_file in sorted(ledger_path.glob("chapter_*.json")):
            record = _read_json_safe(chapter_file, {})
            if not record:
                continue

            # Handle both schemas: character_state_text and character_state
            state_text = record.get("character_state_text") or record.get("character_state", "")
            if not state_text:
                continue

            self._parse_character_state(state_text)

    def _parse_character_state(self, state_text: str) -> None:
        """Parse character state text and extract character names with features.

        The state text format is typically:
        角色名：
        ├──物品:
        │   └──...
        ├──能力
        │   └──能力描述
        ├──状态
        │   ├──身体状态: 描述
        │   └──心理状态: 描述
        """
        # Split by character name markers
        lines = state_text.split("\n")
        current_char: str | None = None
        current_features: list[str] = []
        current_abilities: list[str] = []

        for line in lines:
            # Check for character name header (e.g., "秦昭野：")
            name_match = _CHAR_NAME_RE.match(line.strip())
            if name_match:
                # Save previous character if exists
                if current_char:
                    self._existing_characters[current_char] = {
                        "features": current_features,
                        "abilities": current_abilities,
                    }
                current_char = name_match.group(1).strip()
                current_features = []
                current_abilities = []
                continue

            if not current_char:
                continue

            # Extract appearance features from line
            for match in _APPEARANCE_RE.finditer(line):
                feature = match.group(1) + match.group(2)
                if feature and feature not in current_features:
                    current_features.append(feature)

            # Extract abilities from line
            for match in _ABILITY_RE.finditer(line):
                ability = match.group(1) + match.group(2)
                if ability and ability not in current_abilities:
                    current_abilities.append(ability)

        # Save last character
        if current_char:
            self._existing_characters[current_char] = {
                "features": current_features,
                "abilities": current_abilities,
            }

    def _extract_new_characters(self, chapter_text: str) -> list[dict[str, Any]]:
        """Extract newly introduced characters from chapter text.

        Looks for character introduction patterns in the first 2000 characters
        (introductions typically appear early in chapters).

        Returns:
            List of dicts with keys: description, modifier, role, features, abilities
        """
        new_chars: list[dict[str, Any]] = []

        # Focus on early part of chapter for introductions
        search_text = chapter_text[:2000]

        for match in _INTRO_RE.finditer(search_text):
            modifier = match.group(2)
            role = match.group(3)
            description = modifier + role

            # Look for features in surrounding context (±100 chars)
            start = max(0, match.start() - 100)
            end = min(len(chapter_text), match.end() + 100)
            context = chapter_text[start:end]

            features: list[str] = []
            abilities: list[str] = []

            for feat_match in _APPEARANCE_RE.finditer(context):
                feature = feat_match.group(1) + feat_match.group(2)
                if feature and feature not in features:
                    features.append(feature)

            for ability_match in _ABILITY_RE.finditer(context):
                ability = ability_match.group(1) + ability_match.group(2)
                if ability and ability not in abilities:
                    abilities.append(ability)

            # Include modifier as a feature if it describes appearance
            if modifier and modifier not in features:
                features.append(modifier)

            new_chars.append(
                {
                    "description": description,
                    "modifier": modifier,
                    "role": role,
                    "features": features,
                    "abilities": abilities,
                }
            )

        return new_chars

    def _compute_similarity(self, char_a: dict[str, Any], char_b: dict[str, Any]) -> float:
        """Compute similarity between two characters using weighted Jaccard.

        Uses 0.7 weight for feature Jaccard + 0.3 weight for ability Jaccard.
        If either set is empty, uses the other set only.

        Args:
            char_a: Character dict with 'features' and 'abilities' keys
            char_b: Character dict with 'features' and 'abilities' keys

        Returns:
            Similarity score between 0.0 and 1.0
        """
        features_a = set(char_a.get("features", []))
        features_b = set(char_b.get("features", []))
        abilities_a = set(char_a.get("abilities", []))
        abilities_b = set(char_b.get("abilities", []))

        # FIX-108: captured tokens vary by surrounding verbs (修炼暗影秘术 vs
        # 暗影秘术; 身穿黑衣 vs 黑衣), so exact-set Jaccard misses real overlap.
        # Normalize by stripping common context verbs, then treat tokens as
        # shared when one contains the other (substring matching).
        _ctx_verbs = "修炼着穿戴一身体身穿披持有握"

        def _norm(tok: str) -> str:
            return tok.strip(_ctx_verbs) or tok

        def _overlap_jaccard(set_a: set, set_b: set) -> float:
            if not set_a and not set_b:
                return 0.0
            na = {_norm(t) for t in set_a}
            nb = {_norm(t) for t in set_b}
            # exact-match fast path
            exact = len(na & nb)
            # substring path: count a/b pairs where one contains the other
            sub = 0
            for x in na:
                for y in nb:
                    if x and y and x != y and (x in y or y in x):
                        sub += 1
                        break
            inter = exact + sub
            union = len(na | nb)
            return inter / union if union > 0 else 0.0

        feature_jaccard = _overlap_jaccard(features_a, features_b)
        ability_jaccard = _overlap_jaccard(abilities_a, abilities_b)

        # Weighted combination (features more important)
        # FIX-108: when one side has features but the other does not, feature
        # Jaccard is meaningless (cannot be 0 — the data is simply missing), so
        # fall back entirely to whichever type both sides actually share.
        have_features = bool(features_a) and bool(features_b)
        have_abilities = bool(abilities_a) and bool(abilities_b)
        if have_features and have_abilities:
            return 0.7 * feature_jaccard + 0.3 * ability_jaccard
        if have_features:
            return feature_jaccard
        if have_abilities:
            return ability_jaccard

        return 0.0

    def validate(self, chapter_text: str, chapter_num: int | None = None) -> list[str]:
        """Validate chapter for character uniqueness.

        Checks if newly introduced characters have features too similar to
        existing characters from previous chapters.

        Args:
            chapter_text: The chapter content to validate
            chapter_num: Chapter number (for logging purposes, unused)

        Returns:
            List of warning messages (Chinese). Empty list if novel_path is None
            or no similarity issues detected.
        """
        if self._novel_path is None:
            return []

        if not chapter_text or not self._existing_characters:
            return []

        warnings: list[str] = []
        new_characters = self._extract_new_characters(chapter_text)

        for new_char in new_characters:
            new_desc = new_char.get("description", "未知角色")

            for existing_name, existing_data in self._existing_characters.items():
                similarity = self._compute_similarity(new_char, existing_data)

                if similarity >= self._similarity_threshold:
                    warnings.append(
                        f"新角色'{new_desc}'与已有角色'{existing_name}'高度相似"
                        f"（相似度: {similarity:.2f}），可能造成角色重叠"
                    )
                    break  # Only warn once per new character

            # Cap warnings to prevent noise
            if len(warnings) >= 5:
                break

        return warnings

    def update_characters(self, chapter_num: int) -> None:
        """Update existing characters with data from a specific chapter.

        Should be called after a chapter passes validation to add its
        characters to the known set.

        Args:
            chapter_num: The chapter number to load characters from
        """
        if not self._novel_path:
            return

        chapter_file = (
            self._novel_path / "story_ledger" / "chapters" / f"chapter_{chapter_num:06d}.json"
        )

        if not chapter_file.exists():
            return

        record = _read_json_safe(chapter_file, {})
        if not record:
            return

        state_text = record.get("character_state_text") or record.get("character_state", "")
        if state_text:
            self._parse_character_state(state_text)


__all__ = ["CharacterUniquenessValidator"]
