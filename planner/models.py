from django.db import models


class Place(models.Model):
    """A US town, used to turn "Chicago, IL" into coordinates without calling a geocoder."""

    name = models.CharField(max_length=120)
    key = models.CharField(max_length=120)
    state = models.CharField(max_length=2)
    latitude = models.FloatField()
    longitude = models.FloatField()
    population = models.PositiveIntegerField(default=0)

    class Meta:
        indexes = [models.Index(fields=["key", "state"])]

    def __str__(self):
        return f"{self.name}, {self.state}"


class Station(models.Model):
    opis_id = models.PositiveIntegerField(unique=True)
    name = models.CharField(max_length=160)
    address = models.CharField(max_length=200)
    city = models.CharField(max_length=120)
    state = models.CharField(max_length=2)
    price = models.DecimalField(max_digits=7, decimal_places=4, help_text="USD per gallon")
    latitude = models.FloatField()
    longitude = models.FloatField()

    def __str__(self):
        return f"{self.name} ({self.city}, {self.state})"
