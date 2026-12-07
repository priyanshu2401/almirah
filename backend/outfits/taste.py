"""A person's taste, learned from their likes and dislikes on past outfits."""
from . import engine
from .models import Outfit

MAIN = ("top", "bottom", "one_piece")


def taste_for(user):
    """Return (engine.Taste, notes) where notes lists recent likes/dislikes for the stylist."""
    rated = (
        Outfit.objects.filter(owner=user)
        .exclude(feedback="")
        .order_by("-created_at")
        .prefetch_related("items")[:200]
    )
    entries, notes = [], {"like": [], "dislike": []}
    for outfit in rated:
        pieces = list(outfit.items.all())
        if not pieces:
            continue
        entries.append(
            (
                outfit.feedback,
                [p.id for p in pieces],
                [p.id for p in pieces if p.category in MAIN],
            )
        )
        if len(notes[outfit.feedback]) < 5:
            notes[outfit.feedback].append(" + ".join(p.name or p.subcategory or p.category for p in pieces))
    return engine.Taste.from_feedback(entries), notes
