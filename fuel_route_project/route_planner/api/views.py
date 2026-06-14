from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status

from route_planner.api.models import FuelStation
from route_planner.api.serializers import RouteRequestSerializer
from route_planner.services.geocoding import geocode_location, GeocodingError
from route_planner.services.routing import get_route, RoutingError
from route_planner.services.optimizer import (
    build_route_index,
    subsample_route,
    find_stations_on_route,
    optimize_fuel_stops,
    MAX_RANGE_MILES,
    MPG,
)
from route_planner.services.map_generator import generate_route_map


class RouteView(APIView):
    """
    POST /api/route/

    Body:
        {
            "start":  "New York, NY",
            "finish": "Los Angeles, CA"
        }

    Returns the optimal fuel-stop plan for the driving route,
    total fuel cost, and a link to an interactive map.
    """

    def post(self, request):
        serializer = RouteRequestSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        start_input = serializer.validated_data['start']
        finish_input = serializer.validated_data['finish']

        try:
            start_coords = geocode_location(start_input)
            finish_coords = geocode_location(finish_input)
        except GeocodingError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        try:
            route_data = get_route(start_coords, finish_coords)
        except RoutingError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_502_BAD_GATEWAY)

        route_points = build_route_index(route_data['coordinates'])
        sampled = subsample_route(route_points, interval_miles=0.5)
        total_distance = route_data['distance_miles']

        all_stations = list(FuelStation.objects.all())
        if not all_stations:
            return Response(
                {
                    'error': 'Fuel station data has not been loaded yet. '
                             'Run: python manage.py load_fuel_data'
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        stations_on_route = find_stations_on_route(all_stations, sampled)
        if not stations_on_route:
            return Response(
                {'error': 'No fuel stations were found along this route corridor.'},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            fuel_stops = optimize_fuel_stops(stations_on_route, total_distance)
        except ValueError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)

        map_url = generate_route_map(
            route_points=[(p[0], p[1]) for p in route_points[::8]],
            fuel_stops=fuel_stops,
            start=(start_coords['lat'], start_coords['lon']),
            finish=(finish_coords['lat'], finish_coords['lon']),
            start_label=start_input,
            finish_label=finish_input,
        )

        total_cost = sum(s['cost'] for s in fuel_stops)
        total_gallons = sum(s['gallons_bought'] for s in fuel_stops)

        return Response({
            'route': {
                'start': start_input,
                'finish': finish_input,
                'total_distance_miles': round(total_distance, 1),
                'estimated_duration_hours': round(route_data['duration_seconds'] / 3600, 1),
                'start_coordinates': {
                    'lat': start_coords['lat'],
                    'lon': start_coords['lon'],
                },
                'finish_coordinates': {
                    'lat': finish_coords['lat'],
                    'lon': finish_coords['lon'],
                },
            },
            'fuel_stops': [
                {
                    'sequence': i + 1,
                    'name': s['name'],
                    'address': s['address'],
                    'city': s['city'],
                    'state': s['state'],
                    'latitude': s['latitude'],
                    'longitude': s['longitude'],
                    'price_per_gallon': s['price'],
                    'miles_from_start': round(s['dist'], 1),
                    'gallons_bought': s['gallons_bought'],
                    'cost_at_stop': s['cost'],
                }
                for i, s in enumerate(fuel_stops)
            ],
            'summary': {
                'total_fuel_stops': len(fuel_stops),
                'total_gallons': round(total_gallons, 2),
                'total_fuel_cost': round(total_cost, 2),
                'avg_price_per_gallon': round(total_cost / total_gallons, 3) if total_gallons else 0.0,
                'vehicle_range_miles': MAX_RANGE_MILES,
                'vehicle_mpg': MPG,
            },
            'map_url': map_url,
        })


class HealthView(APIView):
    """GET /api/health/ — returns loaded station count as a quick sanity check."""

    def get(self, request):
        return Response({
            'status': 'ok',
            'stations_loaded': FuelStation.objects.count(),
        })
