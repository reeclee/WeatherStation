import json
import textwrap
import platform

from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
from astronomy import get_astronomy

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "app" / "weather_data.json"
ASSETS = ROOT / "assets"

TIMEZONE = ZoneInfo("America/New_York")

WIDTH, HEIGHT = 800, 480

# White background and restrained Spectra 6-compatible colors
PAPER = (255, 255, 255)
BLACK = (0, 0, 0)
GREY = (95, 98, 98)
BLUE = (0, 72, 160)
YELLOW = (255, 210, 0)
RED = (200, 32, 38)


if platform.system() == "Windows":
    FONT_SANS = "arial.ttf"
    FONT_SANS_BOLD = "arialbd.ttf"
    FONT_SERIF = "georgia.ttf"
    FONT_SERIF_BOLD = "georgiab.ttf"
else:
    FONT_SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    FONT_SANS_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    FONT_SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"
    FONT_SERIF_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"


def font(size, style="sans"):
    fonts = {
        "sans": FONT_SANS,
        "sans_bold": FONT_SANS_BOLD,
        "serif": FONT_SERIF,
        "serif_bold": FONT_SERIF_BOLD,
    }

    try:
        return ImageFont.truetype(fonts[style], size)
    except OSError:
        return ImageFont.load_default()


def draw_text(draw, position, text, size, color=BLACK,
              style="sans", anchor=None):
    draw.text(
        position,
        str(text),
        font=font(size, style),
        fill=color,
        anchor=anchor
    )


def get_lighthouse(description):
    description = (description or "").lower()

    if any(word in description for word in ["thunder", "storm"]):
        filename = "lighthouse_storm.png"
    elif any(word in description for word in ["rain", "shower"]):
        filename = "lighthouse_rain.png"
    elif "wind" in description:
        filename = "lighthouse_windy.png"
    elif "cloud" in description or "overcast" in description:
        filename = "lighthouse_partial_clouds.png"
    elif "sun" in description or "clear" in description:
        filename = "lighthouse_sunny.png"
    else:
        filename = "lighthouse.png"

    path = ASSETS / filename

    if not path.exists():
        path = ASSETS / "lighthouse.png"

    return path


def get_forecast_days(periods):
    """Return the next two days and their nighttime lows."""
    days = []
    timezone = ZoneInfo("America/New_York")
    today = datetime.now(timezone).date()

    for index, period in enumerate(periods):
        if not period.get("daytime"):
            continue

        start = datetime.fromisoformat(
            period["start_time"]
        ).astimezone(timezone)

        if start.date() <= today:
            continue

        night = None

        if index + 1 < len(periods):
            candidate = periods[index + 1]

            if not candidate.get("daytime"):
                night = candidate

        days.append({
            "name": start.strftime("%A"),
            "high": period.get("temperature"),
            "unit": period.get("temperature_unit", "F"),
            "low": night.get("temperature") if night else None,
            "description": period.get("description", ""),
        })

        if len(days) == 2:
            break

    return days


def format_date(timestamp):
    """Format the retrieval date in Eastern time."""
    try:
        date = datetime.fromisoformat(timestamp)
        date = date.astimezone(TIMEZONE)
    except (ValueError, TypeError):
        date = datetime.now(TIMEZONE)

    return date.strftime("%A, %B %d").replace(" 0", " ")


def draw_metric(draw, x, y, label, value, unit=""):
    draw_text(
        draw, (x, y),
        label, 16, BLUE, "sans_bold"
    )

    draw_text(
        draw, (x, y + 23),
        f"{value}{unit}" if value is not None else "--",
        28, BLACK, "sans"
    )


def simplify_forecast(description):
    """Simplify forecast wording without losing key conditions."""
    replacements = {
        "Chance Light Rain": "Chance of rain",
        "Light Rain": "Rain",
        "Showers And Thunderstorms": "Thunderstorms",
        "Slight Chance": "Slight chance of",
    }

    for original, replacement in replacements.items():
        description = description.replace(original, replacement)

    return description


def wrap_text(draw, text, max_width, size, style="sans"):
    """Wrap text based on its rendered pixel width."""
    words = text.split()
    lines = []
    current = ""

    selected_font = font(size, style)

    for word in words:
        candidate = f"{current} {word}".strip()

        if draw.textlength(candidate, font=selected_font) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word

    if current:
        lines.append(current)

    return lines


def draw_weather_icon(draw, x, y, description, size=48):
    """Draw a weather icon using e-ink-friendly shapes."""

    description = (description or "").lower()

    yellow = (240, 195, 30)
    white = PAPER
    ink = BLACK
    blue = BLUE

    scale = size / 48

    def point(px, py):
        return (
            round(x + px * scale),
            round(y + py * scale)
        )

    def bounds(x1, y1, x2, y2):
        return (*point(x1, y1), *point(x2, y2))

    def line(points, color=ink, width=2):
        draw.line(
            [point(px, py) for px, py in points],
            fill=color,
            width=max(1, round(width * scale))
        )

    def sun(cx, cy, radius=9):
        import math

        draw.ellipse(
            bounds(
                cx - radius, cy - radius,
                cx + radius, cy + radius
            ),
            fill=yellow,
            outline=ink,
            width=2
        )

        for index in range(8):
            angle = index * math.pi / 4

            line([
                (
                    cx + math.cos(angle) * (radius + 4),
                    cy + math.sin(angle) * (radius + 4)
                ),
                (
                    cx + math.cos(angle) * (radius + 9),
                    cy + math.sin(angle) * (radius + 9)
                )
            ])

    def cloud(offset_y=0):
        draw.ellipse(
            bounds(4, 17 + offset_y, 24, 35 + offset_y),
            fill=white, outline=ink, width=2
        )

        draw.ellipse(
            bounds(14, 9 + offset_y, 35, 35 + offset_y),
            fill=white, outline=ink, width=2
        )

        draw.ellipse(
            bounds(28, 18 + offset_y, 45, 35 + offset_y),
            fill=white, outline=ink, width=2
        )

        draw.rectangle(
            bounds(14, 23 + offset_y, 35, 32 + offset_y),
            fill=white
        )

        line([
            (13, 35 + offset_y),
            (37, 35 + offset_y)
        ])

    if "thunder" in description or "storm" in description:
        cloud(-6)

        draw.polygon(
            [
                point(24, 27),
                point(15, 38),
                point(24, 38),
                point(20, 47),
                point(35, 33),
                point(26, 33)
            ],
            fill=yellow,
            outline=ink
        )

        line([(8, 34), (5, 42)], blue, 3)
        line([(42, 34), (39, 42)], blue, 3)

    elif "rain" in description or "shower" in description:
        cloud(-6)

        for px in [12, 25, 38]:
            line([(px, 33), (px - 4, 43)], blue, 3)

    elif "snow" in description:
        cloud(-6)

        for px in [12, 25, 38]:
            line([(px - 3, 39), (px + 3, 39)], blue)
            line([(px, 36), (px, 42)], blue)

    elif "fog" in description:
        cloud(-6)

        for py in [34, 40, 46]:
            line([(5, py), (43, py)], ink, 2)

    elif "partly" in description or "mostly sunny" in description:
        sun(15, 15, 8)
        cloud(5)

    elif "cloud" in description or "overcast" in description:
        cloud(2)

    elif "sunny" in description or "clear" in description:
        sun(24, 24, 11)

    elif "wind" in description:
        for py in [13, 24, 35]:
            line([
                (4, py),
                (35, py),
                (42, py - 5)
            ], ink, 3)

    else:
        cloud()


def draw_moon_icon(draw, x, y, phase, size=30):
    import math

    scale = 4
    resolution = size * scale
    radius = resolution / 2

    angle = (phase / 28) * 2 * math.pi
    waxing = phase < 14

    moon_image = Image.new(
        "RGB",
        (resolution, resolution),
        PAPER
    )

    moon_draw = ImageDraw.Draw(moon_image)

    for py in range(resolution):
        dy = py + 0.5 - radius

        for px in range(resolution):
            dx = px + 0.5 - radius

            if dx * dx + dy * dy > radius * radius:
                continue

            edge = math.sqrt(
                max(0, radius * radius - dy * dy)
            )

            if waxing:
                illuminated = dx >= math.cos(angle) * edge
            else:
                illuminated = dx <= -math.cos(angle) * edge

            moon_draw.point(
                (px, py),
                fill=PAPER if illuminated else BLACK
            )

    moon_draw.ellipse(
        (0, 0, resolution - 1, resolution - 1),
        outline=BLACK,
        width=scale
    )

    moon_image = moon_image.resize(
        (size, size),
        Image.Resampling.LANCZOS
    )

    draw.bitmap(
        (x, y),
        moon_image.convert("L").point(
            lambda value: 255 if value < 128 else 0
        ).convert("1"),
        fill=BLACK
    )


def draw_solar_icon(draw, x, y, rising=True):
    # Horizon
    draw.line(
        (x, y + 16, x + 22, y + 16),
        fill=BLACK,
        width=2
    )

    # Sun
    draw.pieslice(
        (x + 4, y + 8, x + 18, y + 22),
        180, 360,
        fill=YELLOW,
        outline=BLACK,
        width=1
    )

    # Direction arrow
    draw.line(
        (x + 11, y, x + 11, y + 6),
        fill=BLACK,
        width=2
    )

    if rising:
        points = [
            (x + 7, y + 4),
            (x + 11, y),
            (x + 15, y + 4)
        ]
    else:
        points = [
            (x + 7, y + 2),
            (x + 11, y + 6),
            (x + 15, y + 2)
        ]

    draw.line(points, fill=BLACK, width=2)


def get_today_temperatures(weather):
    """Return the saved forecast high and low for today."""

    today = datetime.now(TIMEZONE).date().isoformat()

    daily_temperatures = weather.get(
        "daily_temperatures", {}
    )

    today_data = daily_temperatures.get(today, {})

    high = today_data.get("high")
    low = today_data.get("low")

    return high, low


def format_temperature(value):
    """Format a temperature without unnecessary decimals."""

    if value is None:
        return "--"

    return f"{value:g}°"


def draw_today_temperatures(draw, weather):
    """Draw today's forecast high and low."""

    high, low = get_today_temperatures(weather)

    # High temperature
    draw_text(
        draw, (30, 298),
        "HIGH",
        16, BLUE, "sans_bold"
    )

    draw_text(
        draw, (84, 291),
        format_temperature(high),
        27, BLACK, "serif_bold"
    )

    # Low temperature
    draw_text(
        draw, (165, 298),
        "LOW",
        16, BLUE, "sans_bold"
    )

    draw_text(
        draw, (213, 291),
        format_temperature(low),
        27, BLACK, "serif_bold"
    )


def draw_current_conditions(draw, observation, weather):
    """Draw the current temperature, description and daily range."""

    draw_text(
        draw, (30, 102),
        "CURRENT CONDITIONS",
        16, BLUE, "sans_bold"
    )

    temperature = observation.get("temperature_f")

    draw_text(
        draw, (22, 115),
        f"{temperature}°" if temperature is not None else "--°",
        98, BLACK, "serif_bold"
    )

    conditions = observation.get(
        "description"
    ) or "Unavailable"

    conditions = conditions.title()

    condition_size = 28

    condition_lines = wrap_text(
        draw,
        conditions,
        max_width=270,
        size=condition_size,
        style="serif_bold"
    )

    # Reduce the font size for longer weather descriptions.
    # This reserves space for the high and low temperatures.
    if len(condition_lines) > 1:
        condition_size = 23

        condition_lines = wrap_text(
            draw,
            conditions,
            max_width=270,
            size=condition_size,
            style="serif_bold"
        )

    if len(condition_lines) > 2:
        condition_size = 20

        condition_lines = wrap_text(
            draw,
            conditions,
            max_width=270,
            size=condition_size,
            style="serif_bold"
        )

    if len(condition_lines) > 2:
        condition_lines = condition_lines[:2]

        last_line = condition_lines[-1]

        while last_line and draw.textlength(
            last_line + "...",
            font=font(condition_size, "serif_bold")
        ) > 270:
            last_line = last_line[:-1]

        condition_lines[-1] = last_line.rstrip() + "..."

    # Keep single-line descriptions near their original
    # position. Move two-line descriptions slightly upward.
    condition_y = 245 if len(condition_lines) == 1 else 232

    for index, line in enumerate(condition_lines):
        draw_text(
            draw,
            (30, condition_y + index * (condition_size + 3)),
            line,
            condition_size,
            BLACK,
            "serif_bold"
        )

    draw_today_temperatures(draw, weather)


def main():
    with open(DATA_FILE, encoding="utf-8") as file:
        weather = json.load(file)

    observation = weather.get("observation") or {}
    forecast = weather.get("forecast", [])
    astronomy = get_astronomy()

    image = Image.new("RGB", (WIDTH, HEIGHT), PAPER)
    draw = ImageDraw.Draw(image)

    # HEADER
    draw_text(
        draw, (28, 12),
        "OUTER BANKS",
        34, BLACK, "serif_bold"
    )

    draw_text(
        draw, (30, 53),
        "RODANTHE  /  NORTH CAROLINA",
        15, BLACK, "sans_bold"
    )

    date = datetime.now(
        TIMEZONE
    ).strftime("%A, %B %d").replace(" 0", " ")

    weekday, calendar_date = date.split(", ", 1)

    draw_text(
        draw, (772, 12),
        weekday,
        22, BLACK, "serif", anchor="ra"
    )

    draw_text(
        draw, (772, 43),
        calendar_date.upper(),
        17, BLACK, "sans_bold", anchor="ra"
    )

    # Editorial header
    draw.line((28, 80, 772, 80), fill=BLACK, width=2)

    # CURRENT CONDITIONS
    draw_current_conditions(
        draw,
        observation,
        weather
    )

    # WEATHER MEASUREMENTS
    wind = observation.get("wind_mph")
    direction = observation.get("wind_direction")

    wind_display = f"{wind} mph" if wind is not None else None

    compass = [
        "N", "NE", "E", "SE",
        "S", "SW", "W", "NW"
    ]

    if wind_display and direction is not None and wind != 0:
        cardinal = compass[round(direction / 45) % 8]
        wind_display += f" {cardinal}"

    draw_metric(
        draw, 320, 100,
        "WIND",
        wind_display
    )

    draw_metric(
        draw, 320, 177,
        "HUMIDITY",
        observation.get("humidity"),
        "%"
    )

    pressure_hpa = observation.get("pressure_hpa")

    pressure_inhg = (
        f"{pressure_hpa * 0.029529983:.2f}"
        if pressure_hpa is not None
        else None
    )

    draw_metric(
        draw, 320, 254,
        "PRESSURE",
        pressure_inhg,
        " inHg"
    )

    # Measurement separators
    draw.line((320, 166, 535, 166), fill=BLACK, width=1)
    draw.line((320, 243, 535, 243), fill=BLACK, width=1)

    # LIGHTHOUSE ARTWORK
    if forecast:
        lighthouse_path = get_lighthouse(
            forecast[0].get("description")
        )
    else:
        lighthouse_path = ASSETS / "lighthouse.png"

    if lighthouse_path.exists():
        lighthouse = Image.open(
            lighthouse_path
        ).convert("RGBA")

        lighthouse.thumbnail(
            (180, 225),
            Image.Resampling.LANCZOS
        )

        x = 565 + (190 - lighthouse.width) // 2
        y = 92 + (225 - lighthouse.height) // 2

        image.paste(lighthouse, (x, y), lighthouse)

    # DAILY ALMANAC SECTION

    # Forecast top border
    draw.line(
        (280, 328, 772, 328),
        fill=BLUE,
        width=3
    )

    # Section headings
    draw_text(
        draw, (30, 341),
        "SUN & MOON",
        16, BLUE, "sans_bold"
    )

    draw_text(
        draw, (280, 337),
        "The days ahead",
        25, BLACK, "serif_bold"
    )

    # Forecast heading underline
    draw.line(
        (280, 368, 772, 368),
        fill=BLUE,
        width=1
    )

    # Vertical section divider
    draw.line(
        (265, 340, 265, 470),
        fill=GREY,
        width=1
    )

    # TODAY'S ASTRONOMY

    # Sunrise
    draw_text(
        draw, (30, 378),
        "Sunrise",
        18, BLACK, "sans"
    )

    draw_solar_icon(
        draw, 116, 377,
        rising=True
    )

    draw_text(
        draw, (248, 376),
        astronomy["sunrise"],
        20, BLACK, "sans",
        anchor="ra"
    )

    # Sunset
    draw_text(
        draw, (30, 410),
        "Sunset",
        18, BLACK, "sans"
    )

    draw_solar_icon(
        draw, 116, 409,
        rising=False
    )

    draw_text(
        draw, (248, 408),
        astronomy["sunset"],
        20, BLACK, "sans",
        anchor="ra"
    )

    # Moon phase
    draw_moon_icon(
        draw, 30, 439,
        astronomy["moon_age"],
        size=27
    )

    moon_phase = astronomy["moon_phase"]

    moon_size = 18

    if draw.textlength(
        moon_phase,
        font=font(moon_size, "sans")
    ) > 183:
        moon_size = 16

    draw_text(
        draw, (65, 441),
        moon_phase,
        moon_size, BLACK, "sans"
    )

    # TWO-DAY FORECAST
    days = get_forecast_days(forecast)
    column_width = 250

    for index, day in enumerate(days):
        x = 280 + index * column_width

        # Vertical forecast divider
        if index > 0:
            draw.line(
                (x - 15, 377, x - 15, 470),
                fill=GREY,
                width=1
            )

        # Day of week
        draw_text(
            draw, (x, 375),
            day["name"].upper(),
            17, BLUE, "sans_bold"
        )

        # High and low temperatures
        high = day["high"]
        low = day["low"]

        high_text = (
            f"{high}°" if high is not None else "--"
        )

        low_text = (
            f"/ {low}°" if low is not None else ""
        )

        draw_text(
            draw, (x, 394),
            high_text,
            34, BLACK, "serif_bold"
        )

        high_width = draw.textlength(
            high_text,
            font=font(34, "serif_bold")
        )

        draw_text(
            draw, (x + high_width + 6, 405),
            low_text,
            23, BLACK, "sans"
        )

        # Weather icon
        draw_weather_icon(
            draw,
            x + 185,
            377,
            day["description"],
            size=44
        )

        # Forecast description
        description = simplify_forecast(
            day["description"]
        ).capitalize()

        description_size = 18

        lines = wrap_text(
            draw,
            description,
            max_width=225,
            size=description_size,
            style="sans"
        )

        if len(lines) > 2:
            description_size = 16

            lines = wrap_text(
                draw,
                description,
                max_width=225,
                size=description_size,
                style="sans"
            )

        for line_index, line in enumerate(lines[:2]):
            draw_text(
                draw,
                (x, 435 + line_index * 20),
                line,
                description_size,
                BLACK,
                "sans"
            )

    # SAVE PREVIEW
    output = ROOT / "preview.png"
    image.save(output)

    print(f"Preview generated: {output}")


if __name__ == "__main__":
    main()