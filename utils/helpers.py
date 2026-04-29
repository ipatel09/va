"""
HIK — Configuration loader and path utilities.
Provides dot-path config access, YAML loading, and project root resolution.
"""

import os
from pathlib import Path
from typing import Any, Optional, Union

import yaml


# ─── Cached Config ───

_config_cache: Optional[dict] = None
_prompts_cache: Optional[dict] = None


def get_project_root() -> Path:
    """
    Get the absolute path to the project root directory.

    Returns:
        Path to the project root (directory containing config/).
    """
    return Path(__file__).resolve().parent.parent


def _load_config() -> dict:
    """Load and cache settings.yaml."""
    global _config_cache
    if _config_cache is not None:
        return _config_cache

    config_path = get_project_root() / "config" / "settings.yaml"
    if not config_path.exists():
        _config_cache = {}
        return _config_cache

    with open(config_path, "r", encoding="utf-8") as f:
        _config_cache = yaml.safe_load(f) or {}

    return _config_cache


def get_config(dot_path: str, default: Any = None) -> Any:
    """
    Access a config value using dot notation.

    Examples:
        get_config("app.name")              → "HIK"
        get_config("stt.whisper.model_size") → "small"
        get_config("missing.key", "fallback") → "fallback"

    Args:
        dot_path: Dot-separated path into the config YAML.
        default: Value to return if path not found.

    Returns:
        Config value or default.
    """
    config = _load_config()
    keys = dot_path.split(".")
    current = config

    for key in keys:
        if isinstance(current, dict) and key in current:
            current = current[key]
        else:
            return default

    return current


def load_prompts() -> dict:
    """
    Load and cache prompts.yaml.

    Returns:
        Dict containing all prompts and response templates.
    """
    global _prompts_cache
    if _prompts_cache is not None:
        return _prompts_cache

    prompts_path = get_project_root() / "config" / "prompts.yaml"
    if not prompts_path.exists():
        _prompts_cache = {}
        return _prompts_cache

    with open(prompts_path, "r", encoding="utf-8") as f:
        _prompts_cache = yaml.safe_load(f) or {}

    return _prompts_cache


def ensure_dir(path: Union[Path, str]) -> Path:
    """
    Create a directory if it doesn't exist.

    Args:
        path: Directory path to ensure exists.

    Returns:
        The resolved path.
    """
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def resolve_path(relative_path: str) -> Path:
    """
    Resolve a relative path against the project root.

    Args:
        relative_path: Path relative to project root.

    Returns:
        Absolute path.
    """
    return get_project_root() / relative_path


def reload_config():
    """Force reload of config and prompts from disk."""
    global _config_cache, _prompts_cache
    _config_cache = None
    _prompts_cache = None
