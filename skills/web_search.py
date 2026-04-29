"""
HIK — Web Search skill.
Uses DuckDuckGo for free, no-API-key web search.
Includes timeout and rate-limit handling.
"""

from skills.base_skill import BaseSkill
from core.brain.intent_classifier import IntentResult
from utils.logger import get_logger

logger = get_logger(__name__)


class WebSearchSkill(BaseSkill):
    """Web search via DuckDuckGo — free, no API key required."""

    def __init__(self):
        super().__init__(name="web_search", offline_capable=False)

    def execute(self, intent_result: IntentResult) -> str:
        query = intent_result.entities.get("query", intent_result.raw_text)

        if not query or not query.strip():
            return "What would you like me to search for?"

        query = query.strip()

        try:
            # Use the renamed 'ddgs' package first, fall back to old package
            try:
                from ddgs import DDGS
            except ImportError:
                from duckduckgo_search import DDGS

            with DDGS() as ddgs:
                results = list(ddgs.text(query, max_results=3))

            if not results:
                return f"I couldn't find any results for '{query}'."

            # Format top results for voice
            parts = [f"Here's what I found for '{query}':"]
            for i, r in enumerate(results[:2], 1):
                title = r.get("title", "")
                body = r.get("body", "")
                # Truncate for voice output
                if body and len(body) > 150:
                    body = body[:150] + "..."
                parts.append(f"{i}. {title}. {body}")

            return " ".join(parts)

        except ImportError:
            logger.error("ddgs not installed — pip install ddgs")
            return "Web search is not available. Please install ddgs."
        except Exception as e:
            err_str = str(e).lower()
            if "ratelimit" in err_str or "429" in err_str:
                logger.warning("DuckDuckGo rate limited")
                return "The search service is busy right now. Please try again in a moment."
            if "timeout" in err_str:
                logger.warning("DuckDuckGo timed out")
                return "The search is taking too long. Please try again."
            logger.error(f"Web search failed: {e}")
            return f"I couldn't complete the search for '{query}'. Please try again."
