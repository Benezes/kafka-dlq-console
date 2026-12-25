from django.urls import path

from apps.common import views

urlpatterns = [
    path("health/", views.health, name="health"),
    path("ready/", views.ready, name="ready"),
    path("csrf/", views.csrf, name="csrf"),
]
