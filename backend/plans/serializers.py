from django.utils import timezone
from rest_framework import serializers

from items.models import Item
from items.serializers import ItemSerializer
from outfits import engine
from outfits.serializers import CATEGORY_ORDER

from .models import Event, Trip
from .planner import packing_list

MAX_TRIP_DAYS = 14


def _validate_occasion(value):
    if value not in engine.OCCASIONS:
        raise serializers.ValidationError(f"Occasion must be one of: {', '.join(engine.OCCASIONS)}.")
    return value


def _items_data(items, context):
    items = sorted(items, key=lambda i: CATEGORY_ORDER.get(i.category, 9))
    return ItemSerializer(items, many=True, context=context).data


class EventSerializer(serializers.ModelSerializer):
    items = serializers.SerializerMethodField()

    class Meta:
        model = Event
        fields = ["id", "title", "date", "occasion", "place", "items", "reason", "weather"]
        read_only_fields = ["items", "reason", "weather"]

    def get_items(self, event):
        return _items_data(event.items.all(), self.context)

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Give the event a name, like “Riya's wedding”.")
        return value

    def validate_occasion(self, value):
        return _validate_occasion(value)

    def validate_date(self, value):
        if value < timezone.localdate():
            raise serializers.ValidationError("Pick today or a later date.")
        return value

    def validate_place(self, value):
        return value.strip()


class TripSerializer(serializers.ModelSerializer):
    end_date = serializers.DateField(read_only=True)
    days = serializers.SerializerMethodField()
    packing = serializers.SerializerMethodField()
    notes = serializers.SerializerMethodField()

    class Meta:
        model = Trip
        fields = ["id", "name", "place", "start_date", "end_date", "occasions", "days", "packing", "notes", "packed"]
        read_only_fields = ["days", "packing", "notes"]

    def _items_by_id(self, trip):
        cache = self.context.setdefault("_trip_items", {})
        if trip.id not in cache:
            ids = {i for d in trip.plan.get("days", []) for i in d.get("item_ids", [])}
            cache[trip.id] = {i.id: i for i in Item.objects.filter(owner=trip.owner, id__in=ids)}
        return cache[trip.id]

    def get_days(self, trip):
        by_id = self._items_by_id(trip)
        days = []
        for d in trip.plan.get("days", []):
            items = [by_id[i] for i in d.get("item_ids", []) if i in by_id]
            days.append({**{k: v for k, v in d.items() if k != "item_ids"}, "items": _items_data(items, self.context)})
        return days

    def get_packing(self, trip):
        by_id = self._items_by_id(trip)
        packed = set(trip.packed or [])
        rows = packing_list(trip.plan, by_id)
        data = {i["id"]: i for i in _items_data([by_id[r["item_id"]] for r in rows], self.context)}
        return [{"item": data[r["item_id"]], "days": r["days"], "packed": r["item_id"] in packed} for r in rows]

    def get_notes(self, trip):
        return trip.plan.get("notes", [])

    def validate_start_date(self, value):
        if value < timezone.localdate():
            raise serializers.ValidationError("Trips can start today or later.")
        return value

    def validate_occasions(self, value):
        if not isinstance(value, list) or not 1 <= len(value) <= MAX_TRIP_DAYS:
            raise serializers.ValidationError(f"A trip can be 1 to {MAX_TRIP_DAYS} days.")
        return [_validate_occasion(v) for v in value]

    def validate_place(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Where are you going?")
        return value

    def validate_packed(self, value):
        if not isinstance(value, list) or not all(isinstance(v, int) for v in value):
            raise serializers.ValidationError("Packed must be a list of item ids.")
        return sorted(set(value))
