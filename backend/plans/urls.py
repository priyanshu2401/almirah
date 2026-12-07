from django.urls import path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("events", views.EventViewSet, basename="event")
router.register("trips", views.TripViewSet, basename="trip")

urlpatterns = [path("insights/", views.insights, name="insights"), *router.urls]
