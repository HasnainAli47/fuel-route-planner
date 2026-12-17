from django.urls import path

from planner import views

urlpatterns = [
    path("", views.map_page, name="map"),
    path("api/route/", views.RouteView.as_view(), name="route"),
    path("api/places/", views.PlacesView.as_view(), name="places"),
]
