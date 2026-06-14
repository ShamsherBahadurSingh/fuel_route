from django.contrib import admin
from route_planner.api.models import FuelStation


@admin.register(FuelStation)
class FuelStationAdmin(admin.ModelAdmin):
    list_display = ('name', 'city', 'state', 'price', 'latitude', 'longitude', 'updated_at')
    list_filter = ('state',)
    search_fields = ('name', 'city', 'state', 'opis_id')
    ordering = ('state', 'city', 'name')
    readonly_fields = ('updated_at',)
