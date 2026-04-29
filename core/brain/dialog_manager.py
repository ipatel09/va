"""
HIK — Dialog Manager (central conversation orchestrator).
Receives user text, classifies intent, routes to skills or regex engine,
and returns the response.
"""

import datetime
from typing import Optional, Callable, Dict

from core.brain.intent_classifier import IntentClassifier, Intent, IntentResult
from core.brain.llm_client import LLMClient
from core.brain.context import ContextManager
from core.brain.memory import VectorMemory
from utils.logger import get_logger
from utils.helpers import load_prompts

logger = get_logger(__name__)


class DialogManager:
    """
    Central conversation orchestrator.

    Flow: user text → classify intent → route to skill handler or regex
          engine → store in context → optionally store in memory → response

    Features:
    - Intent-based skill routing
    - Regex response fallback
    - Conversation context tracking
    - Long-term vector memory
    - Online/offline awareness
    - Skill registration API
    """

    def __init__(self):
        self._classifier = IntentClassifier()
        self._llm = LLMClient()
        self._context = ContextManager()
        self._memory = VectorMemory()
        self._prompts = load_prompts()

        # Intent → skill handler mapping
        self._skill_handlers = {}  # type: Dict[Intent, Callable]

        # Online-only intents (gracefully degraded when offline)
        self._online_intents = {
            Intent.WEB_SEARCH,
            Intent.NEWS_WEATHER,
        }

        self._is_online = True
        self._last_intent_result = None  # Exposed for pipeline BYE check

        logger.info("DialogManager initialized")

    def register_skill(self, intent: Intent, handler: Callable) -> None:
        """
        Register a skill handler for an intent.

        Args:
            intent: The intent this handler responds to.
            handler: Async or sync function(IntentResult) → str.
        """
        self._skill_handlers[intent] = handler
        logger.info(f"Skill registered: {intent.value}")

    def set_online(self, is_online: bool) -> None:
        """Update online/offline status."""
        self._is_online = is_online

    # Maximum input length before truncation (prevents memory bloat)
    _MAX_INPUT_LENGTH = 500

    def process(self, user_text: str) -> str:
        """
        Process user text and generate a response.

        Args:
            user_text: The user's spoken/typed text.

        Returns:
            Response string.
        """
        if not user_text or not user_text.strip():
            return "I didn't catch that. Could you say it again?"

        user_text = user_text.strip()

        # ─── Input validation ───
        # Reject pure punctuation / garbage from STT hallucinations
        import re
        if not re.search(r'[a-zA-Z0-9]', user_text):
            logger.debug(f"Garbage input rejected: '{user_text[:30]}'")
            return "I didn't catch that. Could you say it again?"

        # Truncate excessively long inputs (STT hallucinations / overflow)
        if len(user_text) > self._MAX_INPUT_LENGTH:
            logger.warning(f"Input truncated from {len(user_text)} to {self._MAX_INPUT_LENGTH} chars")
            user_text = user_text[:self._MAX_INPUT_LENGTH]

        # Add to context
        self._context.add_user_message(user_text)

        # Classify intent
        intent_result = self._classifier.classify(user_text)

        # ─── Context-aware follow-up ───
        # If classified as GENERAL_CHAT but previous intent was a skill,
        # check if this looks like a follow-up ("in surat?", "what about mumbai?")
        if intent_result.intent == Intent.GENERAL_CHAT and self._last_intent_result:
            followup = self._try_context_followup(user_text, self._last_intent_result)
            if followup:
                intent_result = followup

        self._last_intent_result = intent_result
        logger.info(f"Intent: {intent_result}")

        # Route to handler
        response = self._route(intent_result)

        # Add response to context
        self._context.add_assistant_message(response)

        # Store meaningful interactions in memory
        self._try_store_memory(user_text, response, intent_result)

        return response

    @property
    def last_intent_result(self) -> Optional[IntentResult]:
        """Last classified intent result (for pipeline BYE/CANCEL checks)."""
        return self._last_intent_result

    def _try_context_followup(self, text: str, prev: IntentResult) -> Optional[IntentResult]:
        """
        Check if user text is a follow-up to the previous intent.

        Handles patterns like:
        - "in surat?" after weather → weather in surat
        - "what about mumbai?" after weather → weather in mumbai
        - "and delhi?" after weather → weather in delhi
        - "how about french?" after translation → translate to french

        Returns:
            A new IntentResult with updated entities if this is a follow-up,
            or None if it's not a recognizable follow-up.
        """
        import re

        # Only apply to skill intents (not general_chat, cancel, bye)
        skip = {Intent.GENERAL_CHAT, Intent.CANCEL, Intent.BYE}
        if prev.intent in skip:
            return None

        # Extract the follow-up subject
        # "in surat?" → "surat"
        # "what about mumbai?" → "mumbai"
        # "and delhi?" → "delhi"
        # "how about french?" → "french"
        followup_match = re.match(
            r"^(?:(?:what|how)\s+about\s+|(?:and\s+)?(?:in|for|about)\s+|and\s+)(.+?)[\s?.!]*$",
            text, re.I
        )
        if not followup_match:
            return None

        subject = followup_match.group(1).strip()
        if not subject:
            return None

        logger.info(f"Context follow-up detected: '{text}' → subject='{subject}' (prev={prev.intent.value})")

        # Rebuild entities based on previous intent type
        new_entities = dict(prev.entities)

        if prev.intent == Intent.NEWS_WEATHER:
            entity_type = new_entities.get("type", "weather")
            if entity_type == "weather":
                new_entities["location"] = subject
            else:
                new_entities["topic"] = subject

        elif prev.intent == Intent.TRANSLATION:
            new_entities["target_language"] = subject

        elif prev.intent == Intent.WEB_SEARCH:
            new_entities["query"] = subject

        elif prev.intent == Intent.SYSTEM_CONTROL:
            new_entities["target"] = subject

        else:
            # Generic: just pass the subject as the main entity
            return None

        return IntentResult(prev.intent, prev.confidence, new_entities, text)

    def _route(self, intent_result: IntentResult) -> str:
        """
        Route intent to the appropriate handler.

        Two-pass routing for WEB_SEARCH:
        1. Try the regex response engine first (handles time, date, identity,
           jokes, math, emotions, etc. locally with zero latency)
        2. Only if no local pattern matches, hand off to the web search skill

        This avoids hardcoded exclusion lists and works dynamically for all
        current and future regex patterns.
        """

        intent = intent_result.intent

        # ─── Special intents ───
        if intent == Intent.CANCEL:
            return self._get_prompt("error_responses.cancel_response",
                                    "Got it, cancelled.")

        if intent == Intent.BYE:
            return self._get_prompt("error_responses.bye_response",
                                    "Goodbye! Have a great day!")

        # ─── Two-pass for WEB_SEARCH: try local answer first ───
        if intent == Intent.WEB_SEARCH:
            local = self._llm.try_respond(intent_result.raw_text)
            if local:
                # Regex engine can answer this locally — no web call needed
                # Override the intent for context tracking
                self._last_intent_result = IntentResult(
                    Intent.GENERAL_CHAT,
                    intent_result.confidence,
                    intent_result.entities,
                    intent_result.raw_text,
                )
                return local

        # ─── Check online requirement ───
        if intent in self._online_intents and not self._is_online:
            return self._get_offline_message(intent)

        # ─── Try skill handler ───
        if intent in self._skill_handlers:
            try:
                handler = self._skill_handlers[intent]
                result = handler(intent_result)
                if result:
                    return str(result)
            except Exception as e:
                logger.error(f"Skill handler failed for {intent.value}: {e}")
                return self._get_prompt(
                    "error_responses.skill_fail",
                    "I couldn't complete that action. Would you like to try something else?"
                )

        # ─── Fallback to regex engine ───
        if intent == Intent.GENERAL_CHAT:
            context = self._context.get_context_for_llm()
            return self._llm.generate(intent_result.raw_text, context)

        # ─── No handler registered for this intent ───
        logger.warning(f"No handler for intent: {intent.value}")
        return self._llm.generate(intent_result.raw_text)

    def _get_offline_message(self, intent: Intent) -> str:
        """Get appropriate offline message for an intent."""
        offline_map = {
            Intent.WEB_SEARCH: "offline_responses.web_search",
            Intent.NEWS_WEATHER: "offline_responses.weather",
        }
        prompt_key = offline_map.get(intent, "offline_responses.greeting")
        default = "I need an internet connection for that. Want me to try something else?"
        return self._get_prompt(prompt_key, default)

    def _get_prompt(self, dot_path: str, default: str = "") -> str:
        """Get a prompt template by dot path."""
        keys = dot_path.split(".")
        current = self._prompts
        for key in keys:
            if isinstance(current, dict) and key in current:
                current = current[key]
            else:
                return default
        return str(current) if current else default

    def _try_store_memory(self, user_text: str, response: str, intent_result: IntentResult):
        """Store meaningful interactions in long-term memory."""
        # Only store skill interactions, not small talk
        skip_intents = {Intent.CANCEL, Intent.BYE, Intent.GENERAL_CHAT}
        if intent_result.intent in skip_intents:
            return

        try:
            combined = f"User: {user_text}\nAssistant: {response}"
            self._memory.store(
                combined,
                metadata={
                    "intent": intent_result.intent.value,
                    "timestamp": datetime.datetime.now().isoformat(),
                },
            )
        except Exception as e:
            logger.debug(f"Memory store failed: {e}")

    def get_status(self) -> dict:
        """Get dialog manager status."""
        return {
            "classifier": self._classifier.get_status(),
            "llm": self._llm.get_quota_status(),
            "context": self._context.get_status(),
            "memory": self._memory.get_status(),
            "registered_skills": [i.value for i in self._skill_handlers.keys()],
            "is_online": self._is_online,
        }

    def reset(self):
        """Reset context for a new conversation."""
        self._context.clear()
        logger.info("Dialog manager context reset")

    def cleanup(self):
        """Full cleanup — release all resources."""
        self._context.reset()
        self._memory.unload()
        logger.info("Dialog manager cleaned up")
