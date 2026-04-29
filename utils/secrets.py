"""
HIK — Secure secret management.
Uses OS keychain (Keyring) with .env file fallback.
No API keys are required — this module is for optional future use.
"""

import os
from pathlib import Path
from typing import Optional

from utils.logger import get_logger

logger = get_logger(__name__)


def _load_dotenv():
    """Load environment variables from .env file."""
    try:
        from dotenv import load_dotenv
        env_path = Path(__file__).resolve().parent.parent / "config" / ".env"
        if env_path.exists():
            load_dotenv(env_path)
            logger.debug(f"Loaded .env from {env_path}")
        else:
            # Try .env.example as fallback
            example_path = env_path.with_suffix(".env.example")
            if example_path.exists():
                load_dotenv(example_path)
    except ImportError:
        logger.debug("python-dotenv not installed, skipping .env loading")


# Load .env on module import
_load_dotenv()


def get_secret(key: str) -> Optional[str]:
    """
    Get a secret value from the environment or OS keychain.

    Priority:
    1. Environment variable (from .env or system)
    2. OS keychain via keyring library
    3. None

    Args:
        key: Secret name (e.g., "GEMINI_API_KEY").

    Returns:
        Secret value or None if not found.
    """
    # 1. Check environment variable
    value = os.environ.get(key)
    if value and value.strip() and not value.startswith("your_"):
        return value.strip()

    # 2. Try OS keychain
    try:
        import keyring
        value = keyring.get_password("hik-assistant", key)
        if value:
            return value
    except ImportError:
        pass
    except Exception as e:
        logger.debug(f"Keychain lookup failed for {key}: {e}")

    return None


def set_secret(key: str, value: str) -> bool:
    """
    Store a secret in the OS keychain.

    Args:
        key: Secret name.
        value: Secret value.

    Returns:
        True if stored successfully.
    """
    try:
        import keyring
        keyring.set_password("hik-assistant", key, value)
        logger.info(f"Secret '{key}' stored in OS keychain")
        return True
    except ImportError:
        logger.warning("keyring not installed — cannot store in OS keychain")
        return False
    except Exception as e:
        logger.error(f"Failed to store secret '{key}': {e}")
        return False


def delete_secret(key: str) -> bool:
    """
    Delete a secret from the OS keychain.

    Args:
        key: Secret name.

    Returns:
        True if deleted successfully.
    """
    try:
        import keyring
        keyring.delete_password("hik-assistant", key)
        logger.info(f"Secret '{key}' deleted from OS keychain")
        return True
    except ImportError:
        return False
    except Exception as e:
        logger.debug(f"Failed to delete secret '{key}': {e}")
        return False
