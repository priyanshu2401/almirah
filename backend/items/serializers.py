from rest_framework import serializers

from .models import Item


class ItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = Item
        fields = [
            "id",
            "image",
            "show_original",
            "bg_status",
            "name",
            "category",
            "subcategory",
            "style",
            "colors",
            "pattern",
            "fabric",
            "formality",
            "seasons",
            "tags",
            "ai_status",
            "ai_error",
            "times_worn",
            "last_worn",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "bg_status",
            "tags",
            "ai_status",
            "ai_error",
            "times_worn",
            "last_worn",
            "created_at",
            "updated_at",
        ]

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # Relative URLs ("/media/items/x.jpg") so photos load through whichever
        # address the app is opened on (Vite proxy in dev, same domain in production).
        # "image" is the photo to display; the other two let the app offer a switch.
        display = instance.display_image
        data["image"] = display.url if display else None
        data["original_image"] = instance.image.url if instance.image else None
        data["cutout_image"] = instance.cutout.url if instance.cutout else None
        return data

    SEASONS = ("summer", "monsoon", "winter")

    def validate_name(self, value):
        return value.strip()

    def validate_subcategory(self, value):
        return value.strip().lower()

    def validate_pattern(self, value):
        return value.strip().lower()

    def validate_fabric(self, value):
        return value.strip().lower()

    def validate_colors(self, value):
        if not isinstance(value, list) or not all(isinstance(c, str) for c in value):
            raise serializers.ValidationError("Colours must be a list of names, e.g. [\"navy\", \"white\"].")
        colors = [c.strip().lower() for c in value if c.strip()]
        if len(colors) > 5:
            raise serializers.ValidationError("Up to 5 colours, main colour first.")
        return list(dict.fromkeys(colors))

    def validate_seasons(self, value):
        if not isinstance(value, list) or any(s not in self.SEASONS for s in value):
            raise serializers.ValidationError("Seasons can be summer, monsoon and/or winter.")
        return [s for s in self.SEASONS if s in value]  # keep a stable order

    def validate_formality(self, value):
        if value is not None and not 1 <= value <= 5:
            raise serializers.ValidationError("Formality must be between 1 and 5.")
        return value
