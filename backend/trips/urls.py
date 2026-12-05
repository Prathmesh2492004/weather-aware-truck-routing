from django.urls import path

from . import views

urlpatterns = [
    path("", views.index),
    path("health/", views.health),
    path("geocode/", views.geocode),
    path("trips/plan/", views.plan),
    path("trips/heatmap/", views.heatmap),
]
