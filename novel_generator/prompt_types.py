# -*- coding: utf-8 -*-
"""
Prompt Types - Pydantic models for prompt registry

Ported from: AI-Novel-Writing-Assistant/server/src/prompting/core/promptTypes.ts
"""

from __future__ import annotations

import re
from enum import Enum
from typing import Any, Callable, Optional, List, Dict

from pydantic import BaseModel, Field, field_validator


class PromptVersion(str):
    """Prompt version string with semver-like validation (v1, v2, etc.)"""

    _VERSION_PATTERN = re.compile(r"^v\d+$")

    def __new__(cls, value: str) -> "PromptVersion":
        if not cls._VERSION_PATTERN.match(value):
            raise ValueError(f"Invalid version format: {value}. Expected format: v1, v2, v3, ...")
        return str.__new__(cls, value)

    @classmethod
    def __get_pydantic_core_schema__(cls, source_type, handler):
        from pydantic_core import core_schema

        return core_schema.with_info_plain_validator_function(
            cls._validate, serialization=core_schema.plain_serializer_function_ser_schema(str)
        )

    @classmethod
    def _validate(cls, value: Any, _) -> "PromptVersion":
        if isinstance(value, cls):
            return value
        if isinstance(value, str):
            return cls(value)
        raise ValueError(f"Invalid version: {value}")


class PromptFamily(str, Enum):
    """Prompt family enumeration - categorizes prompt assets by domain"""

    PLANNER = "planner"
    AGENT = "agent"
    AUDIT = "audit"
    BOOK_ANALYSIS = "bookAnalysis"
    CHARACTER = "character"
    GENRE = "genre"
    NOVEL = "novel"
    TITLE = "title"
    HELPER = "helper"
    WORLD = "world"
    STYLE = "style"
    STATE = "state"
    STORY_MODE = "storyMode"
    STORY_WORLD_SLICE = "storyWorldSlice"


class PromptKey(BaseModel):
    """Full prompt key parsed from family.capability@version format"""

    family: PromptFamily = Field(..., description="Prompt family category")
    capability: str = Field(..., min_length=1, description="Capability identifier within family")
    version: PromptVersion = Field(..., description="Version string (v1, v2, etc.)")

    @classmethod
    def parse(cls, key: str) -> "PromptKey":
        """Parse key string into PromptKey components.

        Args:
            key: Key in format 'family.capability@version'
                 e.g., 'planner.intent.parse@v1', 'novel.chapter.writer@v2'

        Returns:
            PromptKey instance

        Raises:
            ValueError: If key format is invalid
        """
        if "@" not in key:
            raise ValueError(f"Invalid key format: {key}. Missing '@version' suffix.")

        id_part, version = key.rsplit("@", 1)

        if "." not in id_part:
            raise ValueError(
                f"Invalid key format: {key}. Missing '.' separator between family and capability."
            )

        family_str, capability = id_part.split(".", 1)

        if not family_str or not capability:
            raise ValueError(f"Invalid key format: {key}. Empty family or capability.")

        try:
            family = PromptFamily(family_str)
        except ValueError:
            raise ValueError(f"Unknown family: {family_str}")

        return cls(family=family, capability=capability, version=PromptVersion(version))

    def __str__(self) -> str:
        return f"{self.family.value}.{self.capability}@{self.version}"

    def __repr__(self) -> str:
        return f"PromptKey({self})"


class PromptAssetConfig(BaseModel):
    """Configuration for a prompt asset"""

    key: str = Field(..., description="Full key in format 'family.capability@version'")
    loader_path: str = Field(..., description="Path to the loader function for lazy loading")
    description: Optional[str] = Field(None, description="Human-readable description")
    tags: List[str] = Field(default_factory=list, description="Tags for categorization")

    @field_validator("key")
    @classmethod
    def validate_key_format(cls, v: str) -> str:
        PromptKey.parse(v)
        return v


class PromptAsset(BaseModel):
    """Loaded prompt asset with content"""

    config: PromptAssetConfig = Field(..., description="Asset configuration")
    content: Optional[str] = Field(None, description="Loaded prompt content")
    loaded: bool = Field(default=False, description="Whether content has been loaded")

    model_config = {"arbitrary_types_allowed": True}

    def load(self) -> str:
        """Load the prompt content if not already loaded.

        Returns:
            The loaded content string

        Raises:
            PromptRegistryError: If loading fails
        """
        if not self.loaded:
            # Actual loading is delegated to the registry
            raise PromptRegistryError(
                "Direct loading not supported. Use PromptRegistry.get() to load assets."
            )
        return self.content or ""

    def is_loaded(self) -> bool:
        """Check if content has been loaded"""
        return self.loaded and self.content is not None


class PromptRegistryError(Exception):
    """Custom exception for prompt registry operations"""

    def __init__(self, message: str, key: Optional[str] = None):
        self.key = key
        super().__init__(message)

    def __str__(self) -> str:
        if self.key:
            return f"[{self.key}] {super().__str__()}"
        return super().__str__()
