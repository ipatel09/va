"""
HIK — Intent Classifier (Regex-based).
Classifies user text into 9 intents using pre-compiled regex patterns.
Extracts entities from capture groups (e.g., app names, search queries).
Zero API keys — runs entirely offline.
"""

import re
from enum import Enum
from typing import Optional, Dict, Any, List, Tuple

from utils.logger import get_logger

logger = get_logger(__name__)


class Intent(Enum):
    """All recognized user intents."""
    SYSTEM_CONTROL = "system_control"     # Open app, volume, brightness, screenshot
    WEB_SEARCH = "web_search"             # Search the web
    CALENDAR = "calendar"                 # Timer, reminder, events
    MEDIA_PLAYER = "media_player"         # Play, pause, skip music
    NEWS_WEATHER = "news_weather"         # Weather, temperature, news
    TRANSLATION = "translation"           # Translate text to another language
    CANCEL = "cancel"                     # Cancel current action
    BYE = "bye"                           # End conversation
    GENERAL_CHAT = "general_chat"         # Everything else → regex engine


class IntentResult:
    """Result of intent classification."""

    def __init__(
        self,
        intent: Intent,
        confidence: float,
        entities: Optional[Dict[str, Any]] = None,
        raw_text: str = "",
    ):
        self.intent = intent
        self.confidence = confidence
        self.entities = entities or {}
        self.raw_text = raw_text

    def __repr__(self):
        return (
            f"IntentResult(intent={self.intent.value}, "
            f"confidence={self.confidence:.2f}, "
            f"entities={self.entities})"
        )


# ─── Pre-compiled Regex Patterns ───

_SYSTEM_CONTROL_PATTERNS = [
    # Open/launch apps
    (re.compile(r"(?:open|launch|start|run)\s+(.+)", re.I),
     lambda m: {"action": "open", "target": m.group(1).strip()}),
    # Close/quit apps
    (re.compile(r"(?:close|quit|exit|kill|stop)\s+(.+)", re.I),
     lambda m: {"action": "close", "target": m.group(1).strip()}),
    # Volume
    (re.compile(r"(?:set\s+)?volume\s+(?:to\s+)?(\d+)", re.I),
     lambda m: {"action": "set_volume", "value": int(m.group(1))}),
    (re.compile(r"(?:turn\s+)?volume\s+(up|down)", re.I),
     lambda m: {"action": "volume_" + m.group(1).lower()}),
    (re.compile(r"(mute|unmute)(?:\s+.*)?", re.I),
     lambda m: {"action": m.group(1).lower()}),
    (re.compile(r"(?:increase|raise)\s+(?:the\s+)?volume", re.I),
     lambda m: {"action": "volume_up"}),
    (re.compile(r"(?:decrease|lower|reduce)\s+(?:the\s+)?volume", re.I),
     lambda m: {"action": "volume_down"}),
    # Brightness
    (re.compile(r"(?:set\s+)?brightness\s+(?:to\s+)?(\d+)", re.I),
     lambda m: {"action": "set_brightness", "value": int(m.group(1))}),
    (re.compile(r"(?:increase|raise)\s+(?:the\s+)?brightness", re.I),
     lambda m: {"action": "brightness_up"}),
    (re.compile(r"(?:decrease|lower|reduce|dim)\s+(?:the\s+)?brightness", re.I),
     lambda m: {"action": "brightness_down"}),
    # Screenshot
    (re.compile(r"(?:take\s+)?(?:a\s+)?screenshot", re.I),
     lambda m: {"action": "screenshot"}),
    (re.compile(r"capture\s+(?:my\s+)?(?:the\s+)?screen", re.I),
     lambda m: {"action": "screenshot"}),
    # Battery
    (re.compile(r"(?:what(?:'s| is)\s+(?:my\s+)?)?battery\s*(?:level|status|percentage)?", re.I),
     lambda m: {"action": "battery"}),
    (re.compile(r"how\s+much\s+(?:battery|charge)", re.I),
     lambda m: {"action": "battery"}),
    # Lock / Sleep / Shutdown
    (re.compile(r"lock\s+(?:the\s+)?(?:screen|computer|pc|mac)", re.I),
     lambda m: {"action": "lock"}),
    (re.compile(r"(?:put\s+(?:the\s+)?computer\s+to\s+)?sleep\s+(?:the\s+)?(?:computer|mac|pc)", re.I),
     lambda m: {"action": "sleep"}),
    (re.compile(r"(?:shut\s*down|power\s+off|turn\s+off)\s+(?:the\s+)?(?:computer|mac|pc)?", re.I),
     lambda m: {"action": "shutdown"}),
    (re.compile(r"restart\s+(?:the\s+)?(?:computer|mac|pc)", re.I),
     lambda m: {"action": "restart"}),
    # Notification
    (re.compile(r"(?:send\s+)?(?:a\s+)?notification\s+(.+)", re.I),
     lambda m: {"action": "notification", "message": m.group(1).strip()}),
]

_WEB_SEARCH_PATTERNS = [
    (re.compile(r"(?:search|look\s+up|google|find|search\s+for)\s+(.+)", re.I),
     lambda m: {"query": m.group(1).strip()}),
    (re.compile(r"what\s+(?:is|are|was|were)\s+(.+)", re.I),
     lambda m: {"query": m.group(1).strip()}),
    (re.compile(r"who\s+(?:is|are|was|were)\s+(.+)", re.I),
     lambda m: {"query": m.group(1).strip()}),
    (re.compile(r"when\s+(?:is|was|did|does|will)\s+(.+)", re.I),
     lambda m: {"query": m.group(1).strip()}),
    (re.compile(r"where\s+(?:is|are|was|were)\s+(.+)", re.I),
     lambda m: {"query": m.group(1).strip()}),
    (re.compile(r"how\s+(?:to|do|does|did|can|many|much|far|long|old)\s+(.+)", re.I),
     lambda m: {"query": "how " + m.group(1).strip()}),
    (re.compile(r"(?:tell\s+me|explain)\s+(?:about\s+)(?!a\s+joke)(.+)", re.I),
     lambda m: {"query": m.group(1).strip()}),
    (re.compile(r"define\s+(.+)", re.I),
     lambda m: {"query": "define " + m.group(1).strip()}),
]

_CALENDAR_PATTERNS = [
    # ─── Query patterns MUST come first (before setters) ───
    # "do I have any reminders", "what did I remind", "did I tell you to remind me"
    (re.compile(r"(?:do\s+i\s+have|what\s+(?:are|were)\s+my|show\s+(?:my\s+)?|list\s+(?:my\s+)?|any)\s*(?:pending\s+)?(?:reminder|timer|alarm|event)s?", re.I),
     lambda m: {"action": "list_events"}),
    (re.compile(r"(?:did|do)\s+i\s+(?:(?:tell|ask|told)\s+you\s+to\s+)?remind\s+me", re.I),
     lambda m: {"action": "list_events"}),
    (re.compile(r"(?:what|which)\s+(?:reminder|timer|alarm)s?\s+(?:did\s+i|do\s+i|have\s+i)", re.I),
     lambda m: {"action": "list_events"}),

    # ─── Timer setters ───
    # Timers — compound: "1 minute and 30 seconds"
    (re.compile(r"(?:set\s+)?(?:a\s+)?timer\s+(?:for\s+)?(\d+)\s*(minute|min|hour|hr)s?\s+(?:and\s+)?(\d+)\s*(second|sec|minute|min)s?", re.I),
     lambda m: {"action": "timer",
                "duration": int(m.group(1)),
                "unit": m.group(2).lower().rstrip('s'),
                "duration2": int(m.group(3)),
                "unit2": m.group(4).lower().rstrip('s')}),
    # Timers — single unit
    (re.compile(r"(?:set\s+)?(?:a\s+)?timer\s+(?:for\s+)?(\d+)\s*(second|minute|hour|min|sec|hr)s?", re.I),
     lambda m: {"action": "timer", "duration": int(m.group(1)),
                "unit": m.group(2).lower().rstrip('s')}),
    (re.compile(r"(?:set\s+)?(?:a\s+)?(\d+)\s*(second|minute|hour|min|sec|hr)s?\s+timer", re.I),
     lambda m: {"action": "timer", "duration": int(m.group(1)),
                "unit": m.group(2).lower().rstrip('s')}),

    # ─── Reminder setters ───
    # "remind me to call in 5 minutes" → timed reminder
    (re.compile(r"remind\s+me\s+(?:to\s+)?(.+?)\s+(?:in|after)\s+(\d+)\s*(second|minute|hour|min|sec|hr)s?$", re.I),
     lambda m: {"action": "reminder", "text": m.group(1).strip(),
                "when": f"{m.group(2)} {m.group(3)}",
                "delay_amount": int(m.group(2)),
                "delay_unit": m.group(3).lower().rstrip('s')}),
    # "remind me to call at 5pm"
    (re.compile(r"remind\s+me\s+(?:to\s+)?(.+?)(?:\s+(?:at|on)\s+(.+))?$", re.I),
     lambda m: {"action": "reminder", "text": m.group(1).strip(),
                "when": m.group(2).strip() if m.group(2) else None}),
    (re.compile(r"(?:set\s+)?(?:a\s+)?remind(?:er|re|ar)\s+(?:to\s+)?(.+)", re.I),
     lambda m: {"action": "reminder", "text": m.group(1).strip()}),
    # "set remainder of 5 minutes" / "set reminder for 2 minutes" (typos + 'of')
    (re.compile(r"(?:set\s+)?(?:a\s+)?(?:remind(?:er|re|ar)|remainder)\s+(?:of|for)\s+(\d+)\s*(second|minute|hour|min|sec|hr)s?", re.I),
     lambda m: {"action": "reminder", "text": "reminder",
                "when": f"{m.group(1)} {m.group(2)}",
                "delay_amount": int(m.group(1)),
                "delay_unit": m.group(2).lower().rstrip('s')}),

    # Events
    (re.compile(r"(?:add|create|schedule)\s+(?:a\s+)?(?:calendar\s+)?event\s+(.+)", re.I),
     lambda m: {"action": "add_event", "text": m.group(1).strip()}),
    # List
    (re.compile(r"(?:what(?:'s| is)\s+)?(?:on\s+)?(?:my\s+)?(?:today(?:'s)?|schedule|calendar|agenda)", re.I),
     lambda m: {"action": "list_events"}),
    (re.compile(r"(?:list|show)\s+(?:my\s+)?(?:events|reminders|timers|schedule)", re.I),
     lambda m: {"action": "list_events"}),
    # Alarm
    (re.compile(r"(?:set\s+)?(?:an?\s+)?alarm\s+(?:for\s+)?(.+)", re.I),
     lambda m: {"action": "alarm", "time": m.group(1).strip()}),
]

_MEDIA_PATTERNS = [
    (re.compile(r"(?:play|start)\s+(?:some\s+)?music", re.I),
     lambda m: {"action": "play"}),
    (re.compile(r"play\s+(.+)", re.I),
     lambda m: {"action": "play", "track": m.group(1).strip()}),
    (re.compile(r"(?:pause|stop)\s+(?:the\s+)?(?:music|song|playback)?", re.I),
     lambda m: {"action": "pause"}),
    (re.compile(r"resume\s+(?:the\s+)?(?:music|song|playback)?", re.I),
     lambda m: {"action": "resume"}),
    (re.compile(r"(?:next|skip)\s*(?:song|track)?", re.I),
     lambda m: {"action": "next"}),
    (re.compile(r"(?:previous|prev|back)\s*(?:song|track)?", re.I),
     lambda m: {"action": "previous"}),
    (re.compile(r"(?:what(?:'s| is)\s+)?(?:this\s+)?(?:currently\s+)?playing", re.I),
     lambda m: {"action": "now_playing"}),
    (re.compile(r"shuffle\s+(?:my\s+)?(?:music|songs|playlist)?", re.I),
     lambda m: {"action": "shuffle"}),
    (re.compile(r"(?:repeat|loop)\s+(?:this\s+)?(?:song|track)?", re.I),
     lambda m: {"action": "repeat"}),
]

_NEWS_WEATHER_PATTERNS = [
    # Weather
    (re.compile(r"(?:what(?:'s| is)\s+)?(?:the\s+)?weather\s*(?:in\s+(.+))?", re.I),
     lambda m: {"type": "weather", "location": m.group(1).strip() if m.group(1) else None}),
    (re.compile(r"(?:what(?:'s| is)\s+)?(?:the\s+)?temperature\s*(?:in\s+(.+))?", re.I),
     lambda m: {"type": "weather", "location": m.group(1).strip() if m.group(1) else None}),
    (re.compile(r"(?:is\s+it\s+)?(?:going\s+to\s+)?rain\s*(?:today|tomorrow)?\s*(?:in\s+(.+))?", re.I),
     lambda m: {"type": "weather", "location": m.group(1).strip() if m.group(1) else None}),
    (re.compile(r"(?:weather\s+)?forecast\s*(?:for\s+(.+))?", re.I),
     lambda m: {"type": "weather", "location": m.group(1).strip() if m.group(1) else None}),
    # News
    (re.compile(r"(?:what(?:'s| is)\s+)?(?:the\s+)?(?:latest\s+)?news\s*(?:about\s+(.+))?", re.I),
     lambda m: {"type": "news", "topic": m.group(1).strip() if m.group(1) else None}),
    (re.compile(r"(?:any\s+)?headlines?\s*(?:about\s+(.+))?", re.I),
     lambda m: {"type": "news", "topic": m.group(1).strip() if m.group(1) else None}),
    (re.compile(r"(?:what(?:'s| is)\s+)?(?:happening|going\s+on)\s*(?:in\s+(.+))?", re.I),
     lambda m: {"type": "news", "topic": m.group(1).strip() if m.group(1) else None}),
]

_TRANSLATION_PATTERNS = [
    # "hello how are you" translate to hindi / translate "hello" to hindi
    (re.compile(r'["\'](.+?)["\'].*?(?:translate|convert).*?(?:to|in(?:to)?)\s+(\w+)', re.I),
     lambda m: {"text": m.group(1).strip(), "target_language": m.group(2).strip()}),
    # translate "hello how are you" to hindi
    (re.compile(r'(?:translate|convert)\s+["\'](.+?)["\']\s+(?:to|in(?:to)?)\s+(\w+)', re.I),
     lambda m: {"text": m.group(1).strip(), "target_language": m.group(2).strip()}),
    # translate hello how are you to hindi
    (re.compile(r'(?:translate|convert)\s+(.+?)\s+(?:to|in(?:to)?)\s+(\w+)', re.I),
     lambda m: {"text": m.group(1).strip().strip('"\''), "target_language": m.group(2).strip()}),
    # how do you say hello in spanish
    (re.compile(r"(?:how\s+do\s+you\s+)?say\s+(.+?)\s+in\s+(.+)", re.I),
     lambda m: {"text": m.group(1).strip(), "target_language": m.group(2).strip()}),
    # hello in spanish
    (re.compile(r"(.+?)\s+in\s+(spanish|french|german|italian|portuguese|chinese|japanese|korean|arabic|hindi|russian|dutch|swedish|turkish|polish)", re.I),
     lambda m: {"text": m.group(1).strip(), "target_language": m.group(2).strip()}),
    # Partial: "translate to hindi" (missing text) → route to skill for prompting
    (re.compile(r"(?:translate|convert)\s+(?:to|in(?:to)?)\s+(\w+)", re.I),
     lambda m: {"text": "", "target_language": m.group(1).strip()}),
    # Bare: "translate" (missing everything) → route to skill for prompting
    (re.compile(r"^(?:translate|convert)\s*$", re.I),
     lambda m: {}),
]

_CANCEL_PATTERNS = [
    re.compile(r"^(?:cancel|stop|nevermind|never\s+mind|abort|forget\s+it)$", re.I),
]

_BYE_PATTERNS = [
    re.compile(r"^(?:bye|goodbye|good\s*bye|see\s+you|exit|quit|go\s+to\s+sleep|sleep)$", re.I),
    re.compile(r"^(?:that(?:'s| is)\s+all|i(?:'m| am)\s+done|thanks?\s+bye)$", re.I),
]


class IntentClassifier:
    """
    Regex-based intent classifier with entity extraction.

    Classifies user text into one of 9 intents using pre-compiled
    regex patterns. Extracts structured entities from capture groups.

    Priority order:
    1. CANCEL / BYE (exact match, highest priority)
    2. SYSTEM_CONTROL
    3. CALENDAR
    4. MEDIA_PLAYER
    5. TRANSLATION
    6. NEWS_WEATHER
    7. WEB_SEARCH
    8. GENERAL_CHAT (fallback)
    """

    def __init__(self):
        logger.info("IntentClassifier initialized (regex-only, 9 intents)")

    def classify(self, text: str) -> IntentResult:
        """
        Classify user text into an intent with entity extraction.

        Args:
            text: User's spoken text.

        Returns:
            IntentResult with intent, confidence, entities, and raw_text.
        """
        if not text or not text.strip():
            return IntentResult(Intent.GENERAL_CHAT, 0.0, {}, "")

        text = text.strip()

        # 1. High-priority exact matches (CANCEL, BYE)
        for pattern in _CANCEL_PATTERNS:
            if pattern.match(text):
                return IntentResult(Intent.CANCEL, 1.0, {}, text)

        for pattern in _BYE_PATTERNS:
            if pattern.match(text):
                return IntentResult(Intent.BYE, 1.0, {}, text)

        # 2. Pattern-matched intents (order matters!)
        intent_groups = [
            (Intent.SYSTEM_CONTROL, _SYSTEM_CONTROL_PATTERNS),
            (Intent.CALENDAR,       _CALENDAR_PATTERNS),
            (Intent.MEDIA_PLAYER,   _MEDIA_PATTERNS),
            (Intent.TRANSLATION,    _TRANSLATION_PATTERNS),
            (Intent.NEWS_WEATHER,   _NEWS_WEATHER_PATTERNS),
            (Intent.WEB_SEARCH,     _WEB_SEARCH_PATTERNS),
        ]

        for intent, patterns in intent_groups:
            for pattern, extractor in patterns:
                match = pattern.search(text)
                if match:
                    try:
                        entities = extractor(match)
                    except Exception:
                        entities = {}
                    return IntentResult(intent, 0.85, entities, text)

        # 3. Fallback
        return IntentResult(Intent.GENERAL_CHAT, 0.5, {}, text)

    def get_status(self) -> dict:
        """Get classifier status."""
        return {
            "engine": "regex",
            "intents": [i.value for i in Intent],
            "total_intents": len(Intent),
        }
