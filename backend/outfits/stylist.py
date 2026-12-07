"""AI stylist: chooses the final outfits from the engine's shortlist and explains them.

Uses the same provider settings as tagging (AI_PROVIDER, GEMINI_*, ANTHROPIC_*).
If AI is off or fails, the engine's top picks are used with a plain reason.
"""
from __future__ import annotations

import json
import logging
import string

from django.conf import settings
from pydantic import BaseModel, Field, ValidationError

from items.tagging import call_with_retry, inline_schema, tagging_enabled

from . import engine

logger = logging.getLogger(__name__)


class Pick(BaseModel):
    option: str = Field(description="The letter of the chosen outfit, e.g. 'B'.")
    reason: str = Field(
        description="One sentence, at most 18 words, in second person, plain and specific. "
        "Mention the weather or occasion and one concrete detail about the pieces."
    )


class Picks(BaseModel):
    picks: list[Pick]


PROMPT = """You are the stylist in Almirah, a wardrobe app used in India.
Choose the {count} best outfits for {when} from the options below, best first.
Prefer variety between your choices, good colour combinations and clothes suited to the weather and occasion.
Write each reason for the person wearing it: warm, short and specific, no exclamation marks, no emojis.

Weather: {weather}
Occasion: {occasion}
{taste}
Options:
{options}
"""


def _taste_text(notes) -> str:
    if not notes or not (notes.get("like") or notes.get("dislike")):
        return ""
    lines = ["What they've told you about past outfits (lean towards what they liked):"]
    lines += [f"- liked: {n}" for n in notes.get("like", [])]
    lines += [f"- not for them: {n}" for n in notes.get("dislike", [])]
    return "\n".join(lines) + "\n"


def _describe_piece(item, today) -> str:
    bits = [item.name or item.subcategory or item.category]
    details = [d for d in [item.style, ", ".join(item.colors or []), item.pattern, item.fabric] if d]
    if details:
        bits.append(f"({'; '.join(details)})")
    days = engine.days_since_worn(item, today)
    bits.append("never worn" if days is None else f"last worn {days} days ago")
    return " ".join(bits)


def _weather_text(weather: dict | None, climate: engine.Climate) -> str:
    if not weather:
        return f"weather unavailable; it is usually {climate.feel} at this time of year"
    parts = [f"{weather['temp']}°C (feels like {weather['feels_like']}°C)"]
    if weather.get("summary"):
        parts.append(weather["summary"])
    parts.append(f"{weather.get('rain_chance', 0)}% chance of rain")
    return f"{weather.get('city', '')}: " + ", ".join(parts)


def _ask_gemini(prompt: str) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    response = client.models.generate_content(
        model=settings.GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_json_schema=inline_schema(Picks),
            temperature=0.7,
        ),
    )
    return response.text


def _ask_anthropic(prompt: str) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    message = client.messages.create(
        model=settings.ANTHROPIC_MODEL,
        max_tokens=800,
        tools=[
            {
                "name": "choose_outfits",
                "description": "Record the chosen outfits and reasons.",
                "input_schema": inline_schema(Picks),
            }
        ],
        tool_choice={"type": "tool", "name": "choose_outfits"},
        messages=[{"role": "user", "content": prompt}],
    )
    for block in message.content:
        if block.type == "tool_use":
            return json.dumps(block.input)
    raise ValueError("The model did not return picks.")


PROVIDERS = {"gemini": _ask_gemini, "anthropic": _ask_anthropic}


def choose(shortlist, *, weather, climate, occasion, today, count=3, taste_notes=None, when="today"):
    """Return a list of (Candidate, reason) for the final outfits."""
    if not shortlist:
        return []

    def fallback():
        return [
            (c, engine.fallback_reason(c, climate, occasion, today))
            for c in engine.pick_distinct(shortlist, count)
        ]

    if len(shortlist) <= 1 or not tagging_enabled() or settings.AI_PROVIDER not in PROVIDERS:
        return fallback()

    letters = string.ascii_uppercase
    options = "\n".join(
        f"{letters[i]}. " + " + ".join(_describe_piece(p, today) for p in cand.pieces)
        for i, cand in enumerate(shortlist)
    )
    prompt = PROMPT.format(
        count=min(count, len(shortlist)),
        when=when,
        weather=_weather_text(weather, climate),
        occasion=engine.OCCASIONS[occasion]["label"],
        taste=_taste_text(taste_notes),
        options=options,
    )
    try:
        raw = call_with_retry(PROVIDERS[settings.AI_PROVIDER], prompt)
        picks = Picks.model_validate_json(raw).picks
    except (ValidationError, Exception) as exc:  # network, quota, bad output
        logger.warning("AI stylist failed, using fallback: %s", exc)
        return fallback()

    chosen, seen = [], set()
    for pick in picks:
        letter = pick.option.strip().upper()[:1]
        idx = letters.find(letter) if letter else -1
        if 0 <= idx < len(shortlist) and idx not in seen:
            seen.add(idx)
            chosen.append((shortlist[idx], pick.reason.strip()))
        if len(chosen) == count:
            break
    if not chosen:
        return fallback()
    # Top up from the engine's ranking if the model chose fewer than asked.
    for cand in shortlist:
        if len(chosen) >= min(count, len(shortlist)):
            break
        if all(cand is not c for c, _ in chosen):
            chosen.append((cand, engine.fallback_reason(cand, climate, occasion, today)))
    return chosen
