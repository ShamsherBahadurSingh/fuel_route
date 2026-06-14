from math import radians, sin, cos, sqrt, atan2
import numpy as np

EARTH_RADIUS_MILES = 3958.8
MAX_RANGE_MILES = 500
MPG = 10
MAX_DETOUR_MILES = 5


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return EARTH_RADIUS_MILES * 2 * atan2(sqrt(a), sqrt(1 - a))


def build_route_index(osrm_coordinates: list) -> list:
    """
    Convert OSRM's [lon, lat] coordinate list into (lat, lon, cumulative_miles) tuples.
    """
    points = []
    for i, (lon, lat) in enumerate(osrm_coordinates):
        if i == 0:
            points.append((lat, lon, 0.0))
        else:
            prev_lat, prev_lon, prev_dist = points[-1]
            d = haversine(prev_lat, prev_lon, lat, lon)
            points.append((lat, lon, prev_dist + d))
    return points


def subsample_route(route_points: list, interval_miles: float = 1.0) -> list:
    """
    Reduce a dense route polyline to one point per interval_miles.
    Keeps the first and last points always.
    """
    if not route_points:
        return []
    sampled = [route_points[0]]
    for point in route_points[1:]:
        if point[2] - sampled[-1][2] >= interval_miles:
            sampled.append(point)
    if sampled[-1] is not route_points[-1]:
        sampled.append(route_points[-1])
    return sampled


def find_stations_on_route(all_stations, route_points: list, max_detour: float = MAX_DETOUR_MILES) -> list:
    """
    Identify fuel stations within max_detour miles of the route using vectorized numpy math.

    Steps:
      1. Quick bounding-box pre-filter to discard stations far outside the route corridor.
      2. Approximate planar distance to each route point (fast).
      3. Exact haversine check only for near candidates.

    Returns a list of station dicts sorted by their position along the route.
    """
    if not route_points or not all_stations:
        return []

    lats = [p[0] for p in route_points]
    lons = [p[1] for p in route_points]
    lat_buf = max_detour / 69.0
    lon_buf = max_detour / 50.0

    min_lat = min(lats) - lat_buf
    max_lat = max(lats) + lat_buf
    min_lon = min(lons) - lon_buf
    max_lon = max(lons) + lon_buf

    candidates = [
        s for s in all_stations
        if min_lat <= s.latitude <= max_lat and min_lon <= s.longitude <= max_lon
    ]
    if not candidates:
        return []

    route_lats = np.array(lats, dtype=np.float64)
    route_lons = np.array(lons, dtype=np.float64)
    route_dists = np.array([p[2] for p in route_points], dtype=np.float64)

    result = []
    for station in candidates:
        dlat = (route_lats - station.latitude) * 69.0
        dlon = (route_lons - station.longitude) * 50.0
        approx = np.sqrt(dlat ** 2 + dlon ** 2)
        nearest_idx = int(np.argmin(approx))

        if approx[nearest_idx] > max_detour * 1.5:
            continue

        exact_dist = haversine(
            station.latitude, station.longitude,
            float(route_lats[nearest_idx]), float(route_lons[nearest_idx]),
        )
        if exact_dist <= max_detour:
            result.append({
                'id': station.id,
                'name': station.name,
                'address': station.address,
                'city': station.city,
                'state': station.state,
                'latitude': float(station.latitude),
                'longitude': float(station.longitude),
                'price': float(station.price),
                'dist': float(route_dists[nearest_idx]),
            })

    return sorted(result, key=lambda x: x['dist'])


MIN_FILL_MILES = 50   # never record a stop for less than 5 gallons worth of fuel


def optimize_fuel_stops(stations_on_route: list, total_distance: float) -> list:
    """
    Greedy fuel-stop optimizer with forward-looking skip logic.

    Core rules:
      1. Among reachable stations, always target the cheapest one.
      2. If the cheapest reachable station is also reachable from a CHEAPER station
         that we already have enough fuel to reach, go to the cheaper one directly —
         skip the intermediate stop entirely.
      3. At each stop, fill the tank fully when this is the cheapest option within
         range; otherwise fill just enough to reach the next cheaper station.
      4. Suppress stops where the fill would be under MIN_FILL_MILES (5 gallons) —
         the fuel saving is negligible and the stop is not worth the detour time.
    """
    pos = 0.0
    fuel = float(MAX_RANGE_MILES)
    stops = []
    n = len(stations_on_route)
    ptr = 0

    while pos + fuel < total_distance:
        while ptr < n and stations_on_route[ptr]['dist'] <= pos:
            ptr += 1

        # All stations reachable with current fuel
        reachable = [
            j for j in range(ptr, n)
            if stations_on_route[j]['dist'] <= pos + fuel
        ]

        if not reachable:
            raise ValueError(
                f'No fuel station reachable from mile {pos:.0f} '
                f'(remaining range: {fuel:.0f} mi). '
                'Station data may not cover this route corridor.'
            )

        # Cheapest station reachable right now
        best = min(reachable, key=lambda j: stations_on_route[j]['price'])
        station = stations_on_route[best]
        fuel_on_arrival = fuel - (station['dist'] - pos)

        # Look ahead: cheapest station within one full tank from this stop
        future_cheaper = next(
            (
                stations_on_route[k]
                for k in range(best + 1, n)
                if stations_on_route[k]['dist'] <= station['dist'] + MAX_RANGE_MILES
                and stations_on_route[k]['price'] < station['price']
            ),
            None,
        )

        can_reach_finish = (total_distance - station['dist']) <= MAX_RANGE_MILES

        if can_reach_finish:
            fill = max(0.0, (total_distance - station['dist']) - fuel_on_arrival)
        elif future_cheaper:
            needed = future_cheaper['dist'] - station['dist']
            fill = max(0.0, min(needed - fuel_on_arrival, MAX_RANGE_MILES - fuel_on_arrival))
        else:
            fill = MAX_RANGE_MILES - fuel_on_arrival

        # Skip trivial top-offs — not worth a detour for under 5 gallons.
        # We still track the fuel consumption correctly.
        if fill >= MIN_FILL_MILES:
            gallons = fill / MPG
            cost = gallons * station['price']
            stops.append({
                **station,
                'gallons_bought': round(gallons, 2),
                'cost': round(cost, 2),
            })

        fuel = fuel_on_arrival + fill
        pos = station['dist']
        ptr = best + 1

    return stops
