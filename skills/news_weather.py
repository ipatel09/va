"""
HIK — News & Weather skill.
Weather via Open-Meteo (free, no key). News via DuckDuckGo.
Includes timeout handling, rate-limit awareness, and location validation.
"""

import httpx

from skills.base_skill import BaseSkill
from core.brain.intent_classifier import IntentResult
from utils.logger import get_logger

logger = get_logger(__name__)

# Shared HTTP timeout (seconds)
_TIMEOUT = httpx.Timeout(10.0, connect=5.0)


class NewsWeatherSkill(BaseSkill):
    """News and weather skill — Open-Meteo + DuckDuckGo (all free)."""

    def __init__(self):
        super().__init__(name="news_weather", offline_capable=False)

    def execute(self, intent_result: IntentResult) -> str:
        entities = intent_result.entities
        query_type = entities.get("type", "weather")

        if query_type == "weather":
            location = entities.get("location")
            return self._get_weather(location)
        elif query_type == "news":
            topic = entities.get("topic")
            return self._get_news(topic)
        else:
            return "I can check the weather or get the latest news. Try 'weather in Mumbai' or 'latest news'."

    def _get_weather(self, location: str = None) -> str:
        """Get weather using Open-Meteo (free, no API key)."""
        try:
            # Step 1: Geocode location
            if not location:
                location = "New York"  # Default

            # Strip trailing punctuation (e.g., "surat?" → "surat")
            location = location.strip().rstrip("?.!,;:")

            geo_url = "https://geocoding-api.open-meteo.com/v1/search"
            geo_resp = httpx.get(
                geo_url,
                params={"name": location, "count": 3, "language": "en"},
                timeout=_TIMEOUT,
            )
            geo_resp.raise_for_status()
            geo_data = geo_resp.json()

            if not geo_data.get("results"):
                return f"I couldn't find the location '{location}'."

            # Pick best match and include country for disambiguation
            place = geo_data["results"][0]
            lat = place["latitude"]
            lon = place["longitude"]
            place_name = place.get("name", location)
            country = place.get("country", "")

            # Step 2: Get weather
            weather_url = "https://api.open-meteo.com/v1/forecast"
            weather_resp = httpx.get(
                weather_url,
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current_weather": True,
                    "temperature_unit": "celsius",
                },
                timeout=_TIMEOUT,
            )
            weather_resp.raise_for_status()
            weather_data = weather_resp.json()
            current = weather_data.get("current_weather", {})

            temp = current.get("temperature", "unknown")
            wind = current.get("windspeed", "unknown")
            code = current.get("weathercode", -1)

            condition = self._weather_code_to_text(code)

            return (
                f"Weather in {place_name}, {country}: "
                f"{temp}°C, {condition}. "
                f"Wind speed: {wind} km/h."
            )

        except httpx.TimeoutException:
            logger.warning("Weather API timed out")
            return "The weather service is taking too long to respond. Please try again."
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429:
                logger.warning("Weather API rate limited")
                return "The weather service is busy right now. Please try again in a moment."
            logger.error(f"Weather HTTP error: {e.response.status_code}")
            return "I couldn't reach the weather service right now."
        except ImportError:
            return "Weather is not available. Please install httpx: pip install httpx"
        except Exception as e:
            logger.error(f"Weather fetch failed: {e}")
            return "I couldn't get the weather right now. Please try again."

    def _get_news(self, topic: str = None) -> str:
        """Get latest news headlines via DuckDuckGo."""
        try:
            # Use the renamed 'ddgs' package first, fall back to old package
            try:
                from ddgs import DDGS
            except ImportError:
                from duckduckgo_search import DDGS

            query = topic if topic else "latest news today"

            with DDGS() as ddgs:
                results = list(ddgs.news(query, max_results=3))

            if not results:
                return "I couldn't find any news right now."

            parts = ["Here are the latest headlines:"]
            for i, r in enumerate(results[:3], 1):
                title = r.get("title", "")
                source = r.get("source", "")
                if source:
                    parts.append(f"{i}. {title} — from {source}.")
                else:
                    parts.append(f"{i}. {title}.")

            return " ".join(parts)

        except ImportError:
            return "News is not available. Please install ddgs."
        except Exception as e:
            err_str = str(e).lower()
            if "ratelimit" in err_str or "429" in err_str:
                logger.warning("News API rate limited")
                return "The news service is busy right now. Please try again in a moment."
            if "timeout" in err_str:
                logger.warning("News API timed out")
                return "The news service is taking too long. Please try again."
            logger.error(f"News fetch failed: {e}")
            return "I couldn't get the news right now."

    @staticmethod
    def _weather_code_to_text(code: int) -> str:
        """Convert WMO weather code to readable text."""
        codes = {
            0: "clear sky", 1: "mainly clear", 2: "partly cloudy",
            3: "overcast", 45: "foggy", 48: "rime fog",
            51: "light drizzle", 53: "drizzle", 55: "heavy drizzle",
            61: "light rain", 63: "rain", 65: "heavy rain",
            71: "light snow", 73: "snow", 75: "heavy snow",
            77: "snow grains", 80: "light showers", 81: "showers",
            82: "heavy showers", 85: "light snow showers", 86: "snow showers",
            95: "thunderstorm", 96: "thunderstorm with hail",
            99: "severe thunderstorm",
        }
        return codes.get(code, "unknown conditions")
