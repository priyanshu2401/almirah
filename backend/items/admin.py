from django.contrib import admin

from .models import Item


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "category", "subcategory", "style", "times_worn", "last_worn")
    list_filter = ("category", "style")
    search_fields = ("name", "subcategory")
