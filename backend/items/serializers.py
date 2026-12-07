from rest_framework import serializers

from .models import Item


class ItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = Item
        fields = [
            "id",
            "image",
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
        # Relative URL ("/media/items/x.jpg") so photos load through whichever
        # address the app is opened on (Vite proxy in dev, same domain in production).
        data["image"] = instance.image.url if instance.image else None
        return data

    def validate_formality(self, value):
        if value is not None and not 1 <= value <= 5:
            raise serializers.ValidationError("Formality must be between 1 and 5.")
        return value
