"""
Local weather for the hotel-channel guide — WeatherStar 4000 style data.

Real hotel/Prevue channels cycled a local-weather screen between the ads;
so do we, and ours talks like the genuine article: primary source is the
National Weather Service API (api.weather.gov — keyless, US-only), which
supplies the observation *station name* for the canonical "CONDITIONS AT
<STATION>" line plus real forecast periods for the EXTENDED FORECAST
panel. Open-Meteo (keyless, worldwide) is the fallback for non-US
locations or NWS outages.

Location comes from the user, never from IP snooping:

    config.py:  ABSOLUTION_WEATHER_LATLON = "33.7490,-84.3880"
    or env:     ABSOLUTION_WEATHER_LATLON="33.7490,-84.3880"

No location, no network, or any failure at all -> None, and the skin
renders its era-appropriate fallback card instead. A hotel TV that shows
a stack trace is worse than one that tells you to look out the window.
"""

import json
import os
import threading
import time
import urllib.error
import urllib.request

import config

_TIMEOUT_SECONDS = 5
_TTL_SECONDS = 600.0        # observations / forecast
_POINTS_TTL_SECONDS = 6 * 3600.0  # station/forecast URLs are static per location

# NWS asks for an identifying User-Agent; stdlib urllib + proxy bypass
# (injected proxy env must never intercept, same rationale as guide.py).
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_USER_AGENT = 'CommercialBreaker-Absolution (github.com/theweebcoders/CommercialBreaker)'

_lock = threading.Lock()
_cache = {}  # key -> (expires_at, value)

# Open-Meteo WMO weather codes -> the kind of ALL-CAPS forecast a 1994
# character generator would emit (fallback path only; NWS sends text).
_WMO = {
    0: 'CLEAR', 1: 'MOSTLY CLEAR', 2: 'PARTLY CLOUDY', 3: 'OVERCAST',
    45: 'FOG', 48: 'FREEZING FOG',
    51: 'LIGHT DRIZZLE', 53: 'DRIZZLE', 55: 'HEAVY DRIZZLE',
    61: 'LIGHT RAIN', 63: 'RAIN', 65: 'HEAVY RAIN',
    66: 'FREEZING RAIN', 67: 'FREEZING RAIN',
    71: 'LIGHT SNOW', 73: 'SNOW', 75: 'HEAVY SNOW', 77: 'SNOW GRAINS',
    80: 'RAIN SHOWERS', 81: 'RAIN SHOWERS', 82: 'HEAVY SHOWERS',
    85: 'SNOW SHOWERS', 86: 'SNOW SHOWERS',
    95: 'THUNDERSTORM', 96: 'THUNDERSTORM W/ HAIL', 99: 'THUNDERSTORM W/ HAIL',
}


def _location():
    raw = getattr(config, 'ABSOLUTION_WEATHER_LATLON',
                  os.environ.get('ABSOLUTION_WEATHER_LATLON', ''))
    if not raw:
        return None
    try:
        lat_text, lon_text = str(raw).split(',', 1)
        return float(lat_text.strip()), float(lon_text.strip())
    except (ValueError, TypeError):
        return None


def _get_json(url):
    request = urllib.request.Request(url, headers={
        'User-Agent': _USER_AGENT,
        'Accept': 'application/geo+json, application/json',
    })
    with _opener.open(request, timeout=_TIMEOUT_SECONDS) as response:
        return json.loads(response.read().decode('utf-8'))


_NEGATIVE_TTL_SECONDS = 60.0


def _cached(key, ttl, loader):
    """TTL cache with short negative caching: a failed load (None) is only
    remembered for a minute — long enough that a dead network doesn't make
    every 60s panel refresh block on timeouts, short enough that a
    transient NWS hiccup doesn't blank the weather board for hours."""
    now = time.monotonic()
    with _lock:
        entry = _cache.get(key)
        if entry and entry[0] > now:
            return entry[1]
    value = loader()
    effective_ttl = ttl if value is not None else min(ttl, _NEGATIVE_TTL_SECONDS)
    with _lock:
        _cache[key] = (now + effective_ttl, value)
    return value


# --- NWS (primary) --------------------------------------------------------------

def _nws_points(lat, lon):
    """Static per-location URLs: forecast endpoint + first observation station."""
    def load():
        try:
            points = _get_json(f'https://api.weather.gov/points/{lat:.4f},{lon:.4f}')
            properties = points.get('properties') or {}
            stations_url = properties.get('observationStations')
            forecast_url = properties.get('forecast')
            if not stations_url or not forecast_url:
                return None
            stations = _get_json(stations_url)
            features = stations.get('features') or []
            if not features:
                return None
            station = features[0]
            return {
                'station_id_url': station.get('id'),
                'station_name': (station.get('properties') or {}).get('name', ''),
                'forecast_url': forecast_url,
            }
        except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError):
            return None
    return _cached(f'points:{lat:.4f},{lon:.4f}', _POINTS_TTL_SECONDS, load)


def _nws_current(points):
    try:
        observation = _get_json(f"{points['station_id_url']}/observations/latest")
        properties = observation.get('properties') or {}
        # NWS emits explicit nulls for quantitative properties — every level
        # of the dig needs the (x or {}) guard or a null station 500s us.
        temp_c = (properties.get('temperature') or {}).get('value')
        if temp_c is None:
            return None
        wind_kmh = (properties.get('windSpeed') or {}).get('value') or 0.0
        humidity = (properties.get('relativeHumidity') or {}).get('value')
        description = (properties.get('textDescription') or 'CONDITIONS UNKNOWN').upper()
        return {
            'temp_c': round(float(temp_c)),
            'temp_f': round(float(temp_c) * 9 / 5 + 32),
            'wind_mph': round(float(wind_kmh) * 0.621371),
            'humidity': round(float(humidity)) if humidity is not None else None,
            'conditions': description,
            'station': (points.get('station_name') or '').upper(),
            'source': 'NWS',
        }
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError):
        return None


def _nws_extended(points, periods=3):
    try:
        forecast = _get_json(points['forecast_url'])
        raw_periods = (forecast.get('properties') or {}).get('periods') or []
        extended = []
        for period in raw_periods[:periods * 2]:
            if not period.get('isDaytime') and extended:
                continue  # keep the daytime entries for the classic 3-day board
            extended.append({
                'name': str(period.get('name', '')).upper(),
                'temp': period.get('temperature'),
                'unit': period.get('temperatureUnit', 'F'),
                'forecast': str(period.get('shortForecast', '')).upper(),
            })
            if len(extended) >= periods:
                break
        return extended or None
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError):
        return None


# --- Open-Meteo (fallback) ------------------------------------------------------

def _open_meteo_current(lat, lon):
    try:
        payload = _get_json('https://api.open-meteo.com/v1/forecast'
                            f'?latitude={lat}&longitude={lon}&current_weather=true')
        current_weather = payload.get('current_weather') or {}
        temp_c = float(current_weather['temperature'])
        wind_kmh = float(current_weather.get('windspeed', 0.0))
        code = int(current_weather.get('weathercode', -1))
        return {
            'temp_c': round(temp_c),
            'temp_f': round(temp_c * 9 / 5 + 32),
            'wind_mph': round(wind_kmh * 0.621371),
            'humidity': None,
            'conditions': _WMO.get(code, 'CONDITIONS UNKNOWN'),
            'station': '',
            'source': 'OPEN-METEO',
        }
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError):
        return None


# --- public API -------------------------------------------------------------------

def current():
    """Current conditions dict or None. NWS first (station name!), then
    Open-Meteo, then None -> the skin's era fallback card."""
    location = _location()
    if location is None:
        return None
    lat, lon = location

    def load():
        points = _nws_points(lat, lon)
        if points:
            observed = _nws_current(points)
            if observed:
                return observed
        return _open_meteo_current(lat, lon)
    return _cached(f'current:{lat:.4f},{lon:.4f}', _TTL_SECONDS, load)


def extended(periods=3):
    """Extended-forecast period list (NWS only) or None."""
    location = _location()
    if location is None:
        return None
    lat, lon = location

    def load():
        points = _nws_points(lat, lon)
        if not points:
            return None
        return _nws_extended(points, periods)
    return _cached(f'extended:{lat:.4f},{lon:.4f}:{periods}', _TTL_SECONDS, load)
