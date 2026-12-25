import signal
from threading import Event

import sys
import time
import logging
import subprocess

from pathlib import Path
from logging.handlers import RotatingFileHandler


# PROJECT PATHS

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"

LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)

LOG_FILE = LOG_DIR / "weatherstation.log"


# CONFIGURATION
# All intervals are in seconds.

SCREEN_DURATION = 210

WEATHER_REFRESH = 15 * 60
MARINE_REFRESH = 30 * 60
TIDE_REFRESH = 24 * 60 * 60

RETRY_INTERVAL = 2 * 60
SCREEN_RETRY = 10

SCRIPT_TIMEOUT = 180

# Set True for local development.
# This generates previews without using the Inky.

PREVIEW_ONLY = False

# GRACEFUL SHUTDOWN

STOP_EVENT = Event()


def request_shutdown(signum, frame):
    STOP_EVENT.set()

# LOGGING

logger = logging.getLogger("weatherstation")
logger.setLevel(logging.INFO)

formatter = logging.Formatter(
    "%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

console_handler = logging.StreamHandler()
console_handler.setFormatter(formatter)

file_handler = RotatingFileHandler(
    LOG_FILE,
    maxBytes=1_000_000,
    backupCount=2,
    encoding="utf-8"
)

file_handler.setFormatter(formatter)

logger.addHandler(console_handler)
logger.addHandler(file_handler)


# DATA SOURCES

DATA_SOURCES = {
    "weather": {
        "script": "weather.py",
        "cache": APP / "weather_data.json",
        "interval": WEATHER_REFRESH,
        "next_refresh": 0
    },

    "tides": {
        "script": "tides.py",
        "cache": APP / "tide_data.json",
        "interval": TIDE_REFRESH,
        "next_refresh": 0
    },

    "marine": {
        "script": "marine.py",
        "cache": APP / "marine_data.json",
        "interval": MARINE_REFRESH,
        "next_refresh": 0
    }
}


# SCREEN CONFIGURATION

SCREENS = [
    {
        "name": "Current weather",
        "renderer": "render.py",
        "image": ROOT / "preview.png",
        "duration": SCREEN_DURATION
    },

    {
        "name": "Tides and coastal conditions",
        "renderer": "render_tides.py",
        "image": ROOT / "preview_tides.png",
        "duration": SCREEN_DURATION
    }
]


# SCRIPT EXECUTION

def run_script(script_name):

    script_path = APP / script_name

    if not script_path.exists():

        logger.error(
            "Script not found: %s",
            script_path
        )

        return False

    try:

        result = subprocess.run(
            [
                sys.executable,
                str(script_path)
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=SCRIPT_TIMEOUT
        )

        if result.returncode != 0:

            logger.error(
                "%s failed with exit code %s",
                script_name,
                result.returncode
            )

            if result.stdout:
                logger.error(result.stdout.strip())

            if result.stderr:
                logger.error(result.stderr.strip())

            return False

        logger.info(
            "%s completed successfully",
            script_name
        )

        return True

    except subprocess.TimeoutExpired:

        logger.error(
            "%s exceeded its time limit",
            script_name
        )

        return False

    except OSError as error:

        logger.error(
            "Could not run %s: %s",
            script_name,
            error
        )

        return False


# DATA REFRESH

def refresh_source(name, source):

    logger.info(
        "Refreshing %s data",
        name
    )

    success = run_script(
        source["script"]
    )

    if success and source["cache"].exists():

        source["next_refresh"] = (
            time.monotonic()
            + source["interval"]
        )

        logger.info(
            "%s data refreshed",
            name
        )

    else:

        source["next_refresh"] = (
            time.monotonic()
            + RETRY_INTERVAL
        )

        if source["cache"].exists():

            logger.warning(
                "Using existing %s cache",
                name
            )

        else:

            logger.warning(
                "No cached %s data available",
                name
            )

    return success


def refresh_due_sources():

    for name, source in DATA_SOURCES.items():

        if STOP_EVENT.is_set():
            return

        if time.monotonic() >= source["next_refresh"]:

            refresh_source(name, source)


# SCREEN RENDERING

def render_screen(screen):

    logger.info(
        "Rendering: %s",
        screen["name"]
    )

    success = run_script(
        screen["renderer"]
    )

    if not success:

        logger.warning(
            "Could not render %s",
            screen["name"]
        )

        return False

    if not screen["image"].exists():

        logger.error(
            "Preview image not found: %s",
            screen["image"]
        )

        return False

    return True


# PHYSICAL DISPLAY

def display_screen(screen):

    if PREVIEW_ONLY:

        logger.info(
            "Preview generated: %s",
            screen["image"]
        )

        return True

    try:

        from display import show_image

        show_image(
            str(screen["image"])
        )

        logger.info(
            "Displayed: %s",
            screen["name"]
        )

        return True

    except Exception as error:

        logger.exception(
            "Display failed: %s",
            error
        )

        return False


# SCREEN ROTATION

def rotate_screens():

    screen_index = 0

    while not STOP_EVENT.is_set():

        refresh_due_sources()

        if STOP_EVENT.is_set():
            break

        screen = SCREENS[screen_index]

        logger.info(
            "Preparing screen: %s",
            screen["name"]
        )

        rendered = render_screen(screen)

        if STOP_EVENT.is_set():
            break

        displayed = False

        if rendered:

            displayed = display_screen(screen)

        if STOP_EVENT.is_set():
            break

        if displayed:

            wait_time = screen["duration"]

        else:

            wait_time = SCREEN_RETRY

            logger.warning(
                "Screen failed; continuing rotation"
            )

        screen_index = (
            screen_index + 1
        ) % len(SCREENS)

        logger.info(
            "Waiting %s seconds",
            wait_time
        )

        STOP_EVENT.wait(wait_time)


# MAIN CONTROLLER

def main():

    signal.signal(signal.SIGTERM, request_shutdown)
    signal.signal(signal.SIGINT, request_shutdown)

    logger.info("=" * 50)

    logger.info(
        "Outer Banks Weather Station starting"
    )

    logger.info(
        "Python executable: %s",
        sys.executable
    )

    logger.info(
        "Preview-only mode: %s",
        PREVIEW_ONLY
    )

    logger.info(
        "Configured screens: %s",
        len(SCREENS)
    )

    try:

        rotate_screens()

    except KeyboardInterrupt:

        logger.info(
            "Weather station stopped by user"
        )

    finally:

        logger.info(
            "Weather station controller stopped"
        )


if __name__ == "__main__":
    main()