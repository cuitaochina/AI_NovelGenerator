# -*- coding: utf-8 -*-
"""
Prompt Registry - Lazy-loading prompt asset registry with dedup support

Ported from: AI-Novel-Writing-Assistant/server/src/prompting/registry.ts
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from .prompt_types import (
    PromptAsset,
    PromptAssetConfig,
    PromptFamily,
    PromptKey,
    PromptRegistryError,
)


class PromptRegistry:
    """
    Registry for prompt assets with lazy loading and deduplication.

    Key format: family.capability@version
    Example: planner.intent.parse@v1, novel.chapter.writer@v2
    """

    def __init__(self):
        self._loaders: Dict[str, Callable[[], Any]] = {}
        self._assets: Dict[str, PromptAsset] = {}

    def register(
        self,
        key: str,
        loader: Callable[[], Any],
        description: Optional[str] = None,
        tags: Optional[List[str]] = None,
    ) -> PromptAssetConfig:
        """Register a prompt asset with lazy loader.

        Args:
            key: Full key in format 'family.capability@version'
            loader: Callable that returns the prompt content
            description: Optional description
            tags: Optional tags for categorization

        Returns:
            PromptAssetConfig for the registered asset

        Raises:
            PromptRegistryError: If key already registered
        """
        self._validate_key(key)

        if key in self._loaders:
            raise PromptRegistryError(
                f"Duplicate prompt asset registration: {key}",
                key=key,
            )

        config = PromptAssetConfig(
            key=key,
            loader_path=loader.__name__ if hasattr(loader, "__name__") else str(loader),
            description=description,
            tags=tags or [],
        )

        self._loaders[key] = loader
        return config

    def register_config(self, config: PromptAssetConfig, loader: Callable[[], Any]) -> None:
        """Register using a PromptAssetConfig object.

        Args:
            config: Configuration object
            loader: Callable that returns the prompt content

        Raises:
            PromptRegistryError: If key already registered
        """
        self.register(
            key=config.key,
            loader=loader,
            description=config.description,
            tags=config.tags,
        )

    def get(self, key: str) -> Optional[PromptAsset]:
        """Get a prompt asset, loading it lazily if needed.

        Args:
            key: Full key in format 'family.capability@version'

        Returns:
            PromptAsset if found, None otherwise
        """
        cached = self._assets.get(key)
        if cached:
            return cached

        loader = self._loaders.get(key)
        if not loader:
            return None

        asset = self._lazy_load(key, loader)
        return asset

    def has(self, key: str) -> bool:
        """Check if a key is registered.

        Args:
            key: Full key in format 'family.capability@version'

        Returns:
            True if registered, False otherwise
        """
        return key in self._loaders

    def list_families(self) -> List[PromptFamily]:
        """List all registered prompt families.

        Returns:
            List of unique PromptFamily values
        """
        families = set()
        for key in self._loaders:
            parsed = PromptKey.parse(key)
            families.add(parsed.family)
        return sorted(families, key=lambda f: f.value)

    def list_by_family(self, family: PromptFamily) -> List[str]:
        """List all keys for a given family.

        Args:
            family: PromptFamily to filter by

        Returns:
            List of keys matching the family
        """
        result = []
        for key in self._loaders:
            parsed = PromptKey.parse(key)
            if parsed.family == family:
                result.append(key)
        return sorted(result)

    def list_all(self) -> List[str]:
        """List all registered keys.

        Returns:
            List of all registered keys
        """
        return sorted(self._loaders.keys())

    def reload(self, key: str) -> Optional[PromptAsset]:
        """Force reload an asset, clearing any cached content.

        Args:
            key: Full key in format 'family.capability@version'

        Returns:
            Reloaded PromptAsset if found, None otherwise
        """
        loader = self._loaders.get(key)
        if not loader:
            return None

        if key in self._assets:
            del self._assets[key]

        return self._lazy_load(key, loader)

    def clear(self) -> None:
        """Clear all registered assets and loaders."""
        self._loaders.clear()
        self._assets.clear()

    def _lazy_load(self, key: str, loader: Callable[[], Any]) -> PromptAsset:
        """Internal method to lazy load an asset.

        Args:
            key: Asset key
            loader: Callable that returns content

        Returns:
            Loaded PromptAsset
        """
        config = PromptAssetConfig(
            key=key,
            loader_path=loader.__name__ if hasattr(loader, "__name__") else str(loader),
        )

        try:
            content = loader()
            asset = PromptAsset(
                config=config,
                content=str(content) if content is not None else None,
                loaded=True,
            )
        except Exception as e:
            raise PromptRegistryError(
                f"Failed to load prompt asset: {e}",
                key=key,
            )

        self._assets[key] = asset
        return asset

    def _validate_key(self, key: str) -> None:
        """Validate key format.

        Args:
            key: Key to validate

        Raises:
            PromptRegistryError: If key format is invalid
        """
        try:
            PromptKey.parse(key)
        except ValueError as e:
            raise PromptRegistryError(str(e), key=key)


_global_registry: Optional[PromptRegistry] = None


def get_registry() -> PromptRegistry:
    """Get the global prompt registry singleton.

    Returns:
        Global PromptRegistry instance
    """
    global _global_registry
    if _global_registry is None:
        _global_registry = PromptRegistry()
    return _global_registry


def register_prompt(
    key: str,
    loader: Callable[[], Any],
    description: Optional[str] = None,
    tags: Optional[List[str]] = None,
) -> PromptAssetConfig:
    """Register a prompt in the global registry.

    Args:
        key: Full key in format 'family.capability@version'
        loader: Callable that returns the prompt content
        description: Optional description
        tags: Optional tags

    Returns:
        PromptAssetConfig for the registered asset
    """
    return get_registry().register(key, loader, description, tags)


def get_prompt(key: str) -> Optional[PromptAsset]:
    """Get a prompt from the global registry.

    Args:
        key: Full key in format 'family.capability@version'

    Returns:
        PromptAsset if found, None otherwise
    """
    return get_registry().get(key)


def has_prompt(key: str) -> bool:
    """Check if a prompt is registered in the global registry.

    Args:
        key: Full key in format 'family.capability@version'

    Returns:
        True if registered, False otherwise
    """
    return get_registry().has(key)


def list_prompts() -> List[str]:
    """List all registered prompts in the global registry.

    Returns:
        List of all registered keys
    """
    return get_registry().list_all()
