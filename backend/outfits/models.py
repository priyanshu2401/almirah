from django.conf import settings
from django.db import models

from items.models import Item


class Outfit(models.Model):
    """An outfit suggested for a given day and occasion."""

    class Status(models.TextChoices):
        SUGGESTED = "suggested", "Suggested"
        WORN = "worn", "Worn"
        DISMISSED = "dismissed", "Swapped for other ideas"

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="outfits",
        null=True,
        blank=True,
    )
    date = models.DateField()
    occasion = models.CharField(max_length=20)
    items = models.ManyToManyField(Item, related_name="outfits")
    # Sorted item ids, e.g. "3-7-12": identifies the combination and lets us
    # notice when one of its items has been deleted.
    combo_key = models.CharField(max_length=100)
    reason = models.TextField(blank=True)
    weather = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SUGGESTED)

    class Feedback(models.TextChoices):
        NONE = "", "No feedback"
        LIKE = "like", "Liked"
        DISLIKE = "dislike", "Not for me"

    feedback = models.CharField(max_length=10, choices=Feedback.choices, blank=True, default="")
    position = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position", "id"]
        indexes = [models.Index(fields=["date", "occasion"])]

    def __str__(self):
        return f"{self.date} {self.occasion}: {self.combo_key}"

    @property
    def item_ids(self):
        return [int(i) for i in self.combo_key.split("-") if i]
