"""Planning ahead: outfit ideas for an event, and a whole trip's outfits + packing list."""
from __future__ import annotations

from datetime import timedelta

from items.models import Item
from outfits import engine, stylist, weather
from outfits.taste import taste_for

MAIN = ("top", "bottom", "one_piece")


def place_for(name: str | None) -> dict:
    """Look up a place by name, or use the home city when no name is given.
    Raises LookupError if the place can't be found."""
    if not name or not name.strip():
        return weather.home_place()
    try:
        found = weather.geocode(name)
    except Exception as exc:
        raise LookupError("Couldn't look up places right now. Check your internet connection.") from exc
    if not found:
        raise LookupError(f"Couldn't find a place called “{name.strip()}”. Try a nearby city.")
    return found


def event_options(event, user, count=3):
    """Return (weather_for_the_day | None, [(Candidate, reason), ...])."""
    place = (
        {"name": event.place or weather.home_place()["name"], "lat": event.lat, "lon": event.lon}
        if event.lat is not None
        else weather.home_place()
    )
    wx = weather.daily(place, event.date, event.date).get(event.date.isoformat())
    climate = engine.climate_from(wx, event.date)
    taste, notes = taste_for(user)
    items = list(Item.objects.filter(owner=user))
    shortlist = engine.build_candidates(items, event.occasion, climate, event.date, taste=taste)
    when = f"{event.title} on {event.date.strftime('%A %d %B')}"
    picks = stylist.choose(
        shortlist,
        weather=wx,
        climate=climate,
        occasion=event.occasion,
        today=event.date,
        count=count,
        taste_notes=notes,
        when=when,
    )
    return wx, picks


# ---------- trips ----------

TOP_REPEAT_PENALTY = 1.2  # strongly prefer a different top each day
BOTTOM_REUSE_BONUS = 0.4  # bottoms can be worn again (up to 3 days)
BOTTOM_MAX_USES = 3
SHOE_REUSE_BONUS = 0.6  # fewer pairs of shoes in the bag
LAYER_REUSE_BONUS = 0.5


def _trip_score(cand, used):
    s = cand.score
    for p in cand.pieces:
        n = used.get(p.id, 0)
        if not n:
            continue
        if p.category in ("top", "one_piece"):
            s -= TOP_REPEAT_PENALTY * n
        elif p.category == "bottom":
            s += BOTTOM_REUSE_BONUS if n < BOTTOM_MAX_USES else -2.0
        elif p.category == "footwear":
            s += SHOE_REUSE_BONUS
        elif p.category == "outerwear":
            s += LAYER_REUSE_BONUS
    return s


def plan_trip(trip, user):
    """Choose an outfit for each day of the trip, packing as little as possible."""
    place = {"name": trip.place.split(",")[0], "lat": trip.lat, "lon": trip.lon}
    end = trip.start_date + timedelta(days=len(trip.occasions) - 1)
    forecast = weather.daily(place, trip.start_date, end)
    items = list(Item.objects.filter(owner=user))
    taste, _ = taste_for(user)

    used = {}  # item id -> days worn on this trip
    shown = set()  # main-piece combinations already used
    days, notes = [], []
    for offset, occasion in enumerate(trip.occasions):
        day = trip.start_date + timedelta(days=offset)
        wx = forecast.get(day.isoformat())
        climate = engine.climate_from(wx, day)
        shortlist = engine.build_candidates(
            items, occasion, climate, day, exclude=frozenset(shown), taste=taste
        )
        if not shortlist:  # every combination used already: allow repeats
            shortlist = engine.build_candidates(items, occasion, climate, day, taste=taste)
        entry = {"date": day.isoformat(), "occasion": occasion, "weather": wx, "item_ids": [], "reason": ""}
        if shortlist:
            best = max(shortlist, key=lambda c: _trip_score(c, used))
            for p in best.pieces:
                used[p.id] = used.get(p.id, 0) + 1
            shown.add(best.core_ids)
            entry["item_ids"] = [p.id for p in best.pieces]
            entry["reason"] = engine.fallback_reason(best, climate, occasion, day)
        else:
            label = engine.OCCASIONS.get(occasion, {}).get("label", occasion)
            notes.append(f"Nothing in your almirah suits {label.lower()} on {day.strftime('%a %d %b')} yet.")
        days.append(entry)

    # Warn about weather the closet can't handle.
    by_id = {i.id: i for i in items}
    packed = [by_id[i] for i in used]
    cold_days = [d for d in days if d["weather"] and d["weather"]["low"] <= 12]
    if cold_days and not any(p.category == "outerwear" for p in packed):
        coldest = min(d["weather"]["low"] for d in cold_days)
        notes.append(f"It may drop to {coldest}°. Pack a warm layer; nothing in your almirah suits it yet.")
    rainy_days = [d for d in days if d["weather"] and d["weather"]["rain_chance"] >= 50]
    if rainy_days:
        notes.append(f"Rain is likely on {len(rainy_days)} day{'s' if len(rainy_days) > 1 else ''}. Pack an umbrella.")
    if not forecast:
        notes.append("Weather wasn't available, so outfits follow the usual season in North India.")
    elif any(d["weather"] and d["weather"]["source"] == "typical" for d in days):
        notes.append("Some days are beyond the 16-day forecast, so they use the weather on the same dates last year.")

    return {"days": days, "notes": notes}


def packing_list(plan: dict, items_by_id: dict) -> list[dict]:
    """Unique items across the trip, in packing order, with how many days each is worn."""
    counts = {}
    for day in plan.get("days", []):
        for item_id in day["item_ids"]:
            if item_id in items_by_id:
                counts[item_id] = counts.get(item_id, 0) + 1
    order = {"top": 0, "one_piece": 1, "bottom": 2, "outerwear": 3, "footwear": 4, "accessory": 5}
    ids = sorted(counts, key=lambda i: (order.get(items_by_id[i].category, 9), items_by_id[i].name))
    return [{"item_id": i, "days": counts[i]} for i in ids]
