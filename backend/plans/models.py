from django.conf import settings
from django.db import models

from items.models import Item


class Event(models.Model):
    """Something coming up that needs an outfit: a wedding, an interview, a party."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="events")
    title = models.CharField(max_length=100)
    date = models.DateField()
    occasion = models.CharField(max_length=20, default="casual")
    place = models.CharField(max_length=120, blank=True)  # blank = home city
    lat = models.FloatField(null=True, blank=True)
    lon = models.FloatField(null=True, blank=True)
    items = models.ManyToManyField(Item, blank=True, related_name="events")  # the chosen outfit
    reason = models.TextField(blank=True)
    weather = models.JSONField(default=dict, blank=True)  # snapshot from the last outfit ideas
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "id"]

    def __str__(self):
        return f"{self.date} {self.title}"


class Trip(models.Model):
    """A trip with an outfit per day and a packing list."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="trips")
    name = models.CharField(max_length=100, blank=True)
    place = models.CharField(max_length=120)
    lat = models.FloatField()
    lon = models.FloatField()
    start_date = models.DateField()
    occasions = models.JSONField(default=list)  # one occasion per day, e.g. ["casual", "festive"]
    # {"days": [{"date", "occasion", "weather", "item_ids", "reason"}], "notes": [...]}
    plan = models.JSONField(default=dict, blank=True)
    packed = models.JSONField(default=list, blank=True)  # item ids ticked off the packing list
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["start_date", "id"]

    def __str__(self):
        return f"{self.place} from {self.start_date}"

    @property
    def end_date(self):
        from datetime import timedelta

        return self.start_date + timedelta(days=max(len(self.occasions), 1) - 1)
