import json
import requests

from pathlib import Path
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "app" / "tide_data.json"

TIMEZONE = ZoneInfo("America/New_York")

URL = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"

STATION_ID = "8654400"
STATION_NAME = "Cape Hatteras Fishing Pier"


def fetch_predictions(interval):

    today = datetime.now(TIMEZONE).date()

    begin_date = today - timedelta(days=1)
    end_date = today + timedelta(days=2)

    params = {
        "station": STATION_ID,
        "product": "predictions",
        "datum": "MLLW",
        "units": "english",
        "time_zone": "gmt",
        "interval": interval,
        "begin_date": begin_date.strftime("%Y%m%d"),
        "end_date": end_date.strftime("%Y%m%d"),
        "format": "json",
        "application": "OuterBanksWeatherStation"
    }

    response = requests.get(
        URL,
        params=params,
        timeout=20
    )

    response.raise_for_status()
    data = response.json()

    if "error" in data:
        raise RuntimeError(data["error"])

    predictions = data.get("predictions", [])

    if not predictions:
        raise RuntimeError("No tide predictions returned.")

    return predictions


def parse_prediction(prediction):

    timestamp = datetime.strptime(
        prediction["t"],
        "%Y-%m-%d %H:%M"
    )

    timestamp = timestamp.replace(
        tzinfo=timezone.utc
    ).astimezone(TIMEZONE)

    result = {
        "time": timestamp.isoformat(),
        "height_ft": float(prediction["v"])
    }

    if "type" in prediction:
        result["type"] = (
            "high" if prediction["type"] == "H"
            else "low"
        )

    return result


def get_tides():

    raw_predictions = fetch_predictions("6")
    raw_events = fetch_predictions("hilo")

    predictions = [
        parse_prediction(item)
        for item in raw_predictions
    ]

    events = [
        parse_prediction(item)
        for item in raw_events
    ]

    return {
        "station_id": STATION_ID,
        "station_name": STATION_NAME,
        "datum": "MLLW",
        "units": "feet",
        "retrieved_at": datetime.now(TIMEZONE).isoformat(),
        "predictions": predictions,
        "events": events
    }


def get_tide_status(data, now=None):

    if now is None:
        now = datetime.now(TIMEZONE)

    upcoming = [
        event for event in data["events"]
        if datetime.fromisoformat(event["time"]) > now
    ]

    next_high = next(
        (event for event in upcoming
         if event["type"] == "high"),
        None
    )

    next_low = next(
        (event for event in upcoming
         if event["type"] == "low"),
        None
    )

    status = "Unavailable"

    if upcoming:
        status = (
            "Rising"
            if upcoming[0]["type"] == "high"
            else "Falling"
        )

    return {
        "status": status,
        "next_high": next_high,
        "next_low": next_low
    }


def main():

    try:
        data = get_tides()

        temporary_file = DATA_FILE.with_suffix(".tmp")

        with open(temporary_file, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=4)

        temporary_file.replace(DATA_FILE)

        print(f"Station: {data['station_name']}")
        print(f"Predictions: {len(data['predictions'])}")
        print(f"Tide events: {len(data['events'])}")
        print(f"Saved: {DATA_FILE}")

        print("\nCurrent predicted tide status:")
        print(json.dumps(get_tide_status(data), indent=4))

    except (
        requests.RequestException,
        RuntimeError,
        ValueError,
        KeyError,
        OSError
    ) as error:

        print(f"Tide retrieval failed: {error}")

        if DATA_FILE.exists():
            print("Existing tide data preserved.")

        raise SystemExit(1)


if __name__ == "__main__":
    main()