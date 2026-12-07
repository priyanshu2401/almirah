from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response

from items.models import Item

from . import engine, stylist, weather
from .models import Outfit
from .serializers import OutfitSerializer

OCCASION_CHOICES = [{"value": k, "label": v["label"]} for k, v in engine.OCCASIONS.items()]


def _user_items(request):
    return Item.objects.filter(owner=request.user)


def _user_outfits(request):
    return Outfit.objects.filter(owner=request.user)


def _occasion(value):
    return value if value in engine.OCCASIONS else engine.DEFAULT_OCCASION


def _still_complete(outfit):
    """False if any item in the outfit has since been deleted."""
    return outfit.items.count() == len(outfit.item_ids)


MAIN = ("top", "bottom", "one_piece")


def _taste(request):
    """Likes and dislikes on past outfits, for the engine and the stylist."""
    rated = (
        _user_outfits(request)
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


def _generate(request, occasion, today, wx, exclude=frozenset()):
    items = list(_user_items(request))
    climate = engine.climate_from(wx, today)
    taste, notes = _taste(request)
    shortlist = engine.build_candidates(items, occasion, climate, today, exclude=exclude, taste=taste)
    picks = stylist.choose(
        shortlist, weather=wx, climate=climate, occasion=occasion, today=today, taste_notes=notes
    )
    created = []
    with transaction.atomic():
        for position, (cand, reason) in enumerate(picks):
            outfit = Outfit.objects.create(
                owner=request.user,
                date=today,
                occasion=occasion,
                combo_key=cand.key,
                reason=reason,
                weather=wx or {},
                position=position,
            )
            outfit.items.set(cand.pieces)
            created.append(outfit)
    return created


def _payload(request, occasion, today, wx, outfits, message=""):
    if not outfits and not message:
        missing = engine.missing_pieces(list(_user_items(request)))
        if missing:
            message = f"Add {' and '.join(missing)} to get outfit ideas."
        else:
            message = (
                "Nothing in your almirah suits this occasion and today's weather yet. "
                "Try another occasion or add a few more pieces."
            )
    return Response(
        {
            "date": today,
            "occasion": occasion,
            "occasions": OCCASION_CHOICES,
            "weather": wx,
            "outfits": OutfitSerializer(outfits, many=True, context={"request": request}).data,
            "message": message,
        }
    )


@api_view(["GET", "POST"])
def today(request):
    """GET: today's outfits for an occasion (made on first request, then kept).
    POST {"occasion": ...}: swap the current ideas for new ones.
    """
    source = request.query_params if request.method == "GET" else request.data
    occasion = _occasion(source.get("occasion"))
    today_date = timezone.localdate()
    wx = weather.get_today()
    todays = _user_outfits(request).filter(date=today_date, occasion=occasion)

    if request.method == "GET":
        current = [
            o
            for o in todays.exclude(status=Outfit.Status.DISMISSED).prefetch_related("items")
            if _still_complete(o)
        ]
        if current:
            return _payload(request, occasion, today_date, wx, current)
        return _payload(request, occasion, today_date, wx, _generate(request, occasion, today_date, wx))

    # POST: show different ideas, skipping combinations already shown today.
    shown = list(todays)
    exclude = frozenset(
        frozenset(i.id for i in o.items.all() if i.category in ("top", "bottom", "one_piece"))
        for o in shown
    )
    todays.filter(status=Outfit.Status.SUGGESTED).update(status=Outfit.Status.DISMISSED)
    fresh = _generate(request, occasion, today_date, wx, exclude=exclude)
    message = ""
    if not fresh and shown:
        # Every combination has been shown: start the rotation again.
        fresh = _generate(request, occasion, today_date, wx)
        message = "That's every combination for today, so here are the first ideas again."
    return _payload(request, occasion, today_date, wx, fresh, message)


@api_view(["POST"])
def feedback(request, pk):
    """Like or dislike an outfit: {"value": "like" | "dislike" | ""} ("" clears it)."""
    outfit = get_object_or_404(_user_outfits(request), pk=pk)
    value = request.data.get("value", "")
    if value not in Outfit.Feedback.values:
        return Response({"value": ["Use like, dislike, or an empty string to clear."]}, status=400)
    outfit.feedback = value
    outfit.save(update_fields=["feedback"])
    return Response(OutfitSerializer(outfit, context={"request": request}).data)


@api_view(["POST"])
def wear(request, pk):
    """Wear an outfit: every piece is logged as worn today."""
    outfit = get_object_or_404(_user_outfits(request), pk=pk)
    today_date = timezone.localdate()
    with transaction.atomic():
        for item in outfit.items.all():
            if item.last_worn != today_date:
                item.times_worn += 1
                item.last_worn = today_date
                item.save(update_fields=["times_worn", "last_worn", "updated_at"])
        outfit.status = Outfit.Status.WORN
        outfit.save(update_fields=["status"])
    return Response(OutfitSerializer(outfit, context={"request": request}).data)
