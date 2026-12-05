from django.urls import include, path

from trips.views import index

urlpatterns = [
    path("", index),
    path("api/", include("trips.urls")),
]
