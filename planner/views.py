from urllib.parse import urlencode

from django.shortcuts import render
from django.urls import reverse
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Place
from .serializers import RouteQuery
from .services.errors import PlanError
from .services.places import place_key
from .services.trip import plan_trip


class RouteView(APIView):
    """GET /api/route/?start=Chicago, IL&finish=Dallas, TX"""

    def get(self, request):
        query = RouteQuery(data=request.query_params)
        query.is_valid(raise_exception=True)
        q = query.validated_data
        try:
            plan = plan_trip(q["start"], q["finish"], q["stop_penalty"], q["fuel_at_start"])
        except PlanError as exc:
            return Response({"detail": str(exc)}, status=exc.status)
        map_path = f"{reverse('map')}?{urlencode(q)}"
        return Response({"map_url": request.build_absolute_uri(map_path), **plan})


class PlacesView(APIView):
    """Town suggestions for the search boxes."""

    def get(self, request):
        key = place_key(request.query_params.get("q", "").split(",")[0])
        if len(key) < 2:
            return Response([])
        matches = Place.objects.filter(key__startswith=key).order_by("-population")[:8]
        return Response([str(place) for place in matches])


def map_page(request):
    return render(request, "planner/map.html")
