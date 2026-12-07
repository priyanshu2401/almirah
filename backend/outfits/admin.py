from django.contrib import admin

from .models import Outfit


@admin.register(Outfit)
class OutfitAdmin(admin.ModelAdmin):
    list_display = ("id", "date", "occasion", "combo_key", "status", "reason")
    list_filter = ("date", "occasion", "status")
