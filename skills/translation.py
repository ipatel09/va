"""
HIK — Translation skill.
Offline translation using Argos Translate (16 languages).
"""

from skills.base_skill import BaseSkill
from core.brain.intent_classifier import IntentResult
from utils.logger import get_logger

logger = get_logger(__name__)

# Language name → Argos language code mapping
_LANGUAGE_MAP = {
    "spanish": "es", "french": "fr", "german": "de",
    "italian": "it", "portuguese": "pt", "chinese": "zh",
    "japanese": "ja", "korean": "ko", "arabic": "ar",
    "hindi": "hi", "russian": "ru", "dutch": "nl",
    "swedish": "sv", "turkish": "tr", "polish": "pl",
    "english": "en",
}


class TranslationSkill(BaseSkill):
    """Offline translation using Argos Translate."""

    def __init__(self):
        super().__init__(name="translation", offline_capable=True)

    def execute(self, intent_result: IntentResult) -> str:
        entities = intent_result.entities
        text = entities.get("text", "")
        target_lang = entities.get("target_language", "")

        if not text:
            return "What would you like me to translate?"

        if not target_lang:
            return "Which language should I translate to?"

        # Resolve language code
        lang_code = _LANGUAGE_MAP.get(target_lang.lower())
        if not lang_code:
            # Try using the input directly as a code
            if len(target_lang) == 2:
                lang_code = target_lang.lower()
            else:
                available = ", ".join(sorted(_LANGUAGE_MAP.keys()))
                return f"I don't support '{target_lang}'. Available languages: {available}."

        return self._translate(text, "en", lang_code, target_lang)

    def _translate(self, text: str, source: str, target: str, target_name: str) -> str:
        """Perform translation using Argos Translate."""
        try:
            import argostranslate.package
            import argostranslate.translate

            # Check if translation package is installed
            installed = argostranslate.translate.get_installed_languages()
            source_lang = None
            target_lang = None

            for lang in installed:
                if lang.code == source:
                    source_lang = lang
                if lang.code == target:
                    target_lang = lang

            if source_lang and target_lang:
                translation = source_lang.get_translation(target_lang)
                if translation:
                    result = translation.translate(text)
                    logger.info(f"Translated '{text}' → '{result}' ({source}→{target})")
                    return f"'{text}' in {target_name} is: {result}"

            # Package not installed — try to install it
            return self._install_and_translate(text, source, target, target_name)

        except ImportError:
            logger.error("argostranslate not installed — pip install argostranslate")
            return "Translation is not available. Please install argostranslate."
        except Exception as e:
            logger.error(f"Translation failed: {e}")
            return f"I couldn't translate that to {target_name}."

    def _install_and_translate(self, text: str, source: str, target: str, target_name: str) -> str:
        """Try to download and install the needed language pack."""
        try:
            import argostranslate.package
            import argostranslate.translate

            # Suppress argostranslate's own noisy SSL error logger
            import logging
            logging.getLogger("argostranslate").setLevel(logging.WARNING)

            # Update package index
            argostranslate.package.update_package_index()
            available = argostranslate.package.get_available_packages()

            # Find matching package
            pkg = None
            for p in available:
                if p.from_code == source and p.to_code == target:
                    pkg = p
                    break

            if pkg:
                logger.info(f"Downloading language pack: {source} → {target}")
                download_path = None
                try:
                    download_path = pkg.download()
                    argostranslate.package.install_from_path(download_path)
                except Exception as dl_err:
                    # Clean up partial download to prevent corruption
                    if download_path:
                        import os
                        try:
                            os.remove(download_path)
                        except OSError:
                            pass
                    logger.error(f"Language pack download failed: {dl_err}")
                    return f"I couldn't download the {target_name} language pack. Check your internet connection."

                # Retry translation
                installed = argostranslate.translate.get_installed_languages()
                source_lang = next((l for l in installed if l.code == source), None)
                target_lang = next((l for l in installed if l.code == target), None)

                if source_lang and target_lang:
                    translation = source_lang.get_translation(target_lang)
                    if translation:
                        result = translation.translate(text)
                        return f"'{text}' in {target_name} is: {result}"

            return f"Language pack for {target_name} is not available. Please install it manually."

        except Exception as e:
            logger.error(f"Language pack installation failed: {e}")
            return f"I couldn't download the {target_name} language pack."
