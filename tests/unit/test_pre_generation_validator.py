import json

from novel_generator import pre_generation_validator as validator_module


class _BlueprintStub:
    def __init__(self, chapters):
        self._chapters = set(chapters)

    def chapter_exists(self, chapter_num: int) -> bool:
        return chapter_num in self._chapters


class _RulesStub:
    major_reversals = {}
    female_milestones = {}
    foreshadowing = {}
    romance = {}


def test_validate_chapter_injects_precheck_risk_guidance(monkeypatch, tmp_path):
    monkeypatch.setattr(validator_module, "get_blueprint", lambda _filepath: _BlueprintStub({12}))
    monkeypatch.setattr(validator_module, "get_rules_config", lambda: _RulesStub())
    monkeypatch.setattr(validator_module, "VOLUME_FUNCTIONS_AVAILABLE", False)

    (tmp_path / "batch_precheck_report.json").write_text(
        json.dumps(
            {
                "chapter_risk_profiles": {
                    "12": {
                        "chapter": 12,
                        "risk_level": "high",
                        "risk_score": 95,
                        "issue_types": ["placeholder", "structure"],
                        "repair_actions": ["placeholder_cleanup", "structure_reinforce"],
                    }
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    validator = validator_module.PreGenerationValidator(str(tmp_path))
    result = validator.validate_chapter(12)

    assert any(check["name"] == "预检风险" and check["status"] == "⚠️" for check in result["checks"])
    assert any("预检标记为high风险" in warning for warning in result["warnings"])
    assert "【预检high风险】" in result["enhancement_text"]
    assert "placeholder" in result["enhancement_text"]
    assert "structure" in result["enhancement_text"]
    assert "placeholder_cleanup" in result["enhancement_text"]
    assert "structure_reinforce" in result["enhancement_text"]


def test_validate_chapter_skips_precheck_guidance_without_matching_profile(monkeypatch, tmp_path):
    monkeypatch.setattr(validator_module, "get_blueprint", lambda _filepath: _BlueprintStub({8}))
    monkeypatch.setattr(validator_module, "get_rules_config", lambda: _RulesStub())
    monkeypatch.setattr(validator_module, "VOLUME_FUNCTIONS_AVAILABLE", False)

    (tmp_path / "batch_precheck_report.json").write_text(
        json.dumps({"chapter_risk_profiles": {"12": {"risk_level": "high"}}}, ensure_ascii=False),
        encoding="utf-8",
    )

    validator = validator_module.PreGenerationValidator(str(tmp_path))
    result = validator.validate_chapter(8)

    assert all(check["name"] != "预检风险" for check in result["checks"])
    assert "预检high风险" not in result["enhancement_text"]
