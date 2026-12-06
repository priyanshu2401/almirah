from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from .models import Item
from .serializers import ItemSerializer


class ItemViewSet(viewsets.ModelViewSet):
    """CRUD for clothing items.

    Filters: ?category=top&style=ethnic
    """

    serializer_class = ItemSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        qs = Item.objects.all()
        user = self.request.user
        if user.is_authenticated:
            qs = qs.filter(owner=user)
        for field in ("category", "style"):
            value = self.request.query_params.get(field)
            if value:
                qs = qs.filter(**{field: value})
        return qs

    def perform_create(self, serializer):
        user = self.request.user
        serializer.save(owner=user if user.is_authenticated else None)

    @action(detail=True, methods=["post"])
    def wore(self, request, pk=None):
        """Log that the item was worn today."""
        item = self.get_object()
        item.times_worn += 1
        item.last_worn = timezone.localdate()
        item.save(update_fields=["times_worn", "last_worn", "updated_at"])
        return Response(self.get_serializer(item).data)
