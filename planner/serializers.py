from django.conf import settings
from rest_framework import serializers


class RouteQuery(serializers.Serializer):
    start = serializers.CharField(max_length=200)
    finish = serializers.CharField(max_length=200)
    stop_penalty = serializers.FloatField(
        min_value=0, max_value=500, default=settings.DEFAULT_STOP_PENALTY
    )
    fuel_at_start = serializers.IntegerField(
        min_value=settings.RESERVE_MILES,
        max_value=settings.VEHICLE_RANGE_MILES,
        default=settings.RESERVE_MILES,
    )
