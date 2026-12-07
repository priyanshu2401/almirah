"""Outfit engine: builds candidate outfits from the closet with rules and scoring.

No AI here. This produces a ranked, varied shortlist; the stylist (stylist.py)
then picks the final few and explains them.

An outfit is either
  top + bottom (+ footwear) (+ outerwear when it's cold), or
  one-piece   (+ footwear) (+ outerwear when it's cold).
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date

OCCASIONS = {
    "casual": {"label": "Casual", "min": 1, "max": 3, "target": 2},
    "office": {"label": "Office", "min": 2, "max": 4, "target": 3},
    "evening": {"label": "Evening out", "min": 2, "max": 4, "target": 3},
    "festive": {"label": "Festive", "min": 3, "max": 5, "target": 5, "prefer": "ethnic"},
}
DEFAULT_OCCASION = "casual"

DEFAULT_FORMALITY = 2  # assumed when an item has no formality yet

# Colours that go with almost anything. Matching is by word, so "light grey" is neutral.
NEUTRAL_WORDS = {
    "black", "white", "off-white", "grey", "gray", "beige", "cream", "ivory", "khaki",
    "tan", "brown", "navy", "denim", "charcoal", "camel", "nude", "taupe", "silver", "gold",
}
SOLID_PATTERNS = {"", "solid", "plain"}
HEAVY_FABRICS = {"wool", "woolen", "fleece", "velvet", "corduroy", "tweed", "cashmere"}
# Pieces that only make sense when it's warm, whatever their season tags say.
WARM_ONLY_WORDS = {"shorts", "sleeveless", "tank", "camisole", "flip-flops", "slides"}
RAIN_SENSITIVE_FABRICS = {"silk", "suede", "velvet"}

MAX_SHORTLIST = 8


# ---------- weather ----------

@dataclass
class Climate:
    feel: str  # hot | warm | mild | cold | unknown
    rainy: bool = False
    temp: int | None = None
    low: int | None = None

    @property
    def season(self) -> str | None:
        return {"hot": "summer", "warm": "summer", "cold": "winter"}.get(self.feel)


def climate_from(weather: dict | None, today: date) -> Climate:
    if weather and weather.get("feels_like") is not None:
        t = weather["feels_like"]
    elif weather and weather.get("high") is not None:
        t = (weather["high"] + (weather.get("low") or weather["high"])) / 2
    else:
        # No weather: fall back to a rough North Indian calendar.
        feel = {12: "cold", 1: "cold", 2: "mild", 3: "warm", 10: "warm", 11: "mild"}.get(
            today.month, "hot"
        )
        return Climate(feel=feel, rainy=today.month in (7, 8))
    if t >= 30:
        feel = "hot"
    elif t >= 22:
        feel = "warm"
    elif t >= 15:
        feel = "mild"
    else:
        feel = "cold"
    return Climate(
        feel=feel,
        rainy=(weather.get("rain_chance") or 0) >= 50,
        temp=round(t),
        low=weather.get("low"),
    )


# ---------- per-item checks ----------

def formality(item) -> int:
    return item.formality or DEFAULT_FORMALITY


def fits_occasion(item, occ: dict, slack: int = 0) -> bool:
    f = formality(item)
    return occ["min"] - slack <= f <= occ["max"] + slack


def weather_fit(item, climate: Climate) -> float | None:
    """Score how well an item suits the weather. None means: don't wear it today."""
    seasons = set(item.seasons or [])
    fabric = (item.fabric or "").lower()
    kind = f"{item.subcategory or ''} {item.name or ''}".lower()
    score = 0.0
    if climate.feel == "hot":
        if fabric in HEAVY_FABRICS or seasons == {"winter"}:
            return None
    elif climate.feel == "warm":
        if fabric in HEAVY_FABRICS:
            return None  # no wool sweaters at 28°
        if seasons == {"winter"}:
            score -= 0.5
    elif climate.feel in ("mild", "cold"):
        if any(word in kind for word in WARM_ONLY_WORDS):
            return None  # no shorts at 19°
        if seasons and "winter" not in seasons:
            score -= 0.4 if climate.feel == "cold" else 0.3
        if fabric == "linen":
            score -= 0.3 if climate.feel == "cold" else 0.1
    if climate.season and climate.season in seasons:
        score += 0.2
    if climate.rainy:
        if fabric in RAIN_SENSITIVE_FABRICS:
            score -= 0.5
        if "monsoon" in seasons:
            score += 0.2
    return score


def days_since_worn(item, today: date) -> int | None:
    if not item.last_worn:
        return None
    return (today - item.last_worn).days


def freshness(item, today: date) -> float:
    """1.0 for never worn or not worn in two weeks, lower if worn recently."""
    days = days_since_worn(item, today)
    if days is None:
        return 1.0
    return max(0.0, min(days / 14, 1.0))


# ---------- combination checks ----------

def is_neutral(colour: str) -> bool:
    words = set(colour.lower().replace("-", " ").split()) | {colour.lower()}
    return bool(words & NEUTRAL_WORDS)


def main_colour(item) -> str | None:
    return (item.colors or [None])[0]


def colour_score(pieces) -> float:
    colours = [c for c in (main_colour(p) for p in pieces) if c]
    if len(colours) < 2:
        return 0.0
    bold = {c for c in colours if not is_neutral(c)}
    if len(bold) == 0:
        return 0.2  # all neutrals: safe
    if len(bold) == 1:
        return 0.4  # one statement colour with neutrals: classic
    if len(bold) == 2:
        return -0.1
    return -0.5


def pattern_score(pieces) -> float:
    patterned = [p for p in pieces if (p.pattern or "").lower() not in SOLID_PATTERNS]
    return -0.4 if len(patterned) >= 2 else 0.0


def style_score(top, bottom, occ: dict) -> float:
    pair = (top.style or "", bottom.style or "")
    score = {
        ("ethnic", "ethnic"): 0.3,
        ("western", "western"): 0.3,
        ("fusion", "western"): 0.2,
        ("ethnic", "western"): 0.1,  # kurta with jeans works
        ("western", "ethnic"): -0.6,  # t-shirt with a salwar rarely does
    }.get(pair, 0.0)
    return score


def base_style(base) -> str:
    """The overall style of the main pieces: ethnic, western or fusion."""
    styles = {p.style for p in base if p.style}
    if styles == {"ethnic"}:
        return "ethnic"
    if styles <= {"western"}:
        return "western"
    return "fusion"


def accessory_style_score(item, base) -> float:
    """Juttis belong with ethnic outfits, sneakers with western ones; fusion takes either."""
    outfit_style = base_style(base)
    if not item.style or outfit_style == "fusion" or item.style == "fusion":
        return 0.0
    return 0.3 if item.style == outfit_style else -0.8


# ---------- taste (from likes and dislikes) ----------

LIKE_PAIR = 0.4
DISLIKE_PAIR = -0.5


@dataclass
class Taste:
    """What the person has told us about past outfits."""

    pairs: dict = field(default_factory=dict)  # frozenset({id, id}) -> score
    banned: set = field(default_factory=set)  # frozensets of main-piece ids never to suggest again

    @classmethod
    def from_feedback(cls, rated):
        """rated: iterable of (feedback, piece_ids, core_ids)."""
        taste = cls()
        for feedback, piece_ids, core_ids in rated:
            weight = LIKE_PAIR if feedback == "like" else DISLIKE_PAIR
            ids = sorted(piece_ids)
            for i, a in enumerate(ids):
                for b in ids[i + 1 :]:
                    key = frozenset((a, b))
                    taste.pairs[key] = taste.pairs.get(key, 0.0) + weight
            if feedback == "dislike":
                taste.banned.add(frozenset(core_ids))
        # Don't let one strong opinion swamp everything else.
        taste.pairs = {k: max(-1.0, min(1.0, v)) for k, v in taste.pairs.items()}
        return taste

    def affinity(self, pieces) -> float:
        ids = [p.id for p in pieces]
        return sum(
            self.pairs.get(frozenset((a, b)), 0.0)
            for i, a in enumerate(ids)
            for b in ids[i + 1 :]
        )


NO_TASTE = Taste()


# ---------- candidates ----------

@dataclass
class Candidate:
    pieces: list  # main pieces, then footwear, then outerwear
    score: float
    notes: dict = field(default_factory=dict)

    @property
    def key(self) -> str:
        return "-".join(str(i) for i in sorted(p.id for p in self.pieces))

    @property
    def core_ids(self) -> frozenset:
        return frozenset(p.id for p in self.pieces if p.category in ("top", "bottom", "one_piece"))


def _best_accessory_piece(pool, base_pieces, occ, climate, today, rng, taste=NO_TASTE):
    """Pick the footwear or outerwear that goes best with the base pieces."""
    best, best_score = None, None
    for item in pool:
        wf = weather_fit(item, climate)
        if wf is None:
            continue
        s = (
            wf
            + taste.affinity(base_pieces + [item]) - taste.affinity(base_pieces)
            + freshness(item, today) * 0.4
            + accessory_style_score(item, base_pieces)
            + colour_score(base_pieces + [item]) * 0.5
            - abs(formality(item) - occ["target"]) * 0.2
            + rng.uniform(0, 0.1)
        )
        if best_score is None or s > best_score:
            best, best_score = item, s
    return best


def missing_pieces(items) -> list[str]:
    """What the closet still needs before outfits are possible."""
    cats = {i.category for i in items}
    if "one_piece" in cats or {"top", "bottom"} <= cats:
        return []
    missing = []
    if "top" not in cats:
        missing.append("a top")
    if "bottom" not in cats:
        missing.append("a bottom")
    return missing


def build_candidates(
    items, occasion: str, climate: Climate, today: date, exclude=frozenset(), taste: Taste = NO_TASTE
):
    """Return a ranked, varied shortlist of Candidate outfits."""
    occ = OCCASIONS.get(occasion, OCCASIONS[DEFAULT_OCCASION])
    rng = random.Random(f"{today.isoformat()}:{occasion}")  # varies by day, stable within it

    def usable(item, slack=0):
        if days_since_worn(item, today) == 0:
            return False  # already worn today
        if not fits_occasion(item, occ, slack):
            return False
        return weather_fit(item, climate) is not None

    by_cat = {}
    for item in items:
        by_cat.setdefault(item.category, []).append(item)

    tops = [i for i in by_cat.get("top", []) if usable(i)]
    bottoms = [i for i in by_cat.get("bottom", []) if usable(i)]
    one_pieces = [i for i in by_cat.get("one_piece", []) if usable(i)]
    footwear = [i for i in by_cat.get("footwear", []) if usable(i, slack=1)]
    if not footwear:  # any shoes beat no shoes
        footwear = [i for i in by_cat.get("footwear", []) if days_since_worn(i, today) != 0]
    outerwear = [i for i in by_cat.get("outerwear", []) if usable(i, slack=1)]
    # A layer when it's cold, or mild with a chilly morning or night (common in NCR winters).
    chilly = climate.low is not None and climate.low <= 12
    want_layer = climate.feel == "cold" or (climate.feel == "mild" and (chilly or occasion == "evening"))

    def score_base(base):
        s = sum(freshness(p, today) for p in base) / len(base) * 2
        s -= abs(sum(formality(p) for p in base) / len(base) - occ["target"]) * 0.5
        s += sum(weather_fit(p, climate) for p in base)
        s += colour_score(base) + pattern_score(base)
        if occ.get("prefer"):
            s += sum(0.4 for p in base if p.style == occ["prefer"])
        if len(base) == 2:
            s += style_score(base[0], base[1], occ)
        s += taste.affinity(base)
        return s + rng.uniform(0, 0.15)

    bases = [[t, b] for t in tops for b in bottoms] + [[o] for o in one_pieces]
    candidates = []
    for base in bases:
        core = frozenset(p.id for p in base)
        if core in exclude or core in taste.banned:
            continue
        pieces = list(base)
        shoe = _best_accessory_piece(footwear, base, occ, climate, today, rng, taste)
        if shoe:
            pieces.append(shoe)
        if want_layer:
            layer = _best_accessory_piece(outerwear, base, occ, climate, today, rng, taste)
            if layer:
                pieces.append(layer)
        candidates.append(Candidate(pieces=pieces, score=score_base(base)))

    candidates.sort(key=lambda c: c.score, reverse=True)

    # Keep the shortlist varied. First take the best outfits that share no main
    # piece, so a distinct set always exists; then fill up, skipping outfits
    # whose main pieces have all appeared twice already.
    shortlist, used = [], set()
    for cand in candidates:
        if not cand.core_ids & used:
            shortlist.append(cand)
            used |= cand.core_ids
        if len(shortlist) == MAX_SHORTLIST:
            return shortlist
    uses = {}
    for cand in shortlist:
        for i in cand.core_ids:
            uses[i] = uses.get(i, 0) + 1
    for cand in candidates:
        if len(shortlist) == MAX_SHORTLIST:
            break
        if cand in shortlist or all(uses.get(i, 0) >= 2 for i in cand.core_ids):
            continue
        shortlist.append(cand)
        for i in cand.core_ids:
            uses[i] = uses.get(i, 0) + 1
    shortlist.sort(key=lambda c: c.score, reverse=True)
    return shortlist


def pick_distinct(shortlist, count=3):
    """Top `count` candidates that share no main piece (used when no AI is available)."""
    picks, used = [], set()
    for cand in shortlist:
        if cand.core_ids & used:
            continue
        picks.append(cand)
        used |= cand.core_ids
        if len(picks) == count:
            break
    # Small closets: allow overlap rather than show fewer ideas, preferring
    # outfits that bring in the most pieces not shown yet.
    while len(picks) < count:
        rest = [c for c in shortlist if c not in picks]
        if not rest:
            break
        best = max(rest, key=lambda c: (len(c.core_ids - used), c.score))
        picks.append(best)
        used |= best.core_ids
    return picks


# ---------- plain-language descriptions ----------

def describe_item(item) -> str:
    name = item.name or item.subcategory or item.category or "item"
    return name[0].lower() + name[1:] if name[:2] != name[:2].upper() else name


def fallback_reason(cand: Candidate, climate: Climate, occasion: str, today: date) -> str:
    """A short, factual reason when no AI is available."""
    if climate.temp is not None:
        opener = {
            "hot": f"Light and breathable for {climate.temp}°",
            "warm": f"Comfortable for {climate.temp}°",
            "mild": f"Good for a cool {climate.temp}°",
            "cold": f"Warm enough for {climate.temp}°",
        }[climate.feel]
    else:
        opener = f"A good {OCCASIONS[occasion]['label'].lower()} combination"
    if climate.rainy:
        opener += " with rain likely"
    if any(p.category == "outerwear" for p in cand.pieces) and climate.low is not None:
        opener += f", with a layer for when it drops to {climate.low}°"

    def last_seen(p):
        days = days_since_worn(p, today)
        return 10_000 if days is None else days

    stale = max(cand.pieces, key=last_seen)
    days = days_since_worn(stale, today)
    if days is None:
        return f"{opener}, and you haven't worn the {describe_item(stale)} yet."
    if days >= 7:
        weeks = days // 7
        span = "a week" if weeks == 1 else f"{weeks} weeks"
        return f"{opener}, and the {describe_item(stale)} hasn't been out in {span}."
    return f"{opener}."
