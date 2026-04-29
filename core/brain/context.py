"""
HIK — Sliding-window conversation context manager.
Keeps track of recent messages for multi-turn conversations.
"""

from collections import deque
from typing import List, Dict, Optional

from utils.logger import get_logger
from utils.helpers import get_config

logger = get_logger(__name__)


class ContextManager:
    """
    Sliding-window conversation context.

    Maintains a deque of the last N messages (user + assistant) for
    multi-turn conversation awareness.

    Features:
    - Configurable window size (default: 10 messages)
    - User and assistant message tracking
    - Formatted context export
    - Clear/reset support
    """

    def __init__(self):
        self._window_size = get_config("memory.context_window_size", 10)
        self._messages = deque(maxlen=self._window_size)
        self._turn_count = 0

        logger.info(f"ContextManager initialized — window_size={self._window_size}")

    @property
    def message_count(self) -> int:
        """Number of messages currently in context."""
        return len(self._messages)

    @property
    def turn_count(self) -> int:
        """Total turns in this session (not just in window)."""
        return self._turn_count

    def add_user_message(self, text: str):
        """
        Add a user message to the context.

        Args:
            text: User's spoken text.
        """
        self._messages.append({
            "role": "user",
            "content": text.strip(),
        })
        self._turn_count += 1
        logger.debug(f"Context: +user message (total={self.message_count})")

    def add_assistant_message(self, text: str):
        """
        Add an assistant response to the context.

        Args:
            text: Assistant's response text.
        """
        self._messages.append({
            "role": "assistant",
            "content": text.strip(),
        })
        logger.debug(f"Context: +assistant message (total={self.message_count})")

    def get_context_for_llm(self) -> List[Dict[str, str]]:
        """
        Get the current context as a list of message dicts.

        Returns:
            List of {"role": "user"|"assistant", "content": "..."} dicts.
        """
        return list(self._messages)

    def get_last_user_message(self) -> Optional[str]:
        """Get the most recent user message."""
        for msg in reversed(self._messages):
            if msg["role"] == "user":
                return msg["content"]
        return None

    def get_last_assistant_message(self) -> Optional[str]:
        """Get the most recent assistant response."""
        for msg in reversed(self._messages):
            if msg["role"] == "assistant":
                return msg["content"]
        return None

    def get_formatted_context(self) -> str:
        """
        Get context as a formatted string for display/debugging.

        Returns:
            Multi-line string showing the conversation.
        """
        lines = []
        for msg in self._messages:
            role = "You" if msg["role"] == "user" else "HIK"
            lines.append(f"{role}: {msg['content']}")
        return "\n".join(lines)

    def clear(self):
        """Clear all context messages."""
        self._messages.clear()
        logger.debug("Context cleared")

    def reset(self):
        """Full reset — clears messages and turn counter."""
        self._messages.clear()
        self._turn_count = 0
        logger.info("Context fully reset")

    def get_status(self) -> dict:
        """Get context manager status."""
        return {
            "message_count": self.message_count,
            "window_size": self._window_size,
            "turn_count": self._turn_count,
        }
