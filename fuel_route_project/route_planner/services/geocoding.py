import requests
from django.conf import settings


class GeocodingError(Exception):
    pass


def _geoapify(address: str) -> dict | None:
    """
    Geoapify Geocoding API — free tier, 3000 req/day, works from any server IP.
    Requires GEOAPIFY_API_KEY in .env
    """
    api_key = getattr(settings, 'GEOAPIFY_API_KEY', None)
    if not api_key:
        return None

    try:
        response = requests.get(
            'https://api.geoapify.com/v1/geocode/search',
            params={
                'text': address,
                'filter': 'countrycode:us',
                'limit': 1,
                'format': 'json',
                'apiKey': api_key,
            },
            timeout=10,
        )
        response.raise_for_status()
        results = response.json().get('results', [])
    except requests.Timeout:
        raise GeocodingError(f'Geocoding timed out for "{address}". Please try again.')
    except requests.RequestException as exc:
        raise GeocodingError(f'Geocoding request failed: {exc}')

    if not results:
        return None

    r = results[0]
    city  = r.get('city') or r.get('county') or ''
    state = r.get('state_code') or r.get('state') or ''
    return {
        'lat': float(r['lat']),
        'lon': float(r['lon']),
        'display_name': f"{city}, {state}".strip(', '),
    }


def _nominatim(address: str) -> dict | None:
    """
    Nominatim (OpenStreetMap) — free, no key, US-restricted.
    Works on local machines; may 403 on cloud/server IPs.
    Used as fallback when GEOAPIFY_API_KEY is not set.
    """
    try:
        response = requests.get(
            'https://nominatim.openstreetmap.org/search',
            params={
                'q': address,
                'format': 'json',
                'countrycodes': 'us',
                'limit': 1,
                'addressdetails': 1,
            },
            headers={'User-Agent': 'FuelRouteOptimizer/1.0'},
            timeout=10,
        )
        response.raise_for_status()
        results = response.json()
    except requests.RequestException:
        return None

    if not results:
        return None

    r = results[0]
    return {
        'lat': float(r['lat']),
        'lon': float(r['lon']),
        'display_name': r.get('display_name', address),
    }


def geocode_location(address: str) -> dict:
    """
    Convert a plain-text US address to lat/lon.

    Priority:
      1. Geoapify  — set GEOAPIFY_API_KEY in .env (recommended for any server)
      2. Nominatim — automatic fallback, works on local machines without a key

    Returns: {'lat': float, 'lon': float, 'display_name': str}
    Raises:  GeocodingError if the address cannot be resolved.
    """
    result = _geoapify(address) or _nominatim(address)

    if not result:
        raise GeocodingError(
            f'Could not find "{address}" within the United States. '
            'Try a more specific address, e.g. "Chicago, IL" or "Dallas, TX".'
        )

    return result