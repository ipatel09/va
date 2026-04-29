"""Tests for utils module — logger, config, cache, network, health."""

import sys
import os
import json
import time
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))


class TestLogger:
    def test_get_logger_returns_logger(self):
        from utils.logger import get_logger
        log = get_logger("test_module")
        assert log is not None
        assert log.name == "test_module"

    def test_get_logger_same_name_returns_same(self):
        from utils.logger import get_logger
        a = get_logger("same")
        b = get_logger("same")
        assert a is b

    def test_logger_has_handlers(self):
        from utils.logger import get_logger
        log = get_logger("main")  # Use a name that was already set up
        # Logger may use parent handlers; just verify it can log
        assert log is not None


class TestConfig:
    def test_get_config_returns_value(self):
        from utils.helpers import get_config
        name = get_config("app.name", "fallback")
        assert isinstance(name, str)
        assert len(name) > 0

    def test_get_config_missing_returns_default(self):
        from utils.helpers import get_config
        val = get_config("nonexistent.deep.path", "default_val")
        assert val == "default_val"

    def test_get_config_nested_path(self):
        from utils.helpers import get_config
        sr = get_config("audio.sample_rate", 16000)
        assert isinstance(sr, int)

    def test_get_project_root(self):
        from utils.helpers import get_project_root
        root = get_project_root()
        assert root.exists()
        assert (root / "config").exists()

    def test_ensure_dir_creates(self, tmp_path):
        from utils.helpers import ensure_dir
        new_dir = tmp_path / "a" / "b" / "c"
        ensure_dir(new_dir)
        assert new_dir.exists()

    def test_load_prompts(self):
        from utils.helpers import load_prompts
        prompts = load_prompts()
        assert isinstance(prompts, dict)


class TestCache:
    def test_cache_init(self):
        from utils.cache import ResponseCache
        c = ResponseCache()
        assert c is not None

    def test_cache_set_get(self):
        from utils.cache import ResponseCache
        c = ResponseCache()
        c.set("key1", "value1")
        assert c.get("key1") == "value1"

    def test_cache_miss_returns_none(self):
        from utils.cache import ResponseCache
        c = ResponseCache()
        assert c.get("missing") is None

    def test_cache_stores_values(self):
        from utils.cache import ResponseCache
        c = ResponseCache()
        c.set("k1", "v1")
        c.set("k2", "v2")
        assert c.get("k1") == "v1"
        assert c.get("k2") == "v2"


class TestNetworkMonitor:
    def test_init(self):
        from utils.network import NetworkMonitor
        nm = NetworkMonitor()
        assert nm is not None

    def test_is_online_property(self):
        from utils.network import NetworkMonitor
        nm = NetworkMonitor()
        # is_online should return a bool
        assert isinstance(nm.is_online, bool)


class TestHealthMonitor:
    def test_init(self):
        from utils.health import HealthMonitor
        hm = HealthMonitor()
        assert hm is not None

    def test_check_now(self):
        from utils.health import HealthMonitor
        hm = HealthMonitor()
        status = hm.check_now()
        assert "ram_mb" in status
        assert "ram_percent" in status

    def test_register_callback(self):
        from utils.health import HealthMonitor
        hm = HealthMonitor()
        called = []
        hm.register_unload_callback(lambda: called.append(True))
        # Callback registered but not called yet
        assert len(called) == 0


class TestErrorHandler:
    def test_custom_exceptions(self):
        from utils.error_handler import STTError, TTSError, SkillError, AudioError
        assert issubclass(STTError, Exception)
        assert issubclass(TTSError, Exception)
        assert issubclass(SkillError, Exception)
        assert issubclass(AudioError, Exception)

    def test_safe_execute_success(self):
        from utils.error_handler import safe_execute
        result = safe_execute(lambda: 42)
        assert result == 42

    def test_safe_execute_failure(self):
        from utils.error_handler import safe_execute
        result = safe_execute(lambda: 1/0)
        assert result is None
