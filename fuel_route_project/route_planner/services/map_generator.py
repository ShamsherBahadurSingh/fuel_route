import os
import uuid
import folium
from django.conf import settings


def generate_route_map(
    route_points: list,
    fuel_stops: list,
    start: tuple,
    finish: tuple,
    start_label: str = 'Start',
    finish_label: str = 'Finish',
) -> str:
    """
    Build an interactive Folium map showing the driving route and fuel stops,
    then save it as an HTML file under MEDIA_ROOT/maps/.

    route_points : list of (lat, lon) — subsampled route polyline
    fuel_stops   : stop dicts produced by optimizer.optimize_fuel_stops()
    start/finish : (lat, lon) tuples for the trip endpoints

    Returns the public URL to the generated HTML file.
    """
    center_lat = (start[0] + finish[0]) / 2
    center_lon = (start[1] + finish[1]) / 2

    m = folium.Map(location=[center_lat, center_lon], zoom_start=5, tiles='OpenStreetMap')

    folium.PolyLine(
        locations=route_points,
        color='#2563EB',
        weight=4,
        opacity=0.85,
        tooltip='Driving route',
    ).add_to(m)

    folium.Marker(
        location=list(start),
        popup=folium.Popup(f'<b>Start</b><br>{start_label}', max_width=220),
        tooltip='Start',
        icon=folium.Icon(color='green', icon='play', prefix='fa'),
    ).add_to(m)

    folium.Marker(
        location=list(finish),
        popup=folium.Popup(f'<b>Destination</b><br>{finish_label}', max_width=220),
        tooltip='Destination',
        icon=folium.Icon(color='red', icon='flag-checkered', prefix='fa'),
    ).add_to(m)

    for i, stop in enumerate(fuel_stops, 1):
        popup_html = (
            f'<b>Stop #{i}</b><br>'
            f'<b>{stop["name"]}</b><br>'
            f'{stop["city"]}, {stop["state"]}<br>'
            f'<hr style="margin:4px 0">'
            f'Price: <b>${stop["price"]:.3f}/gal</b><br>'
            f'Gallons purchased: {stop["gallons_bought"]:.1f}<br>'
            f'Cost at this stop: <b>${stop["cost"]:.2f}</b><br>'
            f'Mile marker: {stop["dist"]:.0f}'
        )
        folium.Marker(
            location=[stop['latitude'], stop['longitude']],
            popup=folium.Popup(popup_html, max_width=240),
            tooltip=f'#{i} {stop["name"]} — ${stop["price"]:.3f}/gal',
            icon=folium.Icon(color='orange', icon='tint', prefix='fa'),
        ).add_to(m)

    maps_dir = os.path.join(settings.MEDIA_ROOT, 'maps')
    os.makedirs(maps_dir, exist_ok=True)

    filename = f'route_{uuid.uuid4().hex[:10]}.html'
    m.save(os.path.join(maps_dir, filename))

    return f'{settings.BASE_URL}{settings.MEDIA_URL}maps/{filename}'
