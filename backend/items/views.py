from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

import os

from django.core.files.base import ContentFile

from . import cutout, tagging
from .models import Item
from .serializers import ItemSerializer


def run_cutout(item):
    """Remove the photo's background. Never raises: the outcome is stored on the item."""
    if not cutout.cutout_enabled():
        item.bg_status = Item.BgStatus.OFF
        item.save(update_fields=["bg_status", "updated_at"])
        return

    try:
        with item.image.open("rb") as f:
            data = cutout.cut_out(f)
    except cutout.CutoutError:
        item.bg_status = Item.BgStatus.FAILED
        item.save(update_fields=["bg_status", "updated_at"])
        return

    if item.cutout:
        item.cutout.delete(save=False)  # replace an older cut-out
    stem = os.path.splitext(os.path.basename(item.image.name))[0]
    item.cutout.save(f"{stem}.webp", ContentFile(data), save=False)
    item.bg_status = Item.BgStatus.DONE
    item.save(update_fields=["cutout", "bg_status", "updated_at"])


def run_tagging(item, *, overwrite=False):
    """Tag an item's photo with AI. Never raises: the outcome is stored on the item."""
    if not tagging.tagging_enabled():
        item.ai_status = Item.AiStatus.OFF
        item.ai_error = ""
        item.save(update_fields=["ai_status", "ai_error", "updated_at"])
        return

    # The cut-out gives the model a clean view of the garment, without the bed or room.
    source = item.cutout or item.image
    try:
        with source.open("rb") as f:
            tags = tagging.tag_image(f)
    except tagging.TaggingError as exc:
        item.ai_status = Item.AiStatus.FAILED
        item.ai_error = str(exc)[:300]
        item.save(update_fields=["ai_status", "ai_error", "updated_at"])
        return

    if not tags.is_clothing:
        item.ai_status = Item.AiStatus.NOT_CLOTHING
        item.ai_error = ""
        item.tags = tags.model_dump()
        item.save(update_fields=["ai_status", "ai_error", "tags", "updated_at"])
        return

    tagging.apply_tags(item, tags, overwrite=overwrite)
    item.ai_status = Item.AiStatus.DONE
    item.ai_error = ""
    item.save()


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
        item = serializer.save(owner=user if user.is_authenticated else None)
        # Synchronous for now (a few seconds); moves to a Celery task in a later phase.
        run_cutout(item)
        run_tagging(item)

    def perform_destroy(self, instance):
        # Remove the photo files along with the database row.
        for field in (instance.image, instance.cutout):
            if field:
                field.delete(save=False)
        instance.delete()

    @action(detail=True, methods=["post"], url_path="remove-background")
    def remove_background(self, request, pk=None):
        """Run background removal again (for items added before it was switched on)."""
        item = self.get_object()
        run_cutout(item)
        item.refresh_from_db()
        return Response(self.get_serializer(item).data)

    @action(detail=True, methods=["post"])
    def retag(self, request, pk=None):
        """Run AI tagging again. Pass {"overwrite": true} to replace values you set yourself."""
        item = self.get_object()
        overwrite = str(request.data.get("overwrite", "")).lower() in ("1", "true", "yes")
        run_tagging(item, overwrite=overwrite)
        item.refresh_from_db()
        return Response(self.get_serializer(item).data)

    @action(detail=True, methods=["post"])
    def wore(self, request, pk=None):
        """Log that the item was worn today."""
        item = self.get_object()
        item.times_worn += 1
        item.last_worn = timezone.localdate()
        item.save(update_fields=["times_worn", "last_worn", "updated_at"])
        return Response(self.get_serializer(item).data)
