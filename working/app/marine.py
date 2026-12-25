import json
import re
import math
import requests

from pathlib import Path
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "app" / "marine_data.json"

TIMEZONE = ZoneInfo("America/New_York")

NDBC_URL = "https://www.ndbc.noaa.gov/data/realtime2"

SOUND_FORECAST_URL = (
    "https://api.weather.gov/zones/forecast/AMZ135/forecast"
)

HEADERS = {
    "User-Agent": "OuterBanksWeatherStation/1.0",
    "Accept": "application/geo+json"
}

MAX_OBSERVATION_AGE = timedelta(hours=2)


# UNIT CONVERSIONS

def celsius_to_fahrenheit(value):

    if value is None:
        return None

    return round(value * 9 / 5 + 32, 1)


def meters_to_feet(value):

    if value is None:
        return None

    return round(value * 3.28084, 1)


def meters_per_second_to_knots(value):

    if value is None:
        return None

    return round(value * 1.94384, 1)


def degrees_to_compass(value):

    if value is None or not 0 <= value <= 360:
        return None

    directions = [
        "N", "NNE", "NE", "ENE",
        "E", "ESE", "SE", "SSE",
        "S", "SSW", "SW", "WSW",
        "W", "WNW", "NW", "NNW"
    ]

    index = int(value / 22.5 + 0.5) % 16

    return directions[index]


def parse_number(value):

    try:
        number = float(value)

        if not math.isfinite(number):
            return None

        return number

    except (TypeError, ValueError):
        return None


# NOAA OBSERVATIONS

def fetch_ndbc(station_id):

    url = f"{NDBC_URL}/{station_id}.txt"

    response = requests.get(url, timeout=20)
    response.raise_for_status()

    lines = response.text.splitlines()

    if not lines or not lines[0].startswith("#YY"):
        raise RuntimeError(
            f"Unexpected response from {station_id}"
        )

    columns = lines[0].lstrip("#").split()

    observations = []

    for line in lines[1:]:

        if not line.strip() or line.startswith("#"):
            continue

        values = line.split()

        if len(values) != len(columns):
            continue

        row = dict(zip(columns, values))

        try:
            timestamp = datetime(
                int(row["YY"]),
                int(row["MM"]),
                int(row["DD"]),
                int(row["hh"]),
                int(row["mm"]),
                tzinfo=timezone.utc
            )

        except (ValueError, KeyError):
            continue

        age = datetime.now(timezone.utc) - timestamp

        if not timedelta(0) <= age <= MAX_OBSERVATION_AGE:
            continue

        observations.append({
            "timestamp": timestamp,
            "values": row
        })

    observations.sort(
        key=lambda item: item["timestamp"],
        reverse=True
    )

    return observations


def get_latest_measurement(observations, field):

    for observation in observations:

        value = parse_number(
            observation["values"].get(field)
        )

        if value is not None:
            return value, observation["timestamp"]

    return None, None


def format_timestamp(timestamp):

    if timestamp is None:
        return None

    return timestamp.astimezone(TIMEZONE).isoformat()


# ATLANTIC OCEAN

def get_ocean_conditions():

    observations = fetch_ndbc("44095")

    water_temp, water_time = get_latest_measurement(
        observations, "WTMP"
    )

    wave_height, wave_time = get_latest_measurement(
        observations, "WVHT"
    )

    wave_period, period_time = get_latest_measurement(
        observations, "DPD"
    )

    wave_direction, direction_time = get_latest_measurement(
        observations, "MWD"
    )

    return {
        "station_id": "44095",
        "station_name": "Oregon Inlet Buoy",
        "water_temperature_f": (
            celsius_to_fahrenheit(water_temp)
        ),
        "wave_height_ft": (
            meters_to_feet(wave_height)
        ),
        "wave_period_seconds": wave_period,
        "wave_direction": (
            degrees_to_compass(wave_direction)
        ),
        "measurement_times": {
            "water_temperature": format_timestamp(water_time),
            "wave_height": format_timestamp(wave_time),
            "wave_period": format_timestamp(period_time),
            "wave_direction": format_timestamp(direction_time)
        }
    }


# PAMLICO SOUND OBSERVATIONS

def get_sound_observations():

    observations = fetch_ndbc("ORIN7")

    water_temp, water_time = get_latest_measurement(
        observations, "WTMP"
    )

    wind_speed, wind_time = get_latest_measurement(
        observations, "WSPD"
    )

    wind_direction, direction_time = get_latest_measurement(
        observations, "WDIR"
    )

    return {
        "station_id": "ORIN7",
        "station_name": "Oregon Inlet Marina",
        "water_temperature_f": (
            celsius_to_fahrenheit(water_temp)
        ),
        "observed_wind_knots": (
            meters_per_second_to_knots(wind_speed)
        ),
        "observed_wind_direction": (
            degrees_to_compass(wind_direction)
        ),
        "measurement_times": {
            "water_temperature": format_timestamp(water_time),
            "wind_speed": format_timestamp(wind_time),
            "wind_direction": format_timestamp(direction_time)
        }
    }


# PAMLICO SOUND FORECAST

def simplify_marine_text(text):

    text = re.sub(
        r"(\d+)\s+to\s+(\d+)",
        r"\1–\2",
        text
    )

    return text.strip()


def parse_marine_forecast(description):

    wind_match = re.search(
        r"\b([NSEW]{1,3})\s+winds?\s+([^.]+)",
        description,
        re.IGNORECASE
    )

    waves_match = re.search(
        r"\bWaves?\s+([^.]+)",
        description,
        re.IGNORECASE
    )

    wind = None
    waves = None

    if wind_match:

        direction = wind_match.group(1).upper()
        details = wind_match.group(2)

        wind = simplify_marine_text(
            f"{direction} {details}"
        )

    if waves_match:

        waves = simplify_marine_text(
            waves_match.group(1)
        )

    return {
        "wind": wind,
        "waves": waves
    }


def get_sound_forecast():

    response = requests.get(
        SOUND_FORECAST_URL,
        headers=HEADERS,
        timeout=20
    )

    response.raise_for_status()

    properties = response.json()["properties"]
    periods = properties["periods"]

    if not periods:
        raise RuntimeError("No marine forecast returned.")

    period = periods[0]
    description = period["detailedForecast"]

    parsed = parse_marine_forecast(description)

    return {
        "zone_id": "AMZ135",
        "zone_name": "Pamlico Sound",
        "period": period["name"],
        "wind": parsed["wind"],
        "waves": parsed["waves"],
        "description": description,
        "updated": properties.get("updated")
    }


# COMBINE MARINE DATA

def get_marine():

    data = {
        "retrieved_at": datetime.now(TIMEZONE).isoformat(),
        "ocean": {},
        "sound": {},
        "sound_forecast": {},
        "errors": {}
    }

    sources = {
        "ocean": get_ocean_conditions,
        "sound": get_sound_observations,
        "sound_forecast": get_sound_forecast
    }

    for name, function in sources.items():

        try:
            data[name] = function()

        except (
            requests.RequestException,
            RuntimeError,
            ValueError,
            KeyError,
            TypeError
        ) as error:

            data["errors"][name] = str(error)

            print(f"{name}: {error}")

    return data


def main():

    data = get_marine()

    if len(data["errors"]) == 3:

        print("All marine data requests failed.")

        if DATA_FILE.exists():
            print("Existing marine data preserved.")

        raise SystemExit(1)

    temporary_file = DATA_FILE.with_suffix(".tmp")

    with open(temporary_file, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4)

    temporary_file.replace(DATA_FILE)

    print(json.dumps(data, indent=4))
    print(f"\nSaved: {DATA_FILE}")


if __name__ == "__main__":
    main()