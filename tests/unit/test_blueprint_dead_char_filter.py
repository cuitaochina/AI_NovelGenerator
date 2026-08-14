"""FIX: blueprint character-consistency constraint lists dead characters.

The constraint injected into blueprint prompts collected character names from
recent blueprints without checking the facts_db for deaths. A character who
died in ch6 would still appear in the ch8 blueprint constraint, signalling to
the LLM that they are a valid, present character — causing resurrection errors.

The fix: _build_character_consistency_constraint now accepts the novel
directory path and filters out any name recorded as dead in .facts_db.json.
"""
import json
import os
import tempfile
import unittest

from novel_generator.blueprint import StrictChapterGenerator


class TestBlueprintDeadCharFilter(unittest.TestCase):
    def _make_generator(self) -> StrictChapterGenerator:
        return StrictChapterGenerator.__new__(StrictChapterGenerator)

    def _seed_facts_db(self, novel_dir: str, deaths: dict) -> None:
        facts = {
            "deaths": deaths,
            "locations": {},
            "realms": {},
            "relationships": {},
            "items": {},
            "updated_at": None,
        }
        with open(os.path.join(novel_dir, ".facts_db.json"), "w", encoding="utf-8") as f:
            json.dump(facts, f, ensure_ascii=False)

    def test_dead_character_excluded_from_constraint(self) -> None:
        gen = self._make_generator()
        with tempfile.TemporaryDirectory() as novel_dir:
            self._seed_facts_db(novel_dir, deaths={"孟狼": {"chapter": 6}})
            content = "出场角色：孟狼、秦昭野、沈灵溪\n"
            result = gen._build_character_consistency_constraint(content, novel_dir)
            self.assertNotIn("孟狼", result)
            self.assertIn("秦昭野", result)
            self.assertIn("沈灵溪", result)

    def test_no_deaths_db_keeps_all_chars(self) -> None:
        gen = self._make_generator()
        with tempfile.TemporaryDirectory() as novel_dir:
            self._seed_facts_db(novel_dir, deaths={})
            content = "出场角色：秦昭野、沈灵溪\n"
            result = gen._build_character_consistency_constraint(content, novel_dir)
            self.assertIn("秦昭野", result)

    def test_empty_filepath_no_crash(self) -> None:
        gen = self._make_generator()
        content = "出场角色：秦昭野、沈灵溪\n"
        result = gen._build_character_consistency_constraint(content, "")
        self.assertIn("秦昭野", result)


if __name__ == "__main__":
    unittest.main()
