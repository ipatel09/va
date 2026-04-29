"""Tests for brain — intent classifier, regex engine, context, memory, dialog."""

import sys
import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from core.brain.intent_classifier import IntentClassifier, Intent, IntentResult
from core.brain.llm_client import LLMClient
from core.brain.context import ContextManager


class TestIntentClassifier:
    """Test all 9 intents classify correctly with entity extraction."""

    @pytest.fixture(autouse=True)
    def setup(self):
        self.ic = IntentClassifier()

    @pytest.mark.parametrize("text,expected", [
        ("open chrome", Intent.SYSTEM_CONTROL),
        ("close safari", Intent.SYSTEM_CONTROL),
        ("set volume to 50", Intent.SYSTEM_CONTROL),
        ("mute", Intent.SYSTEM_CONTROL),
        ("take a screenshot", Intent.SYSTEM_CONTROL),
        ("battery level", Intent.SYSTEM_CONTROL),
        ("increase brightness", Intent.SYSTEM_CONTROL),
        ("lock the screen", Intent.SYSTEM_CONTROL),
        ("shut down the computer", Intent.SYSTEM_CONTROL),
    ])
    def test_system_control(self, text, expected):
        r = self.ic.classify(text)
        assert r.intent == expected

    @pytest.mark.parametrize("text", [
        "search for python tutorials",
        "what is machine learning",
        "who is Elon Musk",
        "where is Tokyo",
        "define recursion",
    ])
    def test_web_search(self, text):
        r = self.ic.classify(text)
        assert r.intent == Intent.WEB_SEARCH
        assert "query" in r.entities

    @pytest.mark.parametrize("text,action", [
        ("set timer for 5 minutes", "timer"),
        ("remind me to call mom", "reminder"),
        ("add event meeting at 3", "add_event"),
        ("what is on my schedule", "list_events"),
    ])
    def test_calendar(self, text, action):
        r = self.ic.classify(text)
        assert r.intent == Intent.CALENDAR
        assert r.entities.get("action") == action

    def test_timer_entity_extraction(self):
        r = self.ic.classify("set timer for 10 seconds")
        assert r.entities["duration"] == 10
        assert "sec" in r.entities["unit"]

    @pytest.mark.parametrize("text,action", [
        ("play music", "play"),
        ("pause the music", "pause"),
        ("next song", "next"),
        ("previous track", "previous"),
    ])
    def test_media(self, text, action):
        r = self.ic.classify(text)
        assert r.intent == Intent.MEDIA_PLAYER
        assert r.entities.get("action") == action

    def test_weather(self):
        r = self.ic.classify("weather in Mumbai")
        assert r.intent == Intent.NEWS_WEATHER
        assert r.entities["type"] == "weather"
        assert r.entities["location"] == "Mumbai"

    def test_news(self):
        r = self.ic.classify("latest news")
        assert r.intent == Intent.NEWS_WEATHER
        assert r.entities["type"] == "news"

    def test_translation(self):
        r = self.ic.classify("translate hello to spanish")
        assert r.intent == Intent.TRANSLATION
        assert r.entities["text"] == "hello"
        assert r.entities["target_language"] == "spanish"

    def test_cancel(self):
        r = self.ic.classify("cancel")
        assert r.intent == Intent.CANCEL
        assert r.confidence == 1.0

    def test_bye(self):
        r = self.ic.classify("goodbye")
        assert r.intent == Intent.BYE
        assert r.confidence == 1.0

    def test_general_chat_fallback(self):
        r = self.ic.classify("tell me a joke")
        assert r.intent == Intent.GENERAL_CHAT

    def test_empty_input(self):
        r = self.ic.classify("")
        assert r.intent == Intent.GENERAL_CHAT
        assert r.confidence == 0.0


class TestLLMClient:
    """Test regex response engine patterns."""

    @pytest.fixture(autouse=True)
    def setup(self):
        self.llm = LLMClient()

    def test_greeting(self):
        r = self.llm.generate("hello")
        assert len(r) > 0
        assert any(w in r.lower() for w in ["hello", "hey", "hi"])

    def test_time(self):
        r = self.llm.generate("what time is it")
        assert ":" in r  # Time format HH:MM

    def test_date(self):
        r = self.llm.generate("what is the date")
        assert any(m in r for m in ["January", "February", "March", "April",
                                     "May", "June", "July", "August",
                                     "September", "October", "November", "December"])

    def test_joke(self):
        r = self.llm.generate("tell me a joke")
        assert len(r) > 10

    def test_math(self):
        r = self.llm.generate("5 + 3")
        assert "8" in r

    def test_coin_flip(self):
        r = self.llm.generate("flip a coin")
        assert "Heads" in r or "Tails" in r

    def test_capabilities(self):
        r = self.llm.generate("what can you do")
        assert len(r) > 20

    def test_empty_gives_fallback(self):
        r = self.llm.generate("")
        assert len(r) > 0

    def test_quota_status(self):
        status = self.llm.get_quota_status()
        assert status["engine"] == "regex"
        assert status["api_keys_required"] == 0


class TestContextManager:
    def test_add_messages(self):
        ctx = ContextManager()
        ctx.add_user_message("hello")
        ctx.add_assistant_message("hi there")
        assert ctx.message_count == 2
        assert ctx.turn_count == 1

    def test_sliding_window(self):
        ctx = ContextManager()
        # Add more than window size
        for i in range(15):
            ctx.add_user_message(f"msg {i}")
        assert ctx.message_count <= 10  # Window size

    def test_get_last_user(self):
        ctx = ContextManager()
        ctx.add_user_message("first")
        ctx.add_assistant_message("reply")
        ctx.add_user_message("second")
        assert ctx.get_last_user_message() == "second"

    def test_get_last_assistant(self):
        ctx = ContextManager()
        ctx.add_user_message("q")
        ctx.add_assistant_message("answer")
        assert ctx.get_last_assistant_message() == "answer"

    def test_clear(self):
        ctx = ContextManager()
        ctx.add_user_message("test")
        ctx.clear()
        assert ctx.message_count == 0

    def test_formatted_context(self):
        ctx = ContextManager()
        ctx.add_user_message("hello")
        ctx.add_assistant_message("hi")
        formatted = ctx.get_formatted_context()
        assert "You: hello" in formatted
        assert "HIK: hi" in formatted

    def test_context_for_llm(self):
        ctx = ContextManager()
        ctx.add_user_message("test")
        msgs = ctx.get_context_for_llm()
        assert len(msgs) == 1
        assert msgs[0]["role"] == "user"
        assert msgs[0]["content"] == "test"


class TestVectorMemory:
    def test_init(self):
        from core.brain.memory import VectorMemory
        mem = VectorMemory()
        assert mem is not None
        assert mem.is_loaded == False

    def test_status(self):
        from core.brain.memory import VectorMemory
        mem = VectorMemory()
        status = mem.get_status()
        assert "is_loaded" in status
        assert "total_memories" in status
