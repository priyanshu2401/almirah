from rest_framework import serializers

from items.serializers import ItemSerializer

from .models import Outfit

# Display order of pieces within an outfit card.
CATEGORY_ORDER = {"outerwear": 0, "top": 1, "one_piece": 1, "bottom": 2, "footwear": 3, "accessory": 4}


class OutfitSerializer(serializers.ModelSerializer):
    items = serializers.SerializerMethodField()

    class Meta:
        model = Outfit
        fields = ["id", "date", "occasion", "items", "reason", "status", "feedback"]

    def get_items(self, outfit):
        items = sorted(outfit.items.all(), key=lambda i: CATEGORY_ORDER.get(i.category, 9))
        return ItemSerializer(items, many=True, context=self.context).data
