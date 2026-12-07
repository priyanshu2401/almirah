"""Today's weather from Open-Meteo (free, no API key).

https://open-meteo.com/en/docs
"""
from __future__ import annotations

import json
import logging
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

API_URL = "https://api.open-meteo.com/v1/forecast"
CACHE_SECONDS = 30 * 60

# WMO weather codes used by Open-Meteo, grouped into plain words.
WEATHER_CODES = [
    ({0}, "clear"),
    ({1, 2}, "partly cloudy"),
    ({3}, "overcast"),
    ({45, 48}, "foggy"),
    ({51, 53, 55, 56, 57}, "drizzly"),
    ({61, 63, 65, 66, 67, 80, 81, 82}, "rainy"),
    ({71, 73, 75, 77, 85, 86}, "snowy"),
    ({95, 96, 99}, "stormy"),
]


def describe_code(code) -> str:
    for codes, words in WEATHER_CODES:
        if code in codes:
            return words
    return ""


def _fetch(lat: float, lon: float) -> dict:
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,apparent_temperature,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
        "timezone": settings.TIME_ZONE,
        "forecast_days": 1,
    }
    url = f"{API_URL}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=6) as res:
        return json.loads(res.read().decode())


def parse(data: dict) -> dict:
    """Turn an Open-Meteo response into the small summary the app uses."""
    current = data.get("current", {})
    daily = data.get("daily", {})

    def first(key):
        values = daily.get(key) or [None]
        return values[0]

    temp = current.get("temperature_2m")
    feels = current.get("apparent_temperature", temp)
    high, low = first("temperature_2m_max"), first("temperature_2m_min")
    rain = first("precipitation_probability_max") or 0
    code = current.get("weather_code", first("weather_code"))
    return {
        "city": settings.WEATHER_CITY,
        "temp": round(temp) if temp is not None else None,
        "feels_like": round(feels) if feels is not None else None,
        "high": round(high) if high is not None else None,
        "low": round(low) if low is not None else None,
        "rain_chance": int(rain),
        "summary": describe_code(code),
    }


def get_today() -> dict | None:
    """Return today's weather summary, or None if it can't be fetched."""
    lat, lon = settings.WEATHER_LAT, settings.WEATHER_LON
    key = f"weather:{lat:.3f}:{lon:.3f}"
    cached = cache.get(key)
    if cached:
        return cached
    try:
        weather = parse(_fetch(lat, lon))
    except Exception as exc:  # offline, timeout, unexpected response
        logger.warning("Weather lookup failed: %s", exc)
        return None
    if weather["temp"] is None and weather["high"] is None:
        return None
    cache.set(key, weather, CACHE_SECONDS)
    return weather
