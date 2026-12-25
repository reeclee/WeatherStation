
import sys
from pathlib import Path

import qrcode
from PIL import Image, ImageDraw

from render import (
    font,
    draw_text,
    PAPER,
    BLACK,
    BLUE,
    RED,
)

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_FILE = ROOT / "preview_setup.png"

WIDTH = 800
HEIGHT = 480

SETUP_SSID = "WeatherStation-Setup"
SETUP_URL = "http://10.42.0.1:8080"


def draw_header(draw, status="SETUP MODE"):
    draw_text(
        draw, (30, 20),
        "COASTAL WEATHER STATION",
        30, BLACK, "serif_bold"
    )

    draw_text(
        draw, (770, 37),
        status,
        16, BLUE, "sans_bold",
        anchor="rm"
    )

    draw.line((30, 85, 770, 85), fill=BLACK, width=1)


def draw_footer(draw):
    draw.line(
        (30, 435, 770, 435),
        fill=BLACK,
        width=1
    )

    draw_text(
        draw, (30, 450),
        "WI-FI CONFIGURATION",
        12, BLACK, "sans"
    )

def draw_qr_code(image, draw):
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=6,
        border=4
    )

    qr.add_data(SETUP_URL)
    qr.make(fit=True)

    qr_image = qr.make_image(
        fill_color="black",
        back_color="white"
    ).convert("RGB")

    x = 650 - qr_image.width // 2
    y = 270 - qr_image.height // 2

    image.paste(qr_image, (x, y))

    draw_text(
        draw, (650, 381),
        "SCAN TO CONTINUE",
        13, BLUE, "sans_bold",
        anchor="mm"
    )


def draw_setup(image, draw, failed=False):
    if failed:
        draw_header(draw, "CONNECTION FAILED")

        draw_text(
            draw, (30, 110),
            "Unable to connect.",
            34, BLACK, "serif_bold"
        )

        draw_text(
            draw, (30, 162),
            "Check your network name and password, then try again.",
            17, RED, "sans"
        )
    else:
        draw_header(draw)

        draw_text(
            draw, (30, 110),
            "Welcome to the coast.",
            34, BLACK, "serif_bold"
        )

        draw_text(
            draw, (30, 162),
            "Connect to Wi-Fi to begin receiving local conditions.",
            17, BLACK, "sans"
        )

    draw_text(
        draw, (30, 210),
        "01 / JOIN THE SETUP NETWORK",
        15, BLUE, "sans_bold"
    )

    draw_text(
        draw, (30, 238),
        SETUP_SSID,
        24, BLACK, "sans_bold"
    )

    draw_text(
        draw, (30, 274),
        "Use the password on your setup card.",
        16, BLACK, "sans"
    )

    draw_text(
        draw, (30, 315),
        "02 / OPEN THE SETUP PAGE",
        15, BLUE, "sans_bold"
    )

    draw_text(
        draw, (30, 343),
        SETUP_URL,
        24, BLACK, "sans"
    )

    draw_text(
        draw, (30, 379),
        "Or scan the QR code with your phone.",
        16, BLACK, "sans"
    )

    draw_qr_code(image, draw)
    draw_footer(draw)


def draw_connecting(draw):
    draw_header(draw, "CONNECTING")

    draw_text(
        draw, (400, 165),
        "Connecting to Wi-Fi",
        34, BLACK, "serif_bold",
        anchor="mm"
    )

    draw_text(
        draw, (400, 225),
        "Your weather station is joining your network.",
        19, BLACK, "sans",
        anchor="mm"
    )

    draw_text(
        draw, (400, 265),
        "Your phone may disconnect from the setup network.",
        17, BLACK, "sans",
        anchor="mm"
    )

    draw_text(
        draw, (400, 340),
        "PLEASE WAIT",
        16, BLUE, "sans_bold",
        anchor="mm"
    )

    draw_footer(draw)


def draw_connected(draw):
    draw_header(draw, "CONNECTED")

    draw.ellipse(
        (365, 115, 435, 185),
        outline=BLUE,
        width=3
    )

    draw.line(
        [(382, 150), (395, 163), (419, 137)],
        fill=BLUE,
        width=5
    )

    draw_text(
        draw, (400, 230),
        "You're connected.",
        34, BLACK, "serif_bold",
        anchor="mm"
    )

    draw_text(
        draw, (400, 285),
        "Your weather station has joined your Wi-Fi network.",
        18, BLACK, "sans",
        anchor="mm"
    )

    draw_text(
        draw, (400, 335),
        "Retrieving local conditions...",
        17, BLUE, "sans_bold",
        anchor="mm"
    )

    draw_footer(draw)


def render_setup(state="setup"):
    image = Image.new("RGB", (WIDTH, HEIGHT), PAPER)
    draw = ImageDraw.Draw(image)

    if state == "setup":
        draw_setup(image, draw)

    elif state == "failed":
        draw_setup(image, draw, failed=True)

    elif state == "connecting":
        draw_connecting(draw)

    elif state == "connected":
        draw_connected(draw)

    else:
        raise ValueError(f"Unknown setup state: {state}")

    image.save(OUTPUT_FILE)
    print(f"Setup preview saved: {OUTPUT_FILE}")

    return OUTPUT_FILE


if __name__ == "__main__":
    state = sys.argv[1] if len(sys.argv) > 1 else "setup"
    render_setup(state)
