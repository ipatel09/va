"""
HIK — Custom exceptions and safe error handling.
Provides typed exceptions for each subsystem and a safe_execute wrapper.
"""

import sys
import traceback
from typing import Callable, Any, Optional

from utils.logger import get_logger

logger = get_logger(__name__)


# ─── Custom Exception Classes ───

class HIKError(Exception):
    """Base exception for all HIK errors."""

    def __init__(self, message: str, recoverable: bool = True):
        super().__init__(message)
        self.recoverable = recoverable


class AudioError(HIKError):
    """Raised for microphone, playback, or audio processing failures."""
    pass


class STTError(HIKError):
    """Raised when speech-to-text transcription fails."""
    pass


class TTSError(HIKError):
    """Raised when text-to-speech synthesis fails."""
    pass


class SkillError(HIKError):
    """Raised when a skill execution fails."""
    pass


class NetworkError(HIKError):
    """Raised for network connectivity issues."""
    pass


class ConfigError(HIKError):
    """Raised for configuration loading/parsing issues."""
    pass


# ─── Safe Execution Wrapper ───

def safe_execute(
    func: Callable,
    *args,
    error_message: str = "An error occurred",
    default: Any = None,
    reraise: bool = False,
    **kwargs,
) -> Any:
    """
    Execute a function with comprehensive error handling.

    Args:
        func: Function to execute.
        *args: Positional arguments for func.
        error_message: User-friendly error message for logging.
        default: Value to return on failure.
        reraise: If True, re-raise the exception after logging.
        **kwargs: Keyword arguments for func.

    Returns:
        Function result on success, or default on failure.
    """
    try:
        return func(*args, **kwargs)
    except HIKError as e:
        logger.error(f"{error_message}: {e}")
        if reraise:
            raise
        return default
    except Exception as e:
        logger.error(f"{error_message}: {type(e).__name__}: {e}")
        logger.debug(traceback.format_exc())
        if reraise:
            raise
        return default


# ─── Global Exception Hook ───

def install_global_exception_hook():
    """
    Install a global exception handler that catches unhandled exceptions.
    Prevents silent crashes — logs the error and keeps the assistant alive.
    """
    original_hook = sys.excepthook

    def _global_handler(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            # Let Ctrl+C work normally
            original_hook(exc_type, exc_value, exc_tb)
            return

        logger.critical(
            f"Unhandled exception: {exc_type.__name__}: {exc_value}\n"
            f"{''.join(traceback.format_tb(exc_tb))}"
        )

    sys.excepthook = _global_handler
    logger.debug("Global exception hook installed")


def format_error_for_user(error: Exception) -> str:
    """
    Convert an exception into a user-friendly spoken message.

    Args:
        error: The exception to format.

    Returns:
        A natural language error message suitable for TTS.
    """
    if isinstance(error, AudioError):
        return "I'm having trouble with the microphone. Please check your audio settings."
    elif isinstance(error, STTError):
        return "I didn't catch that. Could you say it again?"
    elif isinstance(error, TTSError):
        return "I had trouble speaking. Let me try again."
    elif isinstance(error, SkillError):
        return "I couldn't complete that action. Would you like to try something else?"
    elif isinstance(error, NetworkError):
        return "I'm having trouble connecting to the internet."
    elif isinstance(error, ConfigError):
        return "There's a configuration issue. Please check the settings."
    else:
        return "Something went wrong. Please try again."
