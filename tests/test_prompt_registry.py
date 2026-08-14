# -*- coding: utf-8 -*-
"""Tests for prompt_types and prompt_registry modules"""

import pytest

from novel_generator.prompt_types import (
    PromptAsset,
    PromptAssetConfig,
    PromptFamily,
    PromptKey,
    PromptRegistryError,
    PromptVersion,
)
from novel_generator.prompt_registry import (
    PromptRegistry,
    get_registry,
    get_prompt,
    has_prompt,
    list_prompts,
    register_prompt,
)


class TestPromptVersion:
    def test_valid_version(self):
        v = PromptVersion("v1")
        assert str(v) == "v1"
        assert v == "v1"

    def test_valid_versions(self):
        for ver in ["v1", "v2", "v10", "v100"]:
            v = PromptVersion(ver)
            assert str(v) == ver

    def test_invalid_version_no_prefix(self):
        with pytest.raises(ValueError, match="Invalid version format"):
            PromptVersion("1")

    def test_invalid_version_wrong_prefix(self):
        with pytest.raises(ValueError, match="Invalid version format"):
            PromptVersion("version1")

    def test_invalid_version_empty(self):
        with pytest.raises(ValueError, match="Invalid version format"):
            PromptVersion("")


class TestPromptFamily:
    def test_all_families_exist(self):
        expected = [
            "planner",
            "agent",
            "audit",
            "bookAnalysis",
            "character",
            "genre",
            "novel",
            "title",
            "helper",
            "world",
            "style",
            "state",
            "storyMode",
            "storyWorldSlice",
        ]
        actual = [f.value for f in PromptFamily]
        assert sorted(actual) == sorted(expected)

    def test_family_from_string(self):
        assert PromptFamily("planner") == PromptFamily.PLANNER
        assert PromptFamily("novel") == PromptFamily.NOVEL


class TestPromptKey:
    def test_parse_valid_key(self):
        key = PromptKey.parse("planner.intent.parse@v1")
        assert key.family == PromptFamily.PLANNER
        assert key.capability == "intent.parse"
        assert key.version == PromptVersion("v1")

    def test_parse_complex_capability(self):
        key = PromptKey.parse("novel.volume.chapter_list@v4")
        assert key.family == PromptFamily.NOVEL
        assert key.capability == "volume.chapter_list"
        assert key.version == PromptVersion("v4")

    def test_str_representation(self):
        key = PromptKey.parse("audit.chapter.full@v1")
        assert str(key) == "audit.chapter.full@v1"

    def test_parse_missing_version(self):
        with pytest.raises(ValueError, match="Missing '@version'"):
            PromptKey.parse("planner.intent.parse")

    def test_parse_missing_dot(self):
        with pytest.raises(ValueError, match="Missing '.' separator"):
            PromptKey.parse("planner@v1")

    def test_parse_empty_family(self):
        with pytest.raises(ValueError, match="Empty family or capability"):
            PromptKey.parse(".capability@v1")

    def test_parse_empty_capability(self):
        with pytest.raises(ValueError, match="Empty family or capability"):
            PromptKey.parse("family.@v1")

    def test_parse_unknown_family(self):
        with pytest.raises(ValueError, match="Unknown family"):
            PromptKey.parse("unknown.capability@v1")


class TestPromptAssetConfig:
    def test_valid_config(self):
        config = PromptAssetConfig(
            key="planner.intent.parse@v1",
            loader_path="some.loader",
        )
        assert config.key == "planner.intent.parse@v1"
        assert config.loader_path == "some.loader"

    def test_config_with_optional_fields(self):
        config = PromptAssetConfig(
            key="audit.chapter.full@v1",
            loader_path="audit.loader",
            description="Audit chapter prompts",
            tags=["audit", "chapter"],
        )
        assert config.description == "Audit chapter prompts"
        assert config.tags == ["audit", "chapter"]

    def test_invalid_key_format(self):
        with pytest.raises(ValueError):
            PromptAssetConfig(
                key="invalid_key",
                loader_path="loader",
            )


class TestPromptRegistry:
    def setup_method(self):
        self.registry = PromptRegistry()

    def test_register_and_get(self):
        def loader():
            return "test content"

        self.registry.register("planner.test@v1", loader)
        asset = self.registry.get("planner.test@v1")

        assert asset is not None
        assert asset.content == "test content"
        assert asset.loaded is True

    def test_duplicate_registration(self):
        def loader():
            return "content"

        self.registry.register("planner.test@v1", loader)

        with pytest.raises(PromptRegistryError, match="Duplicate"):
            self.registry.register("planner.test@v1", loader)

    def test_get_nonexistent(self):
        assert self.registry.get("nonexistent.key@v1") is None

    def test_has_registered(self):
        def loader():
            return "content"

        self.registry.register("planner.test@v1", loader)

        assert self.registry.has("planner.test@v1") is True
        assert self.registry.has("nonexistent@v1") is False

    def test_list_families(self):
        def loader():
            return "content"

        self.registry.register("planner.test@v1", loader)
        self.registry.register("novel.chapter@v1", loader)
        self.registry.register("audit.review@v1", loader)

        families = self.registry.list_families()
        assert PromptFamily.PLANNER in families
        assert PromptFamily.NOVEL in families
        assert PromptFamily.AUDIT in families

    def test_list_by_family(self):
        def loader():
            return "content"

        self.registry.register("planner.plan@v1", loader)
        self.registry.register("planner.arc@v1", loader)
        self.registry.register("novel.chapter@v1", loader)

        planner_keys = self.registry.list_by_family(PromptFamily.PLANNER)
        assert len(planner_keys) == 2
        assert "planner.plan@v1" in planner_keys
        assert "planner.arc@v1" in planner_keys
        assert "novel.chapter@v1" not in planner_keys

    def test_list_all(self):
        def loader():
            return "content"

        self.registry.register("planner.test@v1", loader)
        self.registry.register("novel.chapter@v1", loader)

        all_keys = self.registry.list_all()
        assert len(all_keys) == 2
        assert "planner.test@v1" in all_keys
        assert "novel.chapter@v1" in all_keys

    def test_reload(self):
        call_count = [0]

        def loader():
            call_count[0] += 1
            return f"content {call_count[0]}"

        self.registry.register("planner.test@v1", loader)

        asset1 = self.registry.get("planner.test@v1")
        assert asset1.content == "content 1"

        asset2 = self.registry.get("planner.test@v1")
        assert asset2.content == "content 1"

        asset3 = self.registry.reload("planner.test@v1")
        assert asset3.content == "content 2"

    def test_clear(self):
        def loader():
            return "content"

        self.registry.register("planner.test@v1", loader)
        self.registry.clear()

        assert self.registry.has("planner.test@v1") is False
        assert len(self.registry.list_all()) == 0

    def test_invalid_key_registration(self):
        def loader():
            return "content"

        with pytest.raises(PromptRegistryError):
            self.registry.register("invalid_key", loader)

    def test_lazy_loading(self):
        loaded = [False]

        def loader():
            loaded[0] = True
            return "lazy content"

        self.registry.register("planner.lazy@v1", loader)

        assert loaded[0] is False

        asset = self.registry.get("planner.lazy@v1")

        assert loaded[0] is True
        assert asset.content == "lazy content"

    def test_loader_error(self):
        def bad_loader():
            raise RuntimeError("Loader failed")

        self.registry.register("planner.error@v1", bad_loader)

        with pytest.raises(PromptRegistryError, match="Failed to load"):
            self.registry.get("planner.error@v1")


class TestGlobalRegistry:
    def setup_method(self):
        get_registry().clear()

    def test_global_functions(self):
        def loader():
            return "global content"

        register_prompt("novel.global@v1", loader)

        assert has_prompt("novel.global@v1") is True
        assert "novel.global@v1" in list_prompts()

        asset = get_prompt("novel.global@v1")
        assert asset.content == "global content"


class TestPromptAsset:
    def test_asset_creation(self):
        config = PromptAssetConfig(
            key="novel.test@v1",
            loader_path="test.loader",
        )
        asset = PromptAsset(
            config=config,
            content="test content",
            loaded=True,
        )

        assert asset.content == "test content"
        assert asset.loaded is True
        assert asset.is_loaded() is True

    def test_unloaded_asset(self):
        config = PromptAssetConfig(
            key="novel.test@v1",
            loader_path="test.loader",
        )
        asset = PromptAsset(config=config)

        assert asset.loaded is False
        assert asset.is_loaded() is False
