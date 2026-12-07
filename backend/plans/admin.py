from django.contrib import admin

from .models import Event, Trip


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("id", "owner", "date", "title", "occasion", "place")


@admin.register(Trip)
class TripAdmin(admin.ModelAdmin):
    list_display = ("id", "owner", "place", "start_date")
