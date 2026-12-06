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
            "times_worn",
            "last_worn",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["tags", "times_worn", "last_worn", "created_at", "updated_at"]

    def validate_formality(self, value):
        if value is not None and not 1 <= value <= 5:
            raise serializers.ValidationError("Formality must be between 1 and 5.")
        return value
