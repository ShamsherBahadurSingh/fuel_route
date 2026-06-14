import requests
from django.conf import settings


class RoutingError(Exception):
    pass


def get_route(start: dict, finish: dict) -> dict:
    """
    Fetch a driving route between two coordinate pairs via the OSRM API.
    This makes exactly one HTTP call to the routing service.

    start / finish: dicts with 'lat' and 'lon' keys

    Returns:
        {
            'distance_miles': float,
            'duration_seconds': float,
            'coordinates': list of [lon, lat],   # raw OSRM geometry
        }
    """
    coords = f"{start['lon']},{start['lat']};{finish['lon']},{finish['lat']}"
    url = f"{settings.OSRM_BASE_URL}/route/v1/driving/{coords}"

    params = {
        'overview': 'full',
        'geometries': 'geojson',
        'steps': 'false',
    }

    try:
        response = requests.get(url, params=params, timeout=20)
        response.raise_for_status()
        data = response.json()
    except requests.Timeout:
        raise RoutingError('Routing service timed out. Please try again.')
    except requests.RequestException as exc:
        raise RoutingError(f'Routing request failed: {exc}')

    if data.get('code') != 'Ok' or not data.get('routes'):
        raise RoutingError('No drivable route found between the given locations.')

    route = data['routes'][0]

    return {
        'distance_miles': route['distance'] * 0.000621371,
        'duration_seconds': route['duration'],
        'coordinates': route['geometry']['coordinates'],
    }
