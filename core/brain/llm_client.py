"""
HIK — Regex-based response engine.
Generates natural language responses using pattern matching.
No APIs, no LLMs — purely offline.

Architecture:
- _RESPONSE_PATTERNS: list of (compiled_regex, response) pairs
- try_respond(): strict matching (re.match) — used by two-pass router
  to check if the engine can answer locally before web search
- generate(): flexible matching (re.search) — used for GENERAL_CHAT
  fallback where loose matching is acceptable
"""

import re
import random
import datetime
from typing import Optional, List

from utils.logger import get_logger

logger = get_logger(__name__)


# ─── Response Patterns ───
# Each entry: (compiled regex, response generator function or list of responses)
#
# IMPORTANT: All patterns should use \b word boundaries and be as specific
# as possible to avoid false positives. The two-pass router calls try_respond()
# with re.match() (anchored at start), so patterns with leading optional groups
# like (?:what is\s+)? will correctly match "what is the time" but NOT
# "tell me about time travel" (which starts with "tell", not "what").

_RESPONSE_PATTERNS = [
    # ─── Greetings ───
    (re.compile(r"^(?:hi|hello|hey|greetings|howdy|hiya|yo)(?:\s|!|\.)*$", re.I),
     ["Hello! How can I help you?",
      "Hey there! What can I do for you?",
      "Hi! I'm HIK, your voice assistant. What do you need?",
      "Hello! Ready to help!"]),

    (re.compile(r"(?:good\s+)?morning\b", re.I),
     lambda: f"Good morning! It's {datetime.datetime.now().strftime('%I:%M %p')}. How can I help?"),

    (re.compile(r"(?:good\s+)?afternoon\b", re.I),
     lambda: f"Good afternoon! It's {datetime.datetime.now().strftime('%I:%M %p')}. What do you need?"),

    (re.compile(r"(?:good\s+)?evening\b", re.I),
     lambda: f"Good evening! It's {datetime.datetime.now().strftime('%I:%M %p')}. How can I help?"),

    (re.compile(r"(?:good\s*)?night\b", re.I),
     ["Good night! Sleep well.", "Good night! See you tomorrow.", "Night night! Take care."]),

    # ─── Time & Date ───
    (re.compile(r"(?:(?:can you |please |could you )?(?:tell me )?)?(?:what(?:'s| is)\s+)?(?:the\s+)?(?:current\s+)?time\b(?:\s+(?:right\s+)?now)?", re.I),
     lambda: f"It's {datetime.datetime.now().strftime('%I:%M %p')}."),

    (re.compile(r"(?:(?:can you |please )?(?:tell me )?)?(?:what(?:'s| is)\s+)?(?:the\s+)?(?:today(?:'s)?|current\s+)?date\b", re.I),
     lambda: f"Today is {datetime.datetime.now().strftime('%A, %B %d, %Y')}."),

    (re.compile(r"(?:(?:can you |please )?(?:tell me )?)?what\s+day\s+(?:is\s+)?(?:it\s+)?(?:today)?", re.I),
     lambda: f"Today is {datetime.datetime.now().strftime('%A')}."),

    (re.compile(r"(?:(?:can you |please )?(?:tell me )?)?what\s+(?:month|year)\s+(?:is\s+)?(?:it)?", re.I),
     lambda: f"It's {datetime.datetime.now().strftime('%B %Y')}."),

    # ─── Identity ───
    (re.compile(r"(?:what(?:'s| is)\s+)?your\s+name\b", re.I),
     ["I'm HIK, your voice assistant!",
      "My name is HIK. I'm here to help!"]),

    (re.compile(r"who\s+are\s+you\b", re.I),
     ["I'm HIK — a cross-platform voice assistant that works offline and online!",
      "I'm HIK, your personal voice assistant. No internet needed for most features!"]),

    (re.compile(r"who\s+(?:made|created|built|developed)\s+you\b", re.I),
     ["I was built as a capstone project. I'm a privacy-first voice assistant!",
      "I was created as a B.Tech capstone project — built with love and Python!"]),

    # ─── How are you ───
    (re.compile(r"how\s+are\s+you\b", re.I),
     ["I'm doing great! Thanks for asking. How can I help?",
      "I'm running smoothly! What can I do for you?",
      "All systems are go! What do you need?"]),

    (re.compile(r"what(?:'s| is)\s+up\b", re.I),
     ["Not much! Just waiting for your commands. What do you need?",
      "Hey! Ready and listening. What can I help with?"]),

    # ─── Thank you ───
    (re.compile(r"\b(?:thank(?:s| you)|thx|cheers)\b", re.I),
     ["You're welcome!",
      "Happy to help!",
      "Anytime!",
      "No problem at all!",
      "Glad I could help!"]),

    # ─── Jokes ───
    (re.compile(r"(?:tell\s+me\s+)?(?:a\s+)?\bjoke\b", re.I),
     ["Why do programmers prefer dark mode? Because light attracts bugs!",
      "Why was the computer cold? It left its Windows open!",
      "What's a computer's favorite snack? Microchips!",
      "Why did the developer go broke? Because he used up all his cache!",
      "I would tell you a UDP joke, but you might not get it.",
      "There are only 10 types of people — those who understand binary and those who don't.",
      "Why do Java developers wear glasses? Because they can't C#!",
      "A SQL query walks into a bar, walks up to two tables and asks... Can I join you?",
      "Why did the function fail? It didn't return anything meaningful, just like me sometimes!",
      "What did the router say to the doctor? It hurts when IP."]),

    # ─── Compliments ───
    (re.compile(r"you(?:'re| are)\s+(?:great|awesome|amazing|cool|smart|helpful|the\s+best)\b", re.I),
     ["Thank you! That means a lot!",
      "Aww, you're too kind!",
      "Thanks! I try my best."]),

    # ─── Capabilities ───
    (re.compile(r"(?:what\s+can\s+you\s+do|^help$|what\s+are\s+your\s+(?:features|capabilities))", re.I),
     ["I can open apps, control volume and brightness, set timers, search the web, "
      "play music, check weather, translate text, and much more! Just ask.",
      "Here's what I can do: system controls, web search, timers, reminders, "
      "media playback, weather, news, and translation. Try saying 'open Chrome' or 'set a timer for 5 minutes'."]),

    # ─── Math (basic) — supports integers and decimals ───
    (re.compile(r"(?:what(?:'s| is)\s+)?(\d+\.?\d*)\s*([+\-*/x×÷])\s*(\d+\.?\d*)", re.I),
     lambda m: _do_math(m)),

    # ─── Emotional ───
    (re.compile(r"i(?:'m| am)\s+(?:feeling\s+)?(?:sad|depressed|unhappy|down|lonely)\b", re.I),
     ["I'm sorry to hear that. Remember, it's okay to feel this way. Take it easy.",
      "I hope you feel better soon. Would you like me to play some music?",
      "Sending you good vibes! Take a break and do something you enjoy."]),

    (re.compile(r"i(?:'m| am)\s+(?:feeling\s+)?(?:happy|great|excited|good|fantastic|wonderful)\b", re.I),
     ["That's wonderful to hear! Keep the good vibes going!",
      "Awesome! Glad you're feeling great.",
      "That makes me happy too! What can I help you with?"]),

    (re.compile(r"i(?:'m| am)\s+(?:feeling\s+)?(?:bored|boring)\b", re.I),
     ["How about I tell you a joke? Or I could search for something interesting!",
      "Bored? Try saying 'tell me a joke' or 'play some music'!",
      "Let me help with that! Want to hear the latest news?"]),

    # ─── Conversational follow-ups ───
    # "i'm fine", "i am okay", "i'm well", "i'm alright", "i'm not bad"
    (re.compile(r"i(?:'m| am)\s+(?:doing\s+)?(?:fine|okay|ok|well|alright|not\s+bad|good|great)", re.I),
     ["Great to hear! How can I help you today?",
      "Glad you're doing well! What can I do for you?",
      "Good to know! Anything I can help with?"]),

    # "how about you", "and you", "what about you", "you?"
    (re.compile(r"(?:how\s+about\s+you|and\s+you|what\s+about\s+you|you\??)$", re.I),
     ["I'm always running at 100%! What can I do for you?",
      "I'm doing great, thanks for asking! Need any help?",
      "All systems optimal! How can I assist you?"]),

    # "nothing" / "nothing much" / "not much" / "nm"
    (re.compile(r"^(?:nothing(?:\s+much)?|not\s+much|nm|nah|nope)[\s!.]*$", re.I),
     ["Alright! Let me know when you need something.",
      "No worries! I'm here whenever you need me.",
      "Okay! Just say the word if you need anything."]),

    # Laughter: "haha", "lol", "haha nice", "lol that's funny"
    (re.compile(r"^(?:ha(?:ha)+|lol|lmao|rofl|hehe+)[\s!.]*", re.I),
     ["Haha glad you liked that! 😄 Anything else?",
      "😄 Need anything else?",
      "Glad I could make you smile! What's next?"]),

    # "okay" / "ok" / "sure" / "alright" / "got it" / "cool" / "nice"
    (re.compile(r"^(?:okay|ok|sure|alright|got\s+it|cool|nice|right|yep|yup|yeah|yes|no|nope|hm+|hmm+|ah+|oh+)[\s!.]*$", re.I),
     ["Anything else I can help with?",
      "Let me know if you need anything!",
      "I'm here if you need me!"]),

    # "same" / "me too" / "same here"
    (re.compile(r"^(?:same(?:\s+here)?|me\s+too|likewise|ditto)[\s!.]*$", re.I),
     ["Great minds think alike! What can I help you with?",
      "Nice! Anything I can do for you?"]),

    # "you too" / "take care"
    (re.compile(r"^(?:you\s+too|take\s+care|have\s+a\s+(?:good|nice|great)\s+(?:day|night|one))[\s!.]*$", re.I),
     ["Thanks! You too! 😊",
      "Thank you! Have a great one!",
      "That's sweet, thanks!"]),

    # "what should i do" / "i'm bored what to do" / "suggest something"
    (re.compile(r"(?:what\s+(?:should|can|do)\s+i\s+do|suggest\s+something|any\s+suggestions)", re.I),
     ["Try saying 'tell me a joke', 'play music', or 'what's the weather'!",
      "How about checking the news? Say 'latest news'. Or I can tell you a joke!",
      "You could ask me the time, weather, set a timer, or just say 'tell me a joke'!"]),

    # "who cares" / "whatever" / "i don't care" / "doesn't matter"
    (re.compile(r"(?:who\s+cares|whatever|i\s+don'?t\s+(?:care|mind)|doesn'?t\s+matter)", re.I),
     ["Fair enough! I'm here if you need anything.",
      "Alright! Just let me know when I can help."]),

    # ─── Fun ───
    (re.compile(r"(?:flip\s+)?(?:a\s+)?\bcoin\b\s*$", re.I),
     lambda: f"I flipped a coin and got... {random.choice(['Heads', 'Tails'])}!"),

    (re.compile(r"(?:roll\s+)?(?:a\s+)?(?:\bdice\b|\bdie\b)\s*$", re.I),
     lambda: f"I rolled a {random.randint(1, 6)}!"),

    (re.compile(r"(?:pick\s+)?(?:a\s+)?(?:random\s+)?number\s+(?:between|from)\s+(\d+)\s+(?:and|to)\s+(\d+)", re.I),
     lambda m: f"I picked {random.randint(int(m.group(1)), int(m.group(2)))}!"),

    # ─── Goodbye (but not the BYE intent) ───
    (re.compile(r"see\s+you\s+later\b", re.I),
     ["See you later! Have a great day.",
      "Catch you later! Take care."]),
]


def _do_math(match) -> str:
    """Simple calculator for basic math."""
    try:
        a = float(match.group(1))
        op = match.group(2)
        b = float(match.group(3))

        if op in ('+',):
            result = a + b
        elif op in ('-',):
            result = a - b
        elif op in ('*', 'x', '×'):
            result = a * b
        elif op in ('/', '÷'):
            if b == 0:
                return "I can't divide by zero!"
            result = a / b
        else:
            return "I'm not sure how to calculate that."

        # Guard against absurdly large results
        if abs(result) > 1e15:
            return f"That's approximately {result:.2e}."

        # Format nicely
        if result == int(result):
            return f"That's {int(result)}."
        else:
            return f"That's {result:.2f}."
    except (OverflowError, ValueError):
        return "That number is too large for me to calculate."


# ─── Generic Fallback Responses ───

_FALLBACK_RESPONSES = [
    "I'm not sure I understand. You can say 'help' to see what I can do.",
    "I didn't quite get that. Try asking about the time, weather, or say 'open Chrome'.",
    "Hmm, I'm not sure how to help with that. Want me to search the web for it?",
    "I couldn't understand that. Try rephrasing or say 'help' for a list of commands.",
    "That's beyond my current abilities. Want me to look it up online?",
]


class LLMClient:
    """
    Regex-based response engine (no API keys needed).

    Two matching modes:
    - try_respond(text): STRICT — uses re.match() (pattern must match from
      the start of the text). Used by the two-pass router to check if a
      question can be answered locally before falling through to web search.
    - generate(text): FLEXIBLE — uses re.search() (pattern can match anywhere).
      Used for GENERAL_CHAT where the intent is already classified as
      conversational and loose matching is acceptable.

    This design avoids hardcoded exclusion lists in the intent classifier.
    """

    def __init__(self):
        logger.info("LLMClient initialized (regex engine, 0 API keys)")

    def try_respond(self, user_message: str) -> Optional[str]:
        """
        Try to match user message against known patterns (STRICT mode).

        Uses re.match() — the pattern must match from the beginning of the
        text. This prevents false positives like "what is coin" triggering
        the coin-flip pattern, because "what" doesn't match "(?:flip )?coin".

        Returns:
            The response string if a pattern matches, or None if no pattern
            matches. This lets the router decide whether to use a local
            answer or hand off to web search / other skills.
        """
        if not user_message or not user_message.strip():
            return None
        return self._match_pattern(user_message.strip(), strict=True)

    def generate(self, user_message: str, context: Optional[List[dict]] = None) -> str:
        """
        Generate a response using regex pattern matching (FLEXIBLE mode).

        Uses re.search() for broader matching coverage. Only called for
        GENERAL_CHAT intents where the message has already been classified
        as non-skill-routable.

        Args:
            user_message: The user's text input.
            context: Optional conversation context (unused in regex mode).

        Returns:
            Generated response string.
        """
        if not user_message or not user_message.strip():
            return random.choice(_FALLBACK_RESPONSES)

        result = self._match_pattern(user_message.strip(), strict=False)
        return result if result else random.choice(_FALLBACK_RESPONSES)

    def _match_pattern(self, text: str, strict: bool = False) -> Optional[str]:
        """
        Try each response pattern against the text.

        Args:
            text: User's text input (stripped).
            strict: If True, use re.match() (pattern must start at position 0).
                    If False, use re.search() (pattern can match anywhere).

        Returns:
            Matched response string, or None if no pattern matches.
        """
        for pattern, response in _RESPONSE_PATTERNS:
            match = pattern.match(text) if strict else pattern.search(text)
            if match:
                if isinstance(response, list):
                    return random.choice(response)
                elif callable(response):
                    try:
                        # Check if lambda expects a match argument
                        import inspect
                        params = inspect.signature(response).parameters
                        if params:
                            return str(response(match))
                        else:
                            return str(response())
                    except Exception as e:
                        logger.debug(f"Response generator error: {e}")
                        continue
                else:
                    return str(response)
        return None

    def get_quota_status(self) -> dict:
        """No quotas — regex is unlimited."""
        return {
            "engine": "regex",
            "api_keys_required": 0,
            "quota": "unlimited",
            "patterns": len(_RESPONSE_PATTERNS),
        }
