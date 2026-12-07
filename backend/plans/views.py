from django.db import transaction
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.response import Response

from items.models import Item
from items.serializers import ItemSerializer
from outfits import engine
from outfits.serializers import CATEGORY_ORDER

from . import gaps, planner
from .models import Event, Trip
from .serializers import EventSerializer, TripSerializer


def _resolve_place(name):
    """Return (stored place text, lat, lon), or raise a 400 with a clear message."""
    try:
        place = planner.place_for(name)
    except LookupError as exc:
        raise serializers.ValidationError({"place": [str(exc)]})
    if not name:
        return "", None, None
    return place["label"], place["lat"], place["lon"]


def _log_worn(items, day):
    for item in items:
        if item.last_worn != day:
            item.times_worn += 1
            item.last_worn = day
            item.save(update_fields=["times_worn", "last_worn", "updated_at"])


class EventViewSet(viewsets.ModelViewSet):
    """Events that need an outfit. ?upcoming=1 for today onwards, ?date=YYYY-MM-DD for one day."""

    serializer_class = EventSerializer
    pagination_class = None

    def get_queryset(self):
        qs = Event.objects.filter(owner=self.request.user).prefetch_related("items")
        params = self.request.query_params
        if params.get("upcoming"):
            qs = qs.filter(date__gte=timezone.localdate())
        if params.get("date"):
            qs = qs.filter(date=params["date"])
        return qs

    def perform_create(self, serializer):
        place, lat, lon = _resolve_place(serializer.validated_data.get("place", ""))
        serializer.save(owner=self.request.user, place=place, lat=lat, lon=lon)

    def perform_update(self, serializer):
        extra = {}
        if "place" in serializer.validated_data:
            extra["place"], extra["lat"], extra["lon"] = _resolve_place(serializer.validated_data["place"])
        serializer.save(**extra)

    @action(detail=True, methods=["post"])
    def options(self, request, pk=None):
        """Three outfit ideas for the event, for that day's weather where it happens."""
        event = self.get_object()
        wx, picks = planner.event_options(event, request.user)
        event.weather = wx or {}
        event.save(update_fields=["weather"])
        options = []
        for cand, reason in picks:
            pieces = sorted(cand.pieces, key=lambda i: CATEGORY_ORDER.get(i.category, 9))
            options.append(
                {
                    "item_ids": [p.id for p in pieces],
                    "items": ItemSerializer(pieces, many=True, context={"request": request}).data,
                    "reason": reason,
                }
            )
        message = ""
        if not options:
            missing = engine.missing_pieces(list(Item.objects.filter(owner=request.user)))
            label = engine.OCCASIONS[event.occasion]["label"].lower()
            message = (
                f"Add {' and '.join(missing)} to get outfit ideas."
                if missing
                else f"Nothing in your almirah suits a {label} occasion in that weather yet."
            )
        return Response({"weather": wx, "options": options, "message": message})

    @action(detail=True, methods=["post"])
    def choose(self, request, pk=None):
        """Save the chosen outfit: {"item_ids": [...], "reason": "..."}."""
        event = self.get_object()
        ids = request.data.get("item_ids")
        if not isinstance(ids, list) or not ids:
            return Response({"item_ids": ["Choose at least one piece."]}, status=400)
        items = list(Item.objects.filter(owner=request.user, id__in=ids))
        if len(items) != len(set(ids)):
            return Response({"item_ids": ["Some of those pieces aren't in your almirah."]}, status=400)
        with transaction.atomic():
            event.items.set(items)
            event.reason = str(request.data.get("reason", ""))[:500]
            event.save(update_fields=["reason"])
        return Response(self.get_serializer(event).data)

    @action(detail=True, methods=["post"])
    def wear(self, request, pk=None):
        """Log the event's outfit as worn today."""
        event = self.get_object()
        _log_worn(event.items.all(), timezone.localdate())
        return Response(self.get_serializer(event).data)


class TripViewSet(viewsets.ModelViewSet):
    """Trips: an outfit for each day and a packing list. PATCH {"packed": [...]} to tick items."""

    serializer_class = TripSerializer
    pagination_class = None
    http_method_names = ["get", "post", "patch", "delete"]

    def get_queryset(self):
        return Trip.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        place, lat, lon = _resolve_place(serializer.validated_data["place"])
        trip = serializer.save(owner=self.request.user, place=place, lat=lat, lon=lon)
        trip.plan = planner.plan_trip(trip, self.request.user)
        trip.save(update_fields=["plan"])

    def perform_update(self, serializer):
        # Only the packing ticks change after creation; to change the trip, plan a new one.
        packed = serializer.validated_data.get("packed")
        trip = serializer.instance
        if packed is not None:
            allowed = {i for d in trip.plan.get("days", []) for i in d.get("item_ids", [])}
            trip.packed = [i for i in packed if i in allowed]
            trip.save(update_fields=["packed"])

    @action(detail=True, methods=["post"])
    def replan(self, request, pk=None):
        """Plan again with the latest closet and weather (keeps ticks for items still packed)."""
        trip = self.get_object()
        trip.plan = planner.plan_trip(trip, request.user)
        allowed = {i for d in trip.plan["days"] for i in d["item_ids"]}
        trip.packed = [i for i in trip.packed if i in allowed]
        trip.save(update_fields=["plan", "packed"])
        return Response(self.get_serializer(trip).data)


@api_view(["GET"])
def insights(request):
    """What's missing: outfits per occasion, pieces that would add the most, forgotten clothes."""
    items = list(Item.objects.filter(owner=request.user))
    counts = gaps.count_outfits(items)
    today = timezone.localdate()
    context = {"request": request}
    return Response(
        {
            "item_count": len(items),
            "coverage": [
                {"occasion": k, "label": engine.OCCASIONS[k]["label"], "outfits": n} for k, n in counts.items()
            ],
            "suggestions": gaps.gap_suggestions(items),
            "forgotten": [
                {"item": ItemSerializer(item, context=context).data, "days": days}
                for item, days in gaps.forgotten(items, today)
            ],
        }
    )
