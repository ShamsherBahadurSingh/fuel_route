import csv
import os
import time
import requests
from django.core.management.base import BaseCommand, CommandError
from django.conf import settings
from route_planner.api.models import FuelStation

US_STATES = {
    'AL','AK','AZ','AR','CA','CO','CT','DE','FL','GA','HI','ID','IL','IN','IA',
    'KS','KY','LA','ME','MD','MA','MI','MN','MS','MO','MT','NE','NV','NH','NJ',
    'NM','NY','NC','ND','OH','OK','OR','PA','RI','SC','SD','TN','TX','UT','VT',
    'VA','WA','WV','WI','WY','DC',
}

COLUMN_ALIASES = {
    'opis_id':   ['opis truckstop id', 'id', 'station_id', 'opis id', 'truckstop id'],
    'name':      ['truckstop name', 'name', 'station name', 'truckstopname'],
    'address':   ['address', 'street', 'street address'],
    'city':      ['city'],
    'state':     ['state'],
    'zip_code':  ['zip', 'zipcode', 'zip_code', 'postal code', 'zip code'],
    'price':     ['retail price', 'price', 'cost', 'costs', 'fuel price', 'regular price'],
    'latitude':  ['latitude', 'lat'],
    'longitude': ['longitude', 'lon', 'long', 'lng'],
}


def normalize(h):
    return h.strip().lower().replace('_', ' ')


def detect_columns(headers):
    normalized = [normalize(h) for h in headers]
    mapping = {}
    for field, aliases in COLUMN_ALIASES.items():
        for i, h in enumerate(normalized):
            if h in aliases:
                mapping[field] = i
                break
    return mapping


def load_city_lookup():
    """
    Build an offline city → (lat, lon) dictionary from the bundled US cities
    reference dataset (data/us_cities.csv, sourced from kelvins/US-Cities-Database).
    Returns a dict keyed by (city_lower, state_code_upper).
    """
    path = os.path.join(settings.BASE_DIR, 'data', 'us_cities.csv')
    if not os.path.exists(path):
        return {}

    lookup = {}
    with open(path, encoding='utf-8') as f:
        for row in csv.DictReader(f):
            key = (row['CITY'].strip().lower(), row['STATE_CODE'].strip().upper())
            try:
                lookup[key] = (float(row['LATITUDE']), float(row['LONGITUDE']))
            except (ValueError, KeyError):
                pass
    return lookup


def nominatim_geocode(address, city, state):
    """Last-resort online geocoding for cities not in the offline lookup."""
    query = f'{address}, {city}, {state}, USA' if address else f'{city}, {state}, USA'
    params = {'q': query, 'format': 'json', 'countrycodes': 'us', 'limit': 1}
    headers = {'User-Agent': settings.NOMINATIM_USER_AGENT}
    try:
        resp = requests.get(
            'https://nominatim.openstreetmap.org/search',
            params=params, headers=headers, timeout=6,
        )
        data = resp.json()
        if data:
            return float(data[0]['lat']), float(data[0]['lon'])
    except Exception:
        pass
    return None, None


class Command(BaseCommand):
    help = 'Load fuel station prices from a CSV file into the database'

    def add_arguments(self, parser):
        parser.add_argument(
            'csv_file',
            nargs='?',
            default=os.path.join(settings.BASE_DIR, 'data', 'fuel-prices.csv'),
            help='Path to the fuel prices CSV (default: data/fuel-prices.csv)',
        )
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Delete all existing records before loading',
        )

    def handle(self, *args, **options):
        csv_path = options['csv_file']
        if not os.path.exists(csv_path):
            raise CommandError(f'File not found: {csv_path}')

        if options['clear']:
            deleted, _ = FuelStation.objects.all().delete()
            self.stdout.write(f'Cleared {deleted} existing records.')

        city_lookup = load_city_lookup()
        self.stdout.write(
            f'Loaded offline city lookup: {len(city_lookup):,} entries'
        )

        created = updated = skipped = geocoded = online_geocoded = 0
        seen_opis_ids = set()

        with open(csv_path, newline='', encoding='utf-8-sig') as fh:
            reader = csv.reader(fh)
            headers = next(reader)
            cols = detect_columns(headers)

            required = ['name', 'city', 'state', 'price']
            missing = [f for f in required if f not in cols]
            if missing:
                raise CommandError(
                    f'Required columns not found: {missing}\n'
                    f'Detected headers: {headers}'
                )

            has_coords = 'latitude' in cols and 'longitude' in cols

            for row_num, row in enumerate(reader, start=2):
                try:
                    name     = row[cols['name']].strip()
                    city     = row[cols['city']].strip()
                    state    = row[cols['state']].strip().upper()
                    price_s  = row[cols['price']].strip().lstrip('$').replace(',', '')
                    price    = float(price_s)
                    address  = row[cols['address']].strip() if 'address' in cols else ''
                    zip_code = row[cols['zip_code']].strip() if 'zip_code' in cols else ''
                    opis_id  = row[cols['opis_id']].strip() if 'opis_id' in cols else f'row_{row_num}'

                    if not name or not city or not state or price <= 0:
                        skipped += 1
                        continue

                    if state not in US_STATES:
                        skipped += 1
                        continue

                    # Skip duplicate OPIS IDs (same station, different name spellings)
                    if opis_id in seen_opis_ids:
                        skipped += 1
                        continue
                    seen_opis_ids.add(opis_id)

                    # 1. Try coordinates directly from CSV
                    if has_coords:
                        try:
                            lat = float(row[cols['latitude']].strip())
                            lon = float(row[cols['longitude']].strip())
                        except (ValueError, IndexError):
                            lat, lon = None, None
                    else:
                        lat, lon = None, None

                    # 2. Offline city/state lookup (instant, no API call)
                    if lat is None:
                        coords = city_lookup.get((city.lower(), state))
                        if coords:
                            lat, lon = coords
                            geocoded += 1

                    # 3. Online fallback for any remaining gaps
                    if lat is None:
                        lat, lon = nominatim_geocode(address, city, state)
                        if lat is not None:
                            online_geocoded += 1
                            time.sleep(1.1)

                    if lat is None or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                        skipped += 1
                        continue

                    obj, was_created = FuelStation.objects.update_or_create(
                        opis_id=opis_id,
                        defaults={
                            'name': name,
                            'address': address,
                            'city': city,
                            'state': state,
                            'zip_code': zip_code,
                            'latitude': lat,
                            'longitude': lon,
                            'price': price,
                        },
                    )
                    if was_created:
                        created += 1
                    else:
                        updated += 1

                except (ValueError, IndexError) as exc:
                    self.stderr.write(f'Row {row_num} skipped — {exc}')
                    skipped += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Done.  Created: {created} | Updated: {updated} | '
                f'Skipped: {skipped}\n'
                f'       Offline geocoded: {geocoded} | Online geocoded: {online_geocoded}'
            )
        )
