"""
Weather Station - National Weather Service data
Location: Rodanthe, North Carolina
"""

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

LATITUDE = 35.58
LONGITUDE = -75.47

BASE_URL = "https://api.weather.gov"

TIMEZONE = ZoneInfo("America/New_York")
DATA_FILE = Path(__file__).parent / "weather_data.json"

HEADERS = {
    "User-Agent": "OuterBanksWeatherStation/1.0",
    "Accept": "application/geo+json",
}

TIMEOUT = 20


def get_json(url):
    """Retrieve JSON from the NWS API."""
    response = requests.get(
        url,
        headers=HEADERS,
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    return response.json()


def convert_temperature(value):
    """Convert Celsius to Fahrenheit."""
    if value is None:
        return None

    return round((value * 9 / 5) + 32)


def convert_wind_speed(value, unit_code):
    """Convert wind speed to miles per hour."""
    if value is None:
        return None

    if "km_h-1" in unit_code:
        return round(value * 0.621371)

    if "m_s-1" in unit_code:
        return round(value * 2.23694)

    return round(value)


def get_observation(stations_url):
    """Find the nearby station with the most complete readings."""
    station_data = get_json(stations_url)
    stations = station_data.get("features", [])

    best_observation = None
    best_score = -1

    for station in stations[:10]:
        station_properties = station.get("properties", {})
        station_id = station_properties.get("stationIdentifier")

        if not station_id:
            continue

        try:
            url = f"{BASE_URL}/stations/{station_id}/observations/latest"
            data = get_json(url)
            props = data.get("properties", {})

            temperature = props.get("temperature", {})
            humidity = props.get("relativeHumidity", {})
            wind_speed = props.get("windSpeed", {})
            wind_direction = props.get("windDirection", {})
            pressure = props.get("barometricPressure", {})

            temp_value = temperature.get("value")
            humidity_value = humidity.get("value")
            wind_value = wind_speed.get("value")
            direction_value = wind_direction.get("value")
            pressure_value = pressure.get("value")

            readings = [
                temp_value,
                humidity_value,
                wind_value,
                direction_value,
                pressure_value,
            ]

            score = sum(value is not None for value in readings)

            observation = {
                "station": station_id,
                "station_name": station_properties.get("name"),
                "observed_at": props.get("timestamp"),
                "description": props.get("textDescription"),
                "temperature_f": convert_temperature(temp_value),
                "humidity": (
                    round(humidity_value)
                    if humidity_value is not None else None
                ),
                "wind_mph": convert_wind_speed(
                    wind_value,
                    wind_speed.get("unitCode", "")
                ),
                "wind_direction": (
                    round(direction_value)
                    if direction_value is not None else None
                ),
                "pressure_hpa": (
                    round(pressure_value / 100, 1)
                    if pressure_value is not None else None
                ),
            }

            print(f"Checked {station_id}: {score}/5 readings")

            if score > best_score:
                best_score = score
                best_observation = observation

            if score == 5:
                break

        except requests.RequestException as error:
            print(f"Could not retrieve {station_id}: {error}")
            continue

    return best_observation


def get_forecast(forecast_url):
    """Retrieve the NWS multi-day forecast."""
    data = get_json(forecast_url)
    periods = data.get("properties", {}).get("periods", [])

    forecast = []

    for period in periods:
        forecast.append({
            "name": period.get("name"),
            "start_time": period.get("startTime"),
            "temperature": period.get("temperature"),
            "temperature_unit": period.get("temperatureUnit"),
            "wind_speed": period.get("windSpeed"),
            "wind_direction": period.get("windDirection"),
            "description": period.get("shortForecast"),
            "detailed_forecast": period.get("detailedForecast"),
            "daytime": period.get("isDaytime"),
            "precipitation_probability": (
                period.get("probabilityOfPrecipitation", {})
                .get("value")
            ),
        })

    return forecast


def load_previous_weather():
    """Load previously saved forecasts when available."""
    try:
        with open(DATA_FILE, encoding="utf-8") as file:
            data = json.load(file)

        return data if isinstance(data, dict) else {}

    except (OSError, ValueError):
        return {}


def merge_daily_temperatures(daily, periods):
    """
    Add forecast high and low temperatures to a date-indexed
    dictionary.

    Daytime periods provide the high.
    Evening periods provide the following overnight low.
    """

    for period in periods:
        timestamp = period.get("start_time")
        temperature = period.get("temperature")
        daytime = period.get("daytime")
        unit = period.get("temperature_unit", "F")

        if not timestamp or temperature is None:
            continue

        if daytime is not True and daytime is not False:
            continue

        try:
            start = datetime.fromisoformat(
                timestamp
            ).astimezone(TIMEZONE)

        except (ValueError, TypeError):
            continue

        # NWS forecasts normally use Fahrenheit.
        if unit == "C":
            temperature = convert_temperature(temperature)
        elif unit != "F":
            continue

        if not isinstance(temperature, (int, float)):
            continue

        # An overnight period beginning after midnight
        # belongs to the preceding evening.
        forecast_date = start.date()

        if not daytime and start.hour < 6:
            from datetime import timedelta
            forecast_date -= timedelta(days=1)

        date_key = forecast_date.isoformat()

        if date_key not in daily:
            daily[date_key] = {
                "high": None,
                "low": None,
            }

        if daytime:
            daily[date_key]["high"] = temperature
        else:
            daily[date_key]["low"] = temperature

    return daily


def get_daily_temperatures(forecast, previous_weather):
    """
    Preserve previously retrieved daily high/low forecasts
    when the NWS no longer returns an earlier forecast period.
    """

    today = datetime.now(TIMEZONE).date().isoformat()

    daily = {}

    # Preserve existing date-indexed forecast values.
    previous_daily = previous_weather.get(
        "daily_temperatures", {}
    )

    if isinstance(previous_daily, dict):
        for date_key, values in previous_daily.items():

            if not isinstance(values, dict):
                continue

            try:
                datetime.strptime(date_key, "%Y-%m-%d")
            except (ValueError, TypeError):
                continue

            if date_key >= today:
                daily[date_key] = {
                    "high": values.get("high"),
                    "low": values.get("low"),
                }

    # Recover temperatures from the previous forecast.
    # This also supports weather_data.json files created
    # before daily temperature caching was introduced.
    merge_daily_temperatures(
        daily,
        previous_weather.get("forecast", [])
    )

    # New forecasts take precedence over saved forecasts.
    merge_daily_temperatures(daily, forecast)

    # Discard previous days.
    daily = {
        date_key: values
        for date_key, values in daily.items()
        if date_key >= today
    }

    return daily


def get_alerts():
    """Retrieve active NWS alerts affecting the location."""
    url = (
        f"{BASE_URL}/alerts/active"
        f"?point={LATITUDE},{LONGITUDE}"
    )

    data = get_json(url)
    alerts = []

    for feature in data.get("features", []):
        props = feature.get("properties", {})

        alerts.append({
            "event": props.get("event"),
            "headline": props.get("headline"),
            "description": props.get("description"),
            "severity": props.get("severity"),
            "urgency": props.get("urgency"),
            "expires": props.get("expires"),
        })

    return alerts


def get_weather():
    """Retrieve all weather data for the station."""
    print("Connecting to the National Weather Service...")

    previous_weather = load_previous_weather()

    points_url = (
        f"{BASE_URL}/points/{LATITUDE},{LONGITUDE}"
    )

    points = get_json(points_url)
    properties = points.get("properties", {})

    print("Location lookup successful.")

    observation_url = properties.get("observationStations")
    forecast_url = properties.get("forecast")

    if not observation_url or not forecast_url:
        raise RuntimeError(
            "NWS did not return required endpoints."
        )

    print("Retrieving current observations...")
    observation = get_observation(observation_url)

    print("Retrieving forecast...")
    forecast = get_forecast(forecast_url)

    if not forecast:
        raise RuntimeError("NWS returned an empty forecast.")

    print("Updating daily high and low temperatures...")
    daily_temperatures = get_daily_temperatures(
        forecast,
        previous_weather
    )

    print("Checking active alerts...")
    alerts = get_alerts()

    result = {
        "location": "Rodanthe, North Carolina",
        "coordinates": {
            "latitude": LATITUDE,
            "longitude": LONGITUDE,
        },
        "retrieved_at": datetime.now(TIMEZONE).isoformat(),
        "observation": observation,
        "forecast": forecast,
        "daily_temperatures": daily_temperatures,
        "alerts": alerts,
    }

    return result


def main():
    try:
        weather = get_weather()

        # Write to a temporary file before replacing the cache.
        # A failed write will not destroy the previous data.
        temporary_path = DATA_FILE.with_suffix(".json.tmp")

        temporary_path.write_text(
            json.dumps(weather, indent=2),
            encoding="utf-8",
        )

        temporary_path.replace(DATA_FILE)

        print("\n" + "=" * 45)
        print("RODANTHE WEATHER STATION")
        print("=" * 45)

        observation = weather["observation"]

        if observation:
            print(f"Station: {observation['station_name']}")
            print(f"Conditions: {observation['description']}")
            print(f"Temperature: {observation['temperature_f']}°F")
            print(f"Humidity: {observation['humidity']}%")
            print(f"Wind: {observation['wind_mph']} mph")
            print(f"Pressure: {observation['pressure_hpa']} hPa")
        else:
            print("Current observations unavailable.")

        today = datetime.now(TIMEZONE).date().isoformat()

        today_temperatures = weather[
            "daily_temperatures"
        ].get(today, {})

        high = today_temperatures.get("high")
        low = today_temperatures.get("low")

        print("\nTODAY'S FORECAST TEMPERATURES")

        print(
            f"High: {high}°F"
            if high is not None
            else "High: Unavailable"
        )

        print(
            f"Low: {low}°F"
            if low is not None
            else "Low: Unavailable"
        )

        print("\nFORECAST")

        for period in weather["forecast"][:6]:
            print(
                f"{period['name']}: "
                f"{period['temperature']}°"
                f"{period['temperature_unit']} - "
                f"{period['description']}"
            )

        print(f"\nActive alerts: {len(weather['alerts'])}")

        for alert in weather["alerts"]:
            print(f" - {alert['event']}: {alert['headline']}")

        print(f"\nFull data saved to: {DATA_FILE}")

    except requests.RequestException as error:
        print(f"\nWeather API request failed: {error}")
        raise SystemExit(1)

    except (KeyError, ValueError, RuntimeError, OSError) as error:
        print(f"\nWeather data error: {error}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()