# Fuel Route Optimizer API

A Django REST API that plans the most cost-effective fuel stops for a road trip anywhere within the USA.

---

## Quick start

```bash
git clone <repo>
cd fuel_route_project

python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate

pip install -r requirements.txt
cp .env.example .env
```

---

## Database setup (PostgreSQL)

### 1. Create the database

```bash
psql -U postgres
CREATE DATABASE fuel_route;
\q
```

### 2. Set connection in `.env`

```env
DATABASE_URL=postgres://postgres:your_password@localhost:5432/fuel_route
```

Or use individual variables:

```env
POSTGRES_DB=fuel_route
POSTGRES_USER=postgres
POSTGRES_PASSWORD=your_password
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
```

> **SQLite fallback** — leave both blank and Django will use a local `db.sqlite3` file, useful if you want to run the project without PostgreSQL during development.

### 3. Run migrations and load stations

```bash
python manage.py migrate
python manage.py load_fuel_data      # loads all 6 600+ US stations (~2 seconds)
python manage.py runserver
```

The loader resolves coordinates from a bundled offline US cities reference (`data/us_cities.csv`). No external geocoding API is needed at load time.

---

## API reference

### `POST /api/route/`

Plan a fuel-optimised route between two US locations.

**Request**
```json
{
    "start":  "New York, NY",
    "finish": "Los Angeles, CA"
}
```

**Response**
```json
{
    "route": {
        "start": "New York, NY",
        "finish": "Los Angeles, CA",
        "total_distance_miles": 2789.4,
        "estimated_duration_hours": 40.2,
        "start_coordinates": { "lat": 40.7128, "lon": -74.006 },
        "finish_coordinates": { "lat": 34.0522, "lon": -118.2437 }
    },
    "fuel_stops": [
        {
            "sequence": 1,
            "name": "SHEETZ #770",
            "address": "I-71, EXIT 69 & US-42",
            "city": "London",
            "state": "OH",
            "latitude": 39.8862,
            "longitude": -83.4485,
            "price_per_gallon": 2.999,
            "miles_from_start": 508.3,
            "gallons_bought": 46.43,
            "cost_at_stop": 139.26
        }
    ],
    "summary": {
        "total_fuel_stops": 7,
        "total_gallons": 233.9,
        "total_fuel_cost": 722.76,
        "avg_price_per_gallon": 3.089,
        "vehicle_range_miles": 500,
        "vehicle_mpg": 10
    },
    "map_url": "http://localhost:8000/media/maps/route_abc123.html"
}
```

Open `map_url` in a browser for an interactive Folium map of the route and stops.

---

### `GET /api/health/`

```json
{ "status": "ok", "stations_loaded": 6614 }
```

---

## Optimisation algorithm

Greedy with one-step lookahead:

1. Among all reachable stations from the current position, target the cheapest.
2. At that stop, look ahead one full-tank range (500 mi) for a cheaper station.
   - If one exists → fill only enough to reach it.
   - If none exists → fill the tank completely.
3. Suppress stops requiring under 5 gallons — the saving doesn't justify the detour.

---

## External services

| Service | Purpose | Cost |
|---------|---------|------|
| Nominatim (OpenStreetMap) | Address → coordinates | Free |
| OSRM | Driving route + geometry | Free |
| Folium | Interactive HTML map | Free (Python lib) |

**API calls per request: 3** — 2 geocoding + 1 routing.

---

## Environment variables

| Variable | Default | Notes |
|----------|---------|-------|
| `SECRET_KEY` | insecure default | Change before deploying |
| `DEBUG` | `True` | Set `False` in production |
| `DATABASE_URL` | — | Full Postgres URL |
| `POSTGRES_DB/USER/PASSWORD/HOST/PORT` | — | Alternative to DATABASE_URL |
| `BASE_URL` | `http://localhost:8000` | Prefixed to map URLs |
| `OSRM_BASE_URL` | public OSRM instance | Override for self-hosted |
