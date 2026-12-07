"""AI tagging: look at a clothing photo and describe it as structured tags.

The provider is chosen with the AI_PROVIDER setting:
  - "gemini"    Google Gemini (default model: GEMINI_MODEL)
  - "anthropic" Anthropic Claude (default model: ANTHROPIC_MODEL)
  - "none"      tagging switched off

Every provider returns the same shape (ClothingTags), so the rest of the app
does not care which one is used.
"""
from __future__ import annotations

import io
import logging
import time
from typing import Literal

from django.conf import settings
from PIL import Image, ImageOps
from pydantic import BaseModel, Field, ValidationError

logger = logging.getLogger(__name__)

MAX_SIDE = 1024  # resize before sending: cheaper and just as accurate for clothes


class TaggingError(Exception):
    """Raised when a photo could not be tagged."""


class TaggingDisabled(TaggingError):
    """Raised when no AI provider is configured."""


class ClothingTags(BaseModel):
    is_clothing: bool = Field(
        description="False if the photo does not show a clothing item, footwear or accessory."
    )
    name: str = Field(
        description="Short natural name a person would use, 2-5 words, e.g. 'Navy cotton kurta'."
    )
    category: Literal["top", "bottom", "one_piece", "outerwear", "footwear", "accessory"]
    subcategory: str = Field(
        description="Specific garment type in common Indian usage, lowercase, e.g. kurta, kurti, "
        "shirt, t-shirt, jeans, chinos, palazzo, salwar, saree, lehenga, dupatta, sherwani, "
        "nehru jacket, juttis, sneakers."
    )
    style: Literal["western", "ethnic", "fusion"]
    colors: list[str] = Field(
        description="1-3 main colours, most dominant first, simple lowercase names, e.g. navy, maroon, off-white."
    )
    pattern: str = Field(
        description="Lowercase, e.g. solid, striped, checked, floral, printed, embroidered, block print, bandhani."
    )
    fabric: str = Field(
        description="Best guess, lowercase, e.g. cotton, linen, denim, silk, wool, polyester, leather. "
        "Use 'unknown' if it cannot be judged."
    )
    formality: int = Field(
        ge=1, le=5, description="1 = loungewear, 2 = casual, 3 = smart casual, 4 = office/formal, 5 = festive/wedding."
    )
    seasons: list[Literal["summer", "monsoon", "winter"]] = Field(
        description="Seasons in India this item suits."
    )


PROMPT = """You are tagging items for Almirah, a wardrobe app used in India.
Look at the photo and describe the single main clothing item, footwear or accessory in it.
Wardrobes mix western and Indian ethnic wear, so use Indian names where they fit
(kurta, saree, lehenga, dupatta, salwar, juttis, sherwani...).
Use category "one_piece" for sarees, dresses, jumpsuits and lehenga sets.
Ignore the background, hangers, people and other objects.
If the photo does not show clothing, set is_clothing to false and fill the other fields with your best guess."""


# ---------- retries ----------

# Busy or rate-limited providers usually recover within seconds.
TRANSIENT_MARKERS = (
    "429", "500", "502", "503", "504", "UNAVAILABLE", "RESOURCE_EXHAUSTED",
    "overloaded", "high demand", "rate limit", "timed out", "timeout",
)
RETRY_DELAYS = (2, 5)  # seconds before the 2nd and 3rd attempts


def is_transient(exc: Exception) -> bool:
    text = f"{type(exc).__name__} {exc}".lower()
    return any(marker.lower() in text for marker in TRANSIENT_MARKERS)


def call_with_retry(fn, *args, delays=RETRY_DELAYS, sleep=time.sleep):
    """Call fn(*args), retrying on temporary provider errors (busy, rate limited)."""
    for attempt in range(len(delays) + 1):
        try:
            return fn(*args)
        except TaggingError:
            raise
        except Exception as exc:
            if attempt == len(delays) or not is_transient(exc):
                raise
            logger.info("AI provider busy (%s); retrying in %ss", exc, delays[attempt])
            sleep(delays[attempt])


def inline_schema(model) -> dict:
    """JSON schema with nested models written out in place (no $defs/$ref),
    which every provider accepts."""
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})

    def resolve(node):
        if isinstance(node, dict):
            ref = node.get("$ref")
            if ref and ref.startswith("#/$defs/"):
                return resolve(defs[ref.split("/")[-1]])
            return {k: resolve(v) for k, v in node.items()}
        if isinstance(node, list):
            return [resolve(v) for v in node]
        return node

    return resolve(schema)


# ---------- image preparation ----------

def prepare_image(file_obj) -> tuple[bytes, str]:
    """Return JPEG bytes of the image, upright and resized to at most MAX_SIDE pixels."""
    try:
        file_obj.seek(0)
        img = Image.open(file_obj)
        img = ImageOps.exif_transpose(img)  # phone photos store rotation in EXIF
        if img.mode in ("RGBA", "LA", "P"):
            # Cut-outs are transparent: put them on white so the model sees a clean garment.
            img = img.convert("RGBA")
            white = Image.new("RGBA", img.size, (255, 255, 255, 255))
            white.alpha_composite(img)
            img = white
        img = img.convert("RGB")
        img.thumbnail((MAX_SIDE, MAX_SIDE))
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=88)
        return out.getvalue(), "image/jpeg"
    except Exception as exc:  # corrupt or unsupported image
        raise TaggingError(f"Could not read the image: {exc}") from exc
    finally:
        try:
            file_obj.seek(0)
        except Exception:
            pass


# ---------- providers ----------

def _tag_with_gemini(image: bytes, mime: str) -> str:
    from google import genai
    from google.genai import types

    if not settings.GEMINI_API_KEY:
        raise TaggingDisabled("GEMINI_API_KEY is not set.")
    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    response = client.models.generate_content(
        model=settings.GEMINI_MODEL,
        contents=[types.Part.from_bytes(data=image, mime_type=mime), PROMPT],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_json_schema=ClothingTags.model_json_schema(),
            temperature=0.2,
        ),
    )
    return response.text


def _tag_with_anthropic(image: bytes, mime: str) -> str:
    import base64
    import json

    import anthropic

    if not settings.ANTHROPIC_API_KEY:
        raise TaggingDisabled("ANTHROPIC_API_KEY is not set.")
    client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)
    tool = {
        "name": "record_tags",
        "description": "Record the tags for the clothing item in the photo.",
        "input_schema": ClothingTags.model_json_schema(),
    }
    message = client.messages.create(
        model=settings.ANTHROPIC_MODEL,
        max_tokens=600,
        tools=[tool],
        tool_choice={"type": "tool", "name": "record_tags"},
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": mime,
                            "data": base64.b64encode(image).decode(),
                        },
                    },
                    {"type": "text", "text": PROMPT},
                ],
            }
        ],
    )
    for block in message.content:
        if block.type == "tool_use":
            return json.dumps(block.input)
    raise TaggingError("The model did not return tags.")


PROVIDERS = {
    "gemini": _tag_with_gemini,
    "anthropic": _tag_with_anthropic,
}


def tagging_enabled() -> bool:
    provider = settings.AI_PROVIDER
    if provider == "gemini":
        return bool(settings.GEMINI_API_KEY)
    if provider == "anthropic":
        return bool(settings.ANTHROPIC_API_KEY)
    return False


def tag_image(file_obj) -> ClothingTags:
    """Send the image to the configured provider and return validated tags."""
    provider = settings.AI_PROVIDER
    if provider not in PROVIDERS:
        raise TaggingDisabled("AI tagging is switched off (AI_PROVIDER is not set).")

    image, mime = prepare_image(file_obj)
    try:
        raw = call_with_retry(PROVIDERS[provider], image, mime)
    except TaggingError:
        raise
    except Exception as exc:  # network errors, auth errors, quota limits...
        logger.warning("AI tagging request failed: %s", exc)
        raise TaggingError(f"The {provider} request failed: {exc}") from exc

    try:
        tags = ClothingTags.model_validate_json(raw)
    except ValidationError as exc:
        logger.warning("AI tagging returned unexpected data: %s", raw)
        raise TaggingError("The model returned tags in an unexpected format.") from exc

    # Tidy values so filters and display stay consistent.
    tags.subcategory = tags.subcategory.strip().lower()
    tags.pattern = tags.pattern.strip().lower()
    tags.fabric = tags.fabric.strip().lower()
    tags.colors = [c.strip().lower() for c in tags.colors if c.strip()][:3]
    tags.seasons = list(dict.fromkeys(tags.seasons))
    return tags


def apply_tags(item, tags: ClothingTags, *, overwrite: bool = False) -> None:
    """Copy tags onto the item. Values the user already chose are kept unless overwrite=True."""
    fields = {
        "name": tags.name.strip(),
        "category": tags.category,
        "subcategory": tags.subcategory,
        "style": tags.style,
        "colors": tags.colors,
        "pattern": tags.pattern,
        "fabric": "" if tags.fabric == "unknown" else tags.fabric,
        "formality": tags.formality,
        "seasons": tags.seasons,
    }
    for field, value in fields.items():
        current = getattr(item, field)
        if overwrite or current in ("", None, [], {}):
            setattr(item, field, value)
    item.tags = tags.model_dump()
