"""
HIK — Abstract base skill.
All skills inherit from this class and implement execute().
"""

from abc import ABC, abstractmethod
from typing import Optional

from utils.logger import get_logger
from utils.error_handler import SkillError

logger = get_logger(__name__)


class BaseSkill(ABC):
    """
    Abstract base class for all HIK skills.

    All skills must implement:
    - execute(intent_result): Process the intent and return a response

    Features:
    - safe_execute() wrapper with error isolation
    - name and is_offline_capable properties
    """

    def __init__(self, name: str, offline_capable: bool = True):
        self._name = name
        self._offline_capable = offline_capable
        logger.debug(f"Skill initialized: {name} (offline={offline_capable})")

    @property
    def name(self) -> str:
        """Skill identifier."""
        return self._name

    @property
    def is_offline_capable(self) -> bool:
        """Whether this skill works without internet."""
        return self._offline_capable

    @abstractmethod
    def execute(self, intent_result) -> str:
        """
        Execute the skill based on the classified intent.

        Args:
            intent_result: IntentResult from the classifier.

        Returns:
            Response string to speak/display.
        """
        pass

    def safe_execute(self, intent_result) -> str:
        """
        Execute with error isolation.

        Catches all exceptions and returns a user-friendly message instead
        of crashing.

        Args:
            intent_result: IntentResult from the classifier.

        Returns:
            Response string (either success or error message).
        """
        try:
            return self.execute(intent_result)
        except SkillError as e:
            logger.error(f"Skill '{self._name}' error: {e}")
            return f"I had trouble with that: {e}"
        except Exception as e:
            logger.error(f"Skill '{self._name}' unexpected error: {e}")
            return "Something went wrong. Please try again."
