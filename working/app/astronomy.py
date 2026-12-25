
from datetime import datetime
from zoneinfo import ZoneInfo

from astral import LocationInfo, moon
from astral.sun import sun

TIMEZONE = ZoneInfo("America/New_York")

LOCATION = LocationInfo(
    name="Rodanthe",
    region="North Carolina",
    timezone="America/New_York",
    latitude=35.58,
    longitude=-75.47
)


def get_moon_phase(phase):
    if phase < 1.75 or phase >= 26.25:
        return "New Moon"
    elif phase < 5.25:
        return "Waxing Crescent"
    elif phase < 8.75:
        return "First Quarter"
    elif phase < 12.25:
        return "Waxing Gibbous"
    elif phase < 15.75:
        return "Full Moon"
    elif phase < 19.25:
        return "Waning Gibbous"
    elif phase < 22.75:
        return "Last Quarter"
    else:
        return "Waning Crescent"


def format_time(value):
    return value.strftime("%I:%M %p").lstrip("0")


def get_astronomy():
    today = datetime.now(TIMEZONE).date()

    solar = sun(
        LOCATION.observer,
        date=today,
        tzinfo=TIMEZONE
    )

    phase = moon.phase(today)

    return {
        "date": today.isoformat(),
        "sunrise": format_time(solar["sunrise"]),
        "sunset": format_time(solar["sunset"]),
        "moon_phase": get_moon_phase(phase),
        "moon_age": round(phase, 2)
    }


if __name__ == "__main__":
    import json

    print(json.dumps(get_astronomy(), indent=4))
