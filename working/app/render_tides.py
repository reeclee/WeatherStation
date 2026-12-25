import json
import math

from pathlib import Path
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from bisect import bisect_left

from PIL import Image, ImageDraw

from render import (
    font,
    draw_text,
    wrap_text,
    PAPER,
    BLACK,
    BLUE,
    RED
)

from tides import get_tide_status


ROOT = Path(__file__).resolve().parent.parent

TIDE_FILE = ROOT / "app" / "tide_data.json"
MARINE_FILE = ROOT / "app" / "marine_data.json"
OUTPUT_FILE = ROOT / "preview_tides.png"

TIMEZONE = ZoneInfo("America/New_York")

WIDTH = 800
HEIGHT = 480

GRID_GREY = (160, 160, 160)

LOCATION = "RODANTHE / NORTH CAROLINA"


# GENERAL HELPERS

def load_json(path):

    try:
        with open(path, encoding="utf-8") as file:
            return json.load(file)

    except (OSError, ValueError):
        return {}


def format_time(timestamp):

    return timestamp.strftime("%I:%M %p").lstrip("0")


def format_temperature(value):

    if value is None:
        return "--"

    return f"{value:.0f}°F"


def format_height(value):

    if value is None:
        return "--"

    return f"{value:.1f} ft"


def draw_fitted_text(
    draw, position, text, max_width,
    size=24, min_size=14,
    color=BLACK, style="sans"
):

    text = str(text)

    while (
        size > min_size
        and draw.textlength(
            text, font=font(size, style)
        ) > max_width
    ):
        size -= 1

    if draw.textlength(
        text, font=font(size, style)
    ) > max_width:

        while text and draw.textlength(
            text + "...",
            font=font(size, style)
        ) > max_width:
            text = text[:-1]

        text += "..."

    draw_text(
        draw, position, text,
        size, color, style
    )


# HEADER

def draw_header(draw, now):

    draw_fitted_text(
        draw,
        (28, 12),
        "TIDES & COASTAL CONDITIONS",
        max_width=565,
        size=30,
        min_size=22,
        style="serif_bold"
    )

    draw_text(
        draw, (30, 53),
        LOCATION,
        15, BLACK, "sans_bold"
    )

    draw_text(
        draw, (772, 12),
        now.strftime("%A"),
        22, BLACK, "serif",
        anchor="ra"
    )

    date_text = now.strftime(
        "%B %d"
    ).replace(" 0", " ").upper()

    draw_text(
        draw, (772, 43),
        date_text,
        17, BLACK, "sans_bold",
        anchor="ra"
    )

    draw.line(
        (28, 81, 772, 81),
        fill=BLACK, width=1
    )


# TIDE CHART

def draw_tide_chart(draw, tide_data, now):

    draw_text(
        draw, (30, 95),
        "PREDICTED OCEAN TIDE",
        16, BLUE, "sans_bold"
    )

    station = tide_data.get(
        "station_name",
        "Cape Hatteras Fishing Pier"
    )

    draw_text(
        draw, (772, 97),
        f"{station} · MLLW",
        13, BLACK, "sans",
        anchor="ra"
    )

    chart_left = 65
    chart_right = 755
    chart_top = 133
    chart_bottom = 235

    chart_width = chart_right - chart_left
    chart_height = chart_bottom - chart_top

    day_start = now.replace(
        hour=0, minute=0,
        second=0, microsecond=0
    )

    day_end = day_start + timedelta(days=1)

    start_ts = day_start.timestamp()
    end_ts = day_end.timestamp()

    duration = end_ts - start_ts

    predictions = []

    for item in tide_data.get("predictions", []):

        try:
            timestamp = datetime.fromisoformat(
                item["time"]
            ).timestamp()

            height = float(item["height_ft"])

            if start_ts <= timestamp <= end_ts:
                predictions.append(
                    (timestamp, height)
                )

        except (ValueError, KeyError, TypeError):
            continue

    predictions.sort()

    # Require coverage of the full local day.

    if (
        len(predictions) < 2
        or predictions[0][0] > start_ts
        or predictions[-1][0] < end_ts
        or any(
            b[0] - a[0] > 360
            for a, b in zip(
                predictions, predictions[1:]
            )
        )
    ):

        draw_text(
            draw, (400, 180),
            "Tide predictions unavailable",
            22, BLACK, "serif",
            anchor="mm"
        )

        return

    heights = [
        height for _, height in predictions
    ]

    min_height = min(0, math.floor(min(heights)))
    max_height = max(1, math.ceil(max(heights)))

    height_range = max_height - min_height

    def get_x(timestamp):

        fraction = (
            timestamp - start_ts
        ) / duration

        return chart_left + fraction * chart_width

    def get_y(height):

        fraction = (
            height - min_height
        ) / height_range

        return chart_bottom - fraction * chart_height

    # Grey horizontal gridlines and black height labels.

    tick_step = 1

    for height in range(
        min_height, max_height + 1, tick_step
    ):

        y = get_y(height)

        for dash_x in range(chart_left, chart_right, 8):

            draw.line(
                (
                    dash_x, y,
                    min(dash_x + 3, chart_right), y
                ),
                fill=BLACK,
                width=1
            )

        draw_text(
            draw, (53, y),
            f"{height} ft",
            13, BLACK, "sans",
            anchor="rm"
        )

    # Convert NOAA predictions to pixel coordinates.

    points = [
        (get_x(timestamp), get_y(height))
        for timestamp, height in predictions
    ]

    # Draw the tide curve without background shading.

    draw.line(
        points,
        fill=BLUE, width=4
    )

    # Mark exact high and low tide events.

    for event in tide_data.get("events", []):

        timestamp = datetime.fromisoformat(
            event["time"]
        ).timestamp()

        if start_ts <= timestamp <= end_ts:

            x = get_x(timestamp)
            y = get_y(event["height_ft"])

            draw.ellipse(
                (x - 4, y - 4, x + 4, y + 4),
                fill=BLUE
            )

    # Time-axis labels.

    for hour in [0, 6, 12, 18, 24]:

        label_time = (
            day_end if hour == 24
            else day_start.replace(hour=hour)
        )

        x = get_x(label_time.timestamp())

        label = label_time.strftime(
            "%I %p"
        ).lstrip("0")

        draw_text(
            draw, (x, 242),
            label,
            13, BLACK, "sans",
            anchor="ma"
        )

    # Current time marker.

    now_ts = now.timestamp()

    if predictions[0][0] <= now_ts <= predictions[-1][0]:

        timestamps = [
            timestamp
            for timestamp, _ in predictions
        ]

        index = bisect_left(
            timestamps, now_ts
        )

        if index == 0:
            current_height = predictions[0][1]

        else:
            t1, h1 = predictions[index - 1]
            t2, h2 = predictions[index]

            fraction = (now_ts - t1) / (t2 - t1)

            current_height = (
                h1 + fraction * (h2 - h1)
            )

        x = get_x(now_ts)
        y = get_y(current_height)

        # Dashed vertical line.

        for dash_y in range(
            chart_top, chart_bottom, 8
        ):

            draw.line(
                (
                    x, dash_y,
                    x, min(dash_y + 4, chart_bottom)
                ),
                fill=RED, width=1
            )

        draw.ellipse(
            (x - 5, y - 5, x + 5, y + 5),
            fill=RED,
            outline=PAPER,
            width=2
        )

        # Current time label.

        label_x = max(
            chart_left + 18,
            min(chart_right - 18, x)
        )

        draw_text(
            draw, (label_x, 122),
            "NOW",
            12, RED, "sans_bold",
            anchor="mm"
        )


# TIDE SUMMARY

def draw_tide_event(draw, x, label, event):

    if event is None:

        draw_text(
            draw, (x, 270),
            label,
            16, BLUE, "sans_bold"
        )

        draw_text(
            draw, (x, 292),
            "--",
            28, BLACK, "serif_bold"
        )

        return

    timestamp = datetime.fromisoformat(
        event["time"]
    ).astimezone(TIMEZONE)

    weekday = timestamp.strftime("%a").upper()

    draw_text(
        draw, (x, 270),
        f"{label} · {weekday}",
        16, BLUE, "sans_bold"
    )

    time_text = format_time(timestamp)

    draw_text(
        draw, (x, 291),
        time_text,
        26, BLACK, "serif_bold"
    )

    time_width = draw.textlength(
        time_text,
        font=font(26, "serif_bold")
    )

    height_x = x + time_width + 10

    draw_fitted_text(
        draw,
        (height_x, 300),
        format_height(event["height_ft"]),
        max_width=max(40, x + 242 - height_x),
        size=17,
        min_size=13
    )


def draw_tide_summary(draw, tide_data, now):

    status = get_tide_status(
        tide_data or {"events": []},
        now
    )

    tide_status = status["status"]

    draw_text(
        draw, (30, 270),
        "TIDE STATUS",
        16, BLUE, "sans_bold"
    )

    if tide_status in ("Rising", "Falling"):

        draw.line(
            (40, 298, 40, 317),
            fill=BLACK, width=3
        )

        if tide_status == "Rising":
            points = [(32, 306), (40, 298), (48, 306)]
        else:
            points = [(32, 309), (40, 317), (48, 309)]

        draw.line(points, fill=BLACK, width=3)

        draw_text(
            draw, (60, 291),
            tide_status,
            28, BLACK, "serif_bold"
        )

    else:
        draw_text(
            draw, (30, 291),
            "--",
            28, BLACK, "serif_bold"
        )

    draw_tide_event(
        draw, 280,
        "NEXT HIGH",
        status["next_high"]
    )

    draw_tide_event(
        draw, 530,
        "NEXT LOW",
        status["next_low"]
    )


# MARINE CONDITIONS

def draw_coastal_sections(draw):

    draw.line(
        (28, 331, 772, 331),
        fill=BLUE, width=3
    )

    draw_text(
        draw, (30, 339),
        "Pamlico Sound",
        23, BLACK, "serif_bold"
    )

    draw_text(
        draw, (420, 339),
        "Atlantic Ocean",
        23, BLACK, "serif_bold"
    )

    draw.line(
        (28, 373, 772, 373),
        fill=BLUE, width=1
    )

    draw.line(
        (400, 342, 400, 470),
        fill=BLACK, width=1
    )


def draw_marine_metric(
    draw, x, label, value,
    max_width=165
):

    draw_text(
        draw, (x, 382),
        label,
        14, BLUE, "sans_bold"
    )

    draw_fitted_text(
        draw,
        (x, 399),
        value,
        max_width=max_width,
        size=28,
        min_size=18,
        style="serif_bold"
    )


def get_fresh_measurement(
    section, value_key, time_key, now
):

    value = section.get(value_key)

    timestamp = section.get(
        "measurement_times", {}
    ).get(time_key)

    if value is None or not timestamp:
        return None

    try:
        observed = datetime.fromisoformat(timestamp)

        age = (
            now.astimezone(timezone.utc)
            - observed.astimezone(timezone.utc)
        )

        if not timedelta(0) <= age <= timedelta(hours=2):
            return None

    except (ValueError, TypeError):
        return None

    return value


def draw_sound_conditions(draw, marine_data, now):

    sound = marine_data.get("sound", {})
    forecast = marine_data.get("sound_forecast", {})

    temperature = get_fresh_measurement(
        sound,
        "water_temperature_f",
        "water_temperature",
        now
    )

    wind = forecast.get("wind")
    waves = forecast.get("waves")
    period = forecast.get("period", "")

    # Avoid displaying old cached forecasts.

    try:
        retrieved = datetime.fromisoformat(
            marine_data["retrieved_at"]
        )

        age = now.timestamp() - retrieved.timestamp()

        if not 0 <= age <= 7200:
            wind = None
            waves = None
            period = ""

    except (KeyError, ValueError, TypeError):
        wind = None
        waves = None
        period = ""

    draw_marine_metric(
        draw, 30,
        "WATER TEMP.",
        format_temperature(temperature)
    )

    draw_marine_metric(
        draw, 200,
        "FORECAST WIND",
        wind or "--",
        max_width=185
    )

    waves_text = (
        f"Waves {waves}"
        if waves
        else "Wave forecast unavailable"
    )

    lines = wrap_text(
        draw,
        waves_text,
        max_width=355,
        size=16,
        style="sans"
    )

    if len(lines) > 2:
        lines = wrap_text(
            draw,
            waves_text,
            max_width=355,
            size=14,
            style="sans"
        )
        text_size = 14

    else:
        text_size = 16

    for index, line in enumerate(lines[:2]):

        if index == 1 and len(lines) > 2:
            line += "..."

        draw_fitted_text(
            draw,
            (30, 441 + index * 15),
            line,
            max_width=355,
            size=text_size,
            min_size=12
        )

    source = "Oregon Inlet Marina / NWS"

    if period:
        source += f" · {period}"

    draw_fitted_text(
        draw, (30, 465),
        source,
        max_width=355,
        size=11,
        min_size=10,
        color=BLACK
    )


def draw_ocean_conditions(draw, marine_data, now):

    ocean = marine_data.get("ocean", {})

    temperature = get_fresh_measurement(
        ocean,
        "water_temperature_f",
        "water_temperature",
        now
    )

    height = get_fresh_measurement(
        ocean,
        "wave_height_ft",
        "wave_height",
        now
    )

    period = get_fresh_measurement(
        ocean,
        "wave_period_seconds",
        "wave_period",
        now
    )

    direction = get_fresh_measurement(
        ocean,
        "wave_direction",
        "wave_direction",
        now
    )

    draw_marine_metric(
        draw, 420,
        "WATER TEMP.",
        format_temperature(temperature)
    )

    draw_marine_metric(
        draw, 605,
        "WAVE HEIGHT",
        format_height(height)
    )

    period_text = (
        f"{period:g} sec period"
        if period is not None
        else "Period unavailable"
    )

    if direction:
        period_text += f" · {direction}"

    draw_text(
        draw, (420, 441),
        period_text,
        19, BLACK, "sans"
    )

    draw_text(
        draw, (420, 465),
        "Oregon Inlet buoy 44095",
        11, BLACK, "sans"
    )


# MAIN RENDERER

def main():

    now = datetime.now(TIMEZONE)

    tide_data = load_json(TIDE_FILE)
    marine_data = load_json(MARINE_FILE)

    image = Image.new(
        "RGB",
        (WIDTH, HEIGHT),
        PAPER
    )

    draw = ImageDraw.Draw(image)

    draw_header(draw, now)

    draw_tide_chart(draw, tide_data, now)
    draw_tide_summary(draw, tide_data, now)

    draw_coastal_sections(draw)

    draw_sound_conditions(
        draw, marine_data, now
    )

    draw_ocean_conditions(
        draw, marine_data, now
    )

    image.save(OUTPUT_FILE)

    print(f"Preview generated: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()