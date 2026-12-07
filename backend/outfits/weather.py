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


# ---------- any place, any date (for events and trips) ----------

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_DAYS = 16  # Open-Meteo forecasts this far ahead


def _get_json(url: str, params: dict) -> dict:
    with urllib.request.urlopen(f"{url}?{urllib.parse.urlencode(params)}", timeout=8) as res:
        return json.loads(res.read().decode())


def geocode(name: str) -> dict | None:
    """Find a place by name: {"name", "label", "lat", "lon"} or None."""
    name = (name or "").strip()
    if not name:
        return None
    key = f"geo:{name.lower()}"
    cached = cache.get(key)
    if cached:
        return cached
    try:
        data = _get_json(GEOCODE_URL, {"name": name, "count": 1, "language": "en", "format": "json"})
    except Exception as exc:
        logger.warning("Place lookup failed for %r: %s", name, exc)
        raise
    results = data.get("results") or []
    if not results:
        return None
    r = results[0]
    parts = [r.get("name"), r.get("admin1") if r.get("admin1") != r.get("name") else None, r.get("country")]
    place = {
        "name": r.get("name") or name,
        "label": ", ".join(p for p in parts if p),
        "lat": r["latitude"],
        "lon": r["longitude"],
    }
    cache.set(key, place, 24 * 60 * 60)
    return place


def home_place() -> dict:
    return {
        "name": settings.WEATHER_CITY,
        "label": settings.WEATHER_CITY,
        "lat": settings.WEATHER_LAT,
        "lon": settings.WEATHER_LON,
    }


def _day_summary(city, day, high, low, rain_chance, code, source):
    if high is None or low is None:
        return None
    # Daytime feel: closer to the high than the night-time low.
    feels = round(low + 0.65 * (high - low))
    return {
        "date": day,
        "city": city,
        "temp": feels,
        "feels_like": feels,
        "high": round(high),
        "low": round(low),
        "rain_chance": int(rain_chance or 0),
        "summary": describe_code(code),
        "source": source,  # "forecast" or "typical" (same dates last year)
    }


def _last_year(d):
    try:
        return d.replace(year=d.year - 1)
    except ValueError:  # 29 February
        return d.replace(year=d.year - 1, day=28)


def daily(place: dict, start, end) -> dict:
    """Weather for each day from start to end (dates) at a place.

    Returns {iso_date: summary}. Days within the 16-day forecast use the
    forecast; later days use the same dates last year ("typical"). Days that
    can't be looked up are left out.
    """
    from datetime import timedelta

    from django.utils import timezone

    key = f"daily:{place['lat']:.2f}:{place['lon']:.2f}:{start}:{end}"
    cached = cache.get(key)
    if cached is not None:
        return cached

    today = timezone.localdate()
    horizon = today + timedelta(days=FORECAST_DAYS - 1)
    result = {}
    city = place.get("name", "")

    # Forecast part
    f_start, f_end = max(start, today), min(end, horizon)
    if f_start <= f_end:
        try:
            data = _get_json(
                API_URL,
                {
                    "latitude": place["lat"],
                    "longitude": place["lon"],
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
                    "timezone": "auto",
                    "start_date": f_start.isoformat(),
                    "end_date": f_end.isoformat(),
                },
            )
            d = data.get("daily", {})
            for i, day in enumerate(d.get("time", [])):
                summary = _day_summary(
                    city,
                    day,
                    (d.get("temperature_2m_max") or [None])[i],
                    (d.get("temperature_2m_min") or [None])[i],
                    (d.get("precipitation_probability_max") or [0])[i],
                    (d.get("weather_code") or [None])[i],
                    "forecast",
                )
                if summary:
                    result[day] = summary
        except Exception as exc:
            logger.warning("Forecast lookup failed: %s", exc)

    # Beyond the forecast: what the weather was on the same dates last year
    t_start = max(start, horizon + timedelta(days=1))
    if t_start <= end:
        try:
            data = _get_json(
                ARCHIVE_URL,
                {
                    "latitude": place["lat"],
                    "longitude": place["lon"],
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,weather_code",
                    "timezone": "auto",
                    "start_date": _last_year(t_start).isoformat(),
                    "end_date": _last_year(end).isoformat(),
                },
            )
            d = data.get("daily", {})
            day = t_start
            for i, _ in enumerate(d.get("time", [])):
                rain_mm = (d.get("precipitation_sum") or [0])[i] or 0
                rain_chance = 70 if rain_mm >= 2 else 40 if rain_mm >= 0.2 else 5
                summary = _day_summary(
                    city,
                    day.isoformat(),
                    (d.get("temperature_2m_max") or [None])[i],
                    (d.get("temperature_2m_min") or [None])[i],
                    rain_chance,
                    (d.get("weather_code") or [None])[i],
                    "typical",
                )
                if summary:
                    result[day.isoformat()] = summary
                day += timedelta(days=1)
        except Exception as exc:
            logger.warning("Typical-weather lookup failed: %s", exc)

    cache.set(key, result, 3 * 60 * 60 if result else 5 * 60)
    return result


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
