from django.urls import path

from trips import views

urlpatterns = [
    path("api/health", views.health),
    path("api/health/providers", views.providers),
    path("api/geocode", views.geocode),
    path("api/plan", views.plan),
    path("api/heatmap", views.heatmap),
]
