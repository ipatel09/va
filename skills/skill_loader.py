"""
HIK — Skill loader and dynamic plugin system.
Discovers skill modules and registers them with the DialogManager.
Also supports custom skills from skills/custom/.
"""

import os
import importlib
from pathlib import Path
from typing import Dict, Optional

from core.brain.intent_classifier import Intent
from skills.base_skill import BaseSkill
from utils.logger import get_logger
from utils.helpers import get_project_root

logger = get_logger(__name__)


def load_all_skills() -> Dict[Intent, BaseSkill]:
    """
    Load all built-in skills and map them to intents.

    Returns:
        Dict mapping Intent → BaseSkill instance.
    """
    from skills.system_control import SystemControlSkill
    from skills.calendar_skill import CalendarSkill
    from skills.media_player import MediaPlayerSkill
    from skills.web_search import WebSearchSkill
    from skills.news_weather import NewsWeatherSkill
    from skills.translation import TranslationSkill

    skills = {
        Intent.SYSTEM_CONTROL: SystemControlSkill(),
        Intent.CALENDAR: CalendarSkill(),
        Intent.MEDIA_PLAYER: MediaPlayerSkill(),
        Intent.WEB_SEARCH: WebSearchSkill(),
        Intent.NEWS_WEATHER: NewsWeatherSkill(),
        Intent.TRANSLATION: TranslationSkill(),
    }

    logger.info(f"Loaded {len(skills)} built-in skills")
    return skills


def load_custom_skills() -> Dict[str, BaseSkill]:
    """
    Discover and load custom skills from skills/custom/.

    Each custom skill must be a .py file containing a class that:
    - Inherits from BaseSkill
    - Has a SKILL_INTENT class attribute (an Intent enum value)

    Returns:
        Dict mapping intent_name → BaseSkill instance.
    """
    custom_dir = get_project_root() / "skills" / "custom"
    custom_skills = {}

    if not custom_dir.exists():
        custom_dir.mkdir(parents=True, exist_ok=True)
        logger.debug("Created skills/custom/ directory")
        return custom_skills

    for file_path in custom_dir.glob("*.py"):
        if file_path.name.startswith("_"):
            continue

        module_name = file_path.stem
        try:
            spec = importlib.util.spec_from_file_location(
                f"skills.custom.{module_name}", str(file_path)
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            # Find classes that inherit from BaseSkill
            for attr_name in dir(module):
                attr = getattr(module, attr_name)
                if (
                    isinstance(attr, type)
                    and issubclass(attr, BaseSkill)
                    and attr is not BaseSkill
                    and hasattr(attr, "SKILL_INTENT")
                ):
                    instance = attr()
                    intent_name = getattr(attr, "SKILL_INTENT", module_name)
                    custom_skills[str(intent_name)] = instance
                    logger.info(f"Loaded custom skill: {module_name} → {intent_name}")

        except Exception as e:
            logger.error(f"Failed to load custom skill '{module_name}': {e}")

    logger.info(f"Loaded {len(custom_skills)} custom skill(s)")
    return custom_skills
