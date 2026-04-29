"""Tests for skills — system control, calendar, web search, weather, translation."""

import sys
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from core.brain.intent_classifier import IntentResult, Intent


class TestBaseSkill:
    def test_safe_execute_catches_errors(self):
        from skills.base_skill import BaseSkill

        class BrokenSkill(BaseSkill):
            def __init__(self):
                super().__init__("broken", True)
            def execute(self, intent_result):
                raise RuntimeError("boom")

        skill = BrokenSkill()
        result = skill.safe_execute(None)
        assert "went wrong" in result.lower()


class TestSystemControl:
    def test_init(self):
        from skills.system_control import SystemControlSkill
        skill = SystemControlSkill()
        assert skill.name == "system_control"
        assert skill.is_offline_capable == True

    def test_battery(self):
        from skills.system_control import SystemControlSkill
        skill = SystemControlSkill()
        ir = IntentResult(Intent.SYSTEM_CONTROL, 0.9, {"action": "battery"}, "battery")
        result = skill.safe_execute(ir)
        assert "battery" in result.lower() or "percent" in result.lower() or "couldn't" in result.lower()

    def test_unknown_action(self):
        from skills.system_control import SystemControlSkill
        skill = SystemControlSkill()
        ir = IntentResult(Intent.SYSTEM_CONTROL, 0.9, {"action": "fly"}, "fly")
        result = skill.safe_execute(ir)
        assert len(result) > 0


class TestCalendarSkill:
    def test_init(self):
        from skills.calendar_skill import CalendarSkill
        skill = CalendarSkill()
        assert skill.name == "calendar"

    def test_set_timer(self):
        from skills.calendar_skill import CalendarSkill
        skill = CalendarSkill()
        ir = IntentResult(Intent.CALENDAR, 0.9,
                          {"action": "timer", "duration": 1, "unit": "second"}, "")
        result = skill.safe_execute(ir)
        assert "timer set" in result.lower()

    def test_set_reminder(self):
        from skills.calendar_skill import CalendarSkill
        skill = CalendarSkill()
        ir = IntentResult(Intent.CALENDAR, 0.9,
                          {"action": "reminder", "text": "test reminder"}, "")
        result = skill.safe_execute(ir)
        assert "reminder set" in result.lower()

    def test_list_events(self):
        from skills.calendar_skill import CalendarSkill
        skill = CalendarSkill()
        ir = IntentResult(Intent.CALENDAR, 0.9,
                          {"action": "list_events"}, "")
        result = skill.safe_execute(ir)
        assert len(result) > 0


class TestMediaPlayer:
    def test_init(self):
        from skills.media_player import MediaPlayerSkill
        skill = MediaPlayerSkill()
        assert skill.name == "media_player"
        assert skill.is_offline_capable == True


class TestWebSearch:
    def test_init(self):
        from skills.web_search import WebSearchSkill
        skill = WebSearchSkill()
        assert skill.name == "web_search"
        assert skill.is_offline_capable == False

    def test_empty_query(self):
        from skills.web_search import WebSearchSkill
        skill = WebSearchSkill()
        ir = IntentResult(Intent.WEB_SEARCH, 0.9, {"query": ""}, "")
        result = skill.safe_execute(ir)
        assert "search" in result.lower() or "what" in result.lower()


class TestNewsWeather:
    def test_init(self):
        from skills.news_weather import NewsWeatherSkill
        skill = NewsWeatherSkill()
        assert skill.name == "news_weather"
        assert skill.is_offline_capable == False

    def test_weather_code_to_text(self):
        from skills.news_weather import NewsWeatherSkill
        assert NewsWeatherSkill._weather_code_to_text(0) == "clear sky"
        assert NewsWeatherSkill._weather_code_to_text(95) == "thunderstorm"
        assert NewsWeatherSkill._weather_code_to_text(999) == "unknown conditions"


class TestTranslation:
    def test_init(self):
        from skills.translation import TranslationSkill
        skill = TranslationSkill()
        assert skill.name == "translation"
        assert skill.is_offline_capable == True

    def test_unsupported_language(self):
        from skills.translation import TranslationSkill
        skill = TranslationSkill()
        ir = IntentResult(Intent.TRANSLATION, 0.9,
                          {"text": "hello", "target_language": "klingon"}, "")
        result = skill.safe_execute(ir)
        assert "don't support" in result.lower() or "available" in result.lower()

    def test_empty_text(self):
        from skills.translation import TranslationSkill
        skill = TranslationSkill()
        ir = IntentResult(Intent.TRANSLATION, 0.9,
                          {"text": "", "target_language": "spanish"}, "")
        result = skill.safe_execute(ir)
        assert "translate" in result.lower() or "what" in result.lower()


class TestSkillLoader:
    def test_load_all(self):
        from skills.skill_loader import load_all_skills
        skills = load_all_skills()
        assert len(skills) == 6
        assert Intent.SYSTEM_CONTROL in skills
        assert Intent.CALENDAR in skills
        assert Intent.MEDIA_PLAYER in skills
        assert Intent.WEB_SEARCH in skills
        assert Intent.NEWS_WEATHER in skills
        assert Intent.TRANSLATION in skills

    def test_load_custom(self):
        from skills.skill_loader import load_custom_skills
        custom = load_custom_skills()
        assert isinstance(custom, dict)
