
"""
Weather Station - National Weather Service data
Location: Rodanthe, North Carolina
"""

import json
from datetime import datetime
from pathlib import Path

import requests

LATITUDE = 35.58
LONGITUDE = -75.47

BASE_URL = "https://api.weather.gov"

# Replace with a real contact email before deploying.
HEADERS = {
    "User-Agent": "OuterBanksWeatherStation/1.0 (contact: rdclayton18@gmail.com)",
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

    # Check nearby stations until we find a sufficiently complete report.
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

            # Five populated fields means we have a complete report.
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

    points_url = (
        f"{BASE_URL}/points/{LATITUDE},{LONGITUDE}"
    )

    points = get_json(points_url)
    properties = points.get("properties", {})

    print("Location lookup successful.")

    observation_url = properties.get("observationStations")
    forecast_url = properties.get("forecast")

    if not observation_url or not forecast_url:
        raise RuntimeError("NWS did not return required endpoints.")

    print("Retrieving current observations...")
    observation = get_observation(observation_url)

    print("Retrieving forecast...")
    forecast = get_forecast(forecast_url)

    print("Checking active alerts...")
    alerts = get_alerts()

    result = {
        "location": "Rodanthe, North Carolina",
        "coordinates": {
            "latitude": LATITUDE,
            "longitude": LONGITUDE,
        },
        "retrieved_at": datetime.now().astimezone().isoformat(),
        "observation": observation,
        "forecast": forecast,
        "alerts": alerts,
    }

    return result


def main():
    try:
        weather = get_weather()

        output_path = Path(__file__).parent / "weather_data.json"

        output_path.write_text(
            json.dumps(weather, indent=2),
            encoding="utf-8",
        )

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

        print(f"\nFull data saved to: {output_path}")

    except requests.RequestException as error:
        print(f"\nWeather API request failed: {error}")

    except (KeyError, ValueError, RuntimeError) as error:
        print(f"\nWeather data error: {error}")


if __name__ == "__main__":
    main()
