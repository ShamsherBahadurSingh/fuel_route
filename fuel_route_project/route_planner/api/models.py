from django.db import models


class FuelStation(models.Model):
    opis_id = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=200)
    address = models.CharField(max_length=300, blank=True)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=2, db_index=True)
    zip_code = models.CharField(max_length=10, blank=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    price = models.FloatField(help_text='Retail price per gallon in USD')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=['latitude', 'longitude'], name='station_coords_idx'),
            models.Index(fields=['state', 'price'], name='station_state_price_idx'),
        ]

    def __str__(self):
        return f"{self.name} — {self.city}, {self.state} (${self.price:.3f})"
