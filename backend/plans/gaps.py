"""What's missing: which common pieces would unlock the most new outfits,
how well each occasion is covered, and clothes that haven't been worn lately.

No AI: everything here is counted from the closet with the outfit engine's rules,
so the numbers are exact and explainable.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from outfits import engine

FORGOTTEN_AFTER_DAYS = 30
NEW_ITEM_GRACE_DAYS = 14


@dataclass
class Staple:
    """A common piece that may be missing. Shaped like an Item so the engine can use it."""

    name: str
    category: str
    subcategory: str
    style: str
    colors: list
    formality: int
    pattern: str = "solid"
    fabric: str = "cotton"
    seasons: list = field(default_factory=lambda: ["summer", "monsoon", "winter"])
    last_worn: date | None = None
    id: int = 0


STAPLES = [
    Staple("White shirt", "top", "shirt", "western", ["white"], 3),
    Staple("Black t-shirt", "top", "t-shirt", "western", ["black"], 2),
    Staple("Light blue shirt", "top", "shirt", "western", ["light blue"], 3),
    Staple("White kurta", "top", "kurta", "ethnic", ["white"], 3),
    Staple("Silk kurta", "top", "kurta", "ethnic", ["maroon"], 5, fabric="silk"),
    Staple("Blue jeans", "bottom", "jeans", "western", ["denim blue"], 2, fabric="denim"),
    Staple("Navy chinos", "bottom", "chinos", "western", ["navy"], 3),
    Staple("Grey trousers", "bottom", "trousers", "western", ["grey"], 4, fabric="poly-viscose"),
    Staple("White churidar", "bottom", "churidar", "ethnic", ["white"], 4),
    Staple("White sneakers", "footwear", "sneakers", "western", ["white"], 2, fabric="leather"),
    Staple("Brown loafers", "footwear", "loafers", "western", ["brown"], 4, fabric="leather"),
    Staple("Juttis", "footwear", "juttis", "ethnic", ["tan"], 4, fabric="leather"),
    Staple("Navy blazer", "outerwear", "blazer", "western", ["navy"], 4, seasons=["winter"], fabric="wool blend"),
    Staple("Nehru jacket", "outerwear", "nehru jacket", "ethnic", ["beige"], 5, seasons=["winter"]),
    Staple("Denim jacket", "outerwear", "jacket", "western", ["denim blue"], 2, seasons=["winter"], fabric="denim"),
]
for n, s in enumerate(STAPLES, start=1):
    s.id = -n  # never clashes with real item ids


def _good_pair(top, bottom, occ) -> bool:
    return (
        engine.fits_occasion(top, occ)
        and engine.fits_occasion(bottom, occ)
        and engine.style_score(top, bottom, occ) > -0.5
        and engine.colour_score([top, bottom]) >= -0.1
        and engine.pattern_score([top, bottom]) == 0
    )


def _shoes_for(base, footwear, occ) -> bool:
    return any(
        engine.fits_occasion(f, occ, slack=1) and engine.accessory_style_score(f, base) >= 0 for f in footwear
    )


def count_outfits(items) -> dict:
    """Good outfits per occasion, ignoring weather. An outfit counts only if
    there's a pair of shoes that suits it (when the closet has any shoes)."""
    by_cat = {}
    for i in items:
        by_cat.setdefault(i.category, []).append(i)
    tops, bottoms = by_cat.get("top", []), by_cat.get("bottom", [])
    one_pieces, footwear = by_cat.get("one_piece", []), by_cat.get("footwear", [])
    counts = {}
    for key, occ in engine.OCCASIONS.items():
        bases = [[t, b] for t in tops for b in bottoms if _good_pair(t, b, occ)]
        bases += [[o] for o in one_pieces if engine.fits_occasion(o, occ)]
        if footwear:
            bases = [b for b in bases if _shoes_for(b, footwear, occ)]
        counts[key] = len(bases)
    return counts


def _already_owned(staple, items) -> bool:
    for i in items:
        if i.category != staple.category:
            continue
        same_kind = (i.subcategory or "").lower() == staple.subcategory or staple.subcategory in (i.name or "").lower()
        same_colour = engine.main_colour(i) and engine.main_colour(i).lower() in {c.lower() for c in staple.colors}
        if same_kind and same_colour:
            return True
    return False


def gap_suggestions(items, limit=4) -> list[dict]:
    """Staples that would add the most new outfits, best first, at most one per kind."""
    base = count_outfits(items)
    base_total = sum(base.values())
    layers = [i for i in items if i.category == "outerwear"]
    results = []
    for staple in STAPLES:
        if _already_owned(staple, items):
            continue
        if staple.category == "outerwear":
            # A layer doesn't make new outfits; it makes existing ones work on cold days.
            gained = {
                k: n
                for k, n in base.items()
                if n
                and engine.fits_occasion(staple, engine.OCCASIONS[k], slack=1)
                and not any(engine.fits_occasion(l, engine.OCCASIONS[k], slack=1) for l in layers)
            }
            if gained:
                labels = [engine.OCCASIONS[k]["label"].lower() for k in gained]
                results.append(
                    {
                        "name": staple.name,
                        "category": staple.category,
                        "new_outfits": sum(gained.values()),
                        "occasions": [engine.OCCASIONS[k]["label"] for k in gained],
                        "why": f"Makes {sum(gained.values())} of your {_join(labels)} outfits work on cold days.",
                    }
                )
            continue
        with_it = count_outfits(list(items) + [staple])
        no_shoes_yet = staple.category == "footwear" and not any(i.category == "footwear" for i in items)
        if no_shoes_yet:
            # Every outfit is missing shoes: count the outfits this pair would complete.
            gained = {k: n for k, n in with_it.items() if n}
            total = sum(gained.values())
        else:
            gained = {k: with_it[k] - base[k] for k in with_it if with_it[k] > base[k]}
            total = sum(with_it.values()) - base_total
        if total <= 0:
            continue
        results.append(
            {
                "name": staple.name,
                "category": staple.category,
                "new_outfits": total,
                "occasions": [engine.OCCASIONS[k]["label"] for k in gained],
                "why": _why(staple, items, gained),
            }
        )
    results.sort(key=lambda r: r["new_outfits"], reverse=True)
    best_per_kind, seen = [], set()
    for r in results:
        if r["category"] not in seen:
            seen.add(r["category"])
            best_per_kind.append(r)
    return best_per_kind[:limit]


def _join(words) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _why(staple, items, gained) -> str:
    where = _join([engine.OCCASIONS[k]["label"].lower() for k in gained])
    if staple.category == "footwear":
        if not any(i.category == "footwear" for i in items):
            return f"There are no shoes in your almirah yet. These suit your {where} outfits."
        return f"Your {where} outfits have no shoes that suit them."
    partners = {"top": "bottom", "bottom": "top"}.get(staple.category, "piece")
    matches = [
        i
        for i in items
        if (staple.category == "top" and i.category == "bottom")
        or (staple.category == "bottom" and i.category == "top")
    ]
    if matches:
        n = len({i.id for i in matches})
        return f"Goes with {n} {partners}{'s' if n != 1 else ''} you own, for {where}."
    return f"Opens up {where} outfits."


def forgotten(items, today: date, limit=6) -> list:
    """Clothes not worn in a while (or never), longest first."""
    stale = []
    for i in items:
        if i.last_worn:
            days = (today - i.last_worn).days
            if days >= FORGOTTEN_AFTER_DAYS:
                stale.append((days, i))
        else:
            age = (today - i.created_at.date()).days if getattr(i, "created_at", None) else 0
            if age >= NEW_ITEM_GRACE_DAYS:
                stale.append((age, i))
    stale.sort(key=lambda pair: pair[0], reverse=True)
    return [(i, days) for days, i in stale[:limit]]
