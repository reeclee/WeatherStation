import json
import logging
import signal
import subprocess
import sys
import time

from pathlib import Path
from threading import Event

from render_setup import render_setup
from setup_portal import main as run_portal
from display import show_image


# PROJECT PATHS

APP = Path(__file__).resolve().parent
ROOT = APP.parent

HELPER = "/usr/local/sbin/weatherstation-wifi-helper"
NMCLI = "/usr/bin/nmcli"
INTERFACE = "wlan0"
HOTSPOT_UUID = "21b83828-8f78-4391-b6ec-de152675d116"

# CONFIGURATION
# All intervals are in seconds.

STARTUP_GRACE = 60
DISCONNECT_GRACE = 120
CHECK_INTERVAL = 5
RETRY_INTERVAL = 15

PORTAL_IDLE_TIMEOUT = 600
WEATHER_STOP_TIMEOUT = 200


# LOGGING

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | CONTROLLER | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

log = logging.getLogger("controller")


# GRACEFUL SHUTDOWN

STOP_EVENT = Event()


def request_shutdown(signum, frame):
    STOP_EVENT.set()


# WI-FI MANAGEMENT

def call_helper(action):

    try:

        result = subprocess.run(
            ["sudo", "-n", HELPER],
            input=json.dumps({"action": action}),
            capture_output=True,
            text=True,
            timeout=150
        )

        if result.returncode != 0:
            log.warning("Wi-Fi helper returned an error")
            return None

        return json.loads(result.stdout)

    except Exception:
        log.warning("Wi-Fi helper unavailable")
        return None


def get_network_state():

    try:

        result = subprocess.run(
            [
                NMCLI,
                "-t", "-f", "UUID,DEVICE",
                "connection", "show", "--active"
            ],
            capture_output=True,
            text=True,
            timeout=10
        )

        if result.returncode != 0:
            return "unknown"

        current = None

        for line in result.stdout.splitlines():

            connection_uuid, _, device = line.partition(":")

            if device == INTERFACE:
                current = connection_uuid
                break

        if current is None:
            return "disconnected"

        state = subprocess.run(
            [
                NMCLI,
                "-g", "GENERAL.STATE",
                "device", "show", INTERFACE
            ],
            capture_output=True,
            text=True,
            timeout=10
        )

        if state.returncode != 0:
            return "unknown"

        if state.stdout.strip().split(" ", 1)[0] != "100":
            return "disconnected"

        if current == HOTSPOT_UUID:
            return "hotspot"

        return "connected"

    except Exception:
        return "unknown"


def wait_for_wifi():

    log.info("Checking saved Wi-Fi connections")

    deadline = time.monotonic() + STARTUP_GRACE

    while not STOP_EVENT.is_set():

        state = get_network_state()

        if state == "connected":
            log.info("Saved Wi-Fi connected")
            return True

        if state == "hotspot":
            return False

        if time.monotonic() >= deadline:
            break

        STOP_EVENT.wait(CHECK_INTERVAL)

    return False


# SETUP MODE

def show_setup_screen(state):

    log.info("Displaying setup screen: %s", state)

    image_path = render_setup(state)

    show_image(image_path)


def setup_mode():

    log.info("Entering Wi-Fi setup mode")

    screen_state = "setup"
    last_screen = None

    while not STOP_EVENT.is_set():

        state = get_network_state()

        if state == "connected":
            return

        if state == "unknown":
            STOP_EVENT.wait(RETRY_INTERVAL)
            continue

        if state != "hotspot":

            log.info("Activating setup hotspot")

            response = call_helper("start_hotspot")

            if not response or not response.get("ok"):

                log.warning("Hotspot activation failed")

                STOP_EVENT.wait(RETRY_INTERVAL)
                continue

        if STOP_EVENT.is_set():
            return

        if screen_state != last_screen:

            show_setup_screen(screen_state)

            last_screen = screen_state

        log.info("Starting Wi-Fi setup portal")

        try:

            outcome = run_portal(
                idle_timeout=PORTAL_IDLE_TIMEOUT,
                stop_requested=STOP_EVENT.is_set
            )

        except OSError:

            log.exception("Setup portal unavailable")

            STOP_EVENT.wait(RETRY_INTERVAL)
            continue

        if STOP_EVENT.is_set() or outcome == "stopped":
            STOP_EVENT.set()
            return

        if outcome == "connected":

            if get_network_state() == "connected":

                log.info("Wi-Fi provisioning complete")
                return

            screen_state = "failed"

        elif outcome == "failed":

            log.info("Wi-Fi provisioning failed")

            screen_state = "failed"

        elif outcome == "idle":

            log.info("Attempting saved Wi-Fi recovery")

            response = call_helper("retry_saved")

            if response and response.get("wifi_connected"):

                if get_network_state() == "connected":

                    log.info("Saved Wi-Fi recovered")
                    return

            log.info("Returning to setup portal")

        STOP_EVENT.wait(1)


# WEATHER MODE

def stop_weather(process):

    if process.poll() is not None:
        return

    log.info("Requesting graceful weather shutdown")

    process.terminate()

    try:

        process.wait(timeout=WEATHER_STOP_TIMEOUT)

        log.info("Weather rotation stopped")

    except subprocess.TimeoutExpired:

        log.error("Weather shutdown timed out")

        # Exit the controller so systemd can clean up
        # the service before attempting a restart.
        raise RuntimeError("Weather shutdown timed out")


def weather_mode():

    log.info("Starting weather rotation")

    process = subprocess.Popen(
        [sys.executable, str(APP / "main.py")],
        cwd=ROOT
    )

    disconnected_since = None

    try:

        while not STOP_EVENT.is_set():

            if process.poll() is not None:

                raise RuntimeError(
                    "Weather rotation exited unexpectedly"
                )

            state = get_network_state()

            if state == "connected":

                if disconnected_since is not None:
                    log.info("Wi-Fi connection recovered")

                disconnected_since = None

            elif state == "unknown":

                log.warning("Unable to determine Wi-Fi state")

                disconnected_since = None

            else:

                if disconnected_since is None:

                    disconnected_since = time.monotonic()

                    log.warning("Wi-Fi connection lost")

                elapsed = (
                    time.monotonic() - disconnected_since
                )

                if elapsed >= DISCONNECT_GRACE:

                    log.info(
                        "Wi-Fi recovery window expired"
                    )

                    return

            STOP_EVENT.wait(CHECK_INTERVAL)

    finally:

        stop_weather(process)


# MAIN ENTRY POINT

def main():

    signal.signal(signal.SIGTERM, request_shutdown)
    signal.signal(signal.SIGINT, request_shutdown)

    log.info("=" * 50)
    log.info("Coastal weather station controller started")

    connected = wait_for_wifi()

    try:

        while not STOP_EVENT.is_set():

            if not connected:

                setup_mode()

            if STOP_EVENT.is_set():
                break

            weather_mode()

            connected = wait_for_wifi()

    finally:

        log.info("Weather station controller stopped")


if __name__ == "__main__":
    main()