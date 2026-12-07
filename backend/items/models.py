from django.conf import settings
from django.db import models


class Item(models.Model):
    """A single piece of clothing or accessory in a user's almirah."""

    class Category(models.TextChoices):
        TOP = "top", "Top"
        BOTTOM = "bottom", "Bottom"
        ONE_PIECE = "one_piece", "One-piece (dress, saree, jumpsuit)"
        OUTERWEAR = "outerwear", "Outerwear"
        FOOTWEAR = "footwear", "Footwear"
        ACCESSORY = "accessory", "Accessory"

    class Style(models.TextChoices):
        WESTERN = "western", "Western"
        ETHNIC = "ethnic", "Ethnic"
        FUSION = "fusion", "Fusion"

    class AiStatus(models.TextChoices):
        OFF = "off", "AI tagging switched off"
        DONE = "done", "Tagged by AI"
        NOT_CLOTHING = "not_clothing", "AI didn't find clothing in the photo"
        FAILED = "failed", "AI tagging failed"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="items",
        null=True,  # becomes required once authentication is added
        blank=True,
    )
    image = models.ImageField(upload_to="items/")
    name = models.CharField(max_length=120, blank=True)

    # Filled in by the AI tagging pipeline (next step); editable by the user.
    category = models.CharField(max_length=20, choices=Category.choices, blank=True)
    subcategory = models.CharField(max_length=60, blank=True)  # e.g. kurta, jeans, saree
    style = models.CharField(max_length=10, choices=Style.choices, blank=True)
    colors = models.JSONField(default=list, blank=True)  # e.g. ["navy", "white"]
    pattern = models.CharField(max_length=40, blank=True)  # solid, striped, floral...
    fabric = models.CharField(max_length=40, blank=True)
    formality = models.PositiveSmallIntegerField(null=True, blank=True)  # 1 casual - 5 formal
    seasons = models.JSONField(default=list, blank=True)  # ["summer", "monsoon", "winter"]
    tags = models.JSONField(default=dict, blank=True)  # raw AI output for reference
    ai_status = models.CharField(max_length=20, choices=AiStatus.choices, default=AiStatus.OFF)
    ai_error = models.CharField(max_length=300, blank=True)

    # Wear tracking
    times_worn = models.PositiveIntegerField(default=0)
    last_worn = models.DateField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name or f"{self.get_category_display() or 'Item'} #{self.pk}"
