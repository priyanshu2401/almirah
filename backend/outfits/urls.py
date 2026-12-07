from django.urls import path

from . import views

urlpatterns = [
    path("outfits/today/", views.today, name="outfits-today"),
    path("outfits/<int:pk>/wear/", views.wear, name="outfit-wear"),
    path("outfits/<int:pk>/feedback/", views.feedback, name="outfit-feedback"),
]
