
import subprocess
import logging
import uuid

logger = logging.getLogger("weatherstation.wifi")

INTERFACE = "wlan0"
HOTSPOT_PROFILE = "weatherstation-setup"
HOTSPOT_UUID = "21b83828-8f78-4391-b6ec-de152675d116"
CONNECTION_TIMEOUT = 45


def run_nmcli(*args, timeout=60):
    return subprocess.run(
        ["/usr/bin/nmcli", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False
    )


def active_wifi_uuid():
    result = run_nmcli(
        "-t",
        "-f", "UUID,DEVICE",
        "connection", "show", "--active"
    )

    if result.returncode != 0:
        return None

    for line in result.stdout.splitlines():
        connection_uuid, _, device = line.partition(":")

        if device == INTERFACE:
            return connection_uuid

    return None


def wifi_connected():
    connection_uuid = active_wifi_uuid()

    return (
        connection_uuid is not None
        and connection_uuid != HOTSPOT_UUID
    )


def hotspot_active():
    return active_wifi_uuid() == HOTSPOT_UUID


def start_hotspot():
    if hotspot_active():
        return True

    logger.info("Activating setup hotspot")

    try:
        result = run_nmcli(
            "--wait", "30",
            "connection", "up",
            "uuid", HOTSPOT_UUID,
            "ifname", INTERFACE,
            timeout=40
        )

        return (
            result.returncode == 0
            and hotspot_active()
        )

    except (OSError, subprocess.TimeoutExpired):
        logger.error("Hotspot activation failed")
        return False


def validate_credentials(ssid, password):
    if not isinstance(ssid, str):
        raise ValueError("Invalid network name")

    if not 1 <= len(ssid.encode("utf-8")) <= 32:
        raise ValueError(
            "Network name must be 1–32 bytes"
        )

    if not isinstance(password, str):
        raise ValueError("Invalid password")

    if "\x00" in ssid or "\x00" in password:
        raise ValueError("Invalid credentials")

    valid_passphrase = (
        8 <= len(password) <= 63
        and all(32 <= ord(c) <= 126 for c in password)
    )

    valid_hex_key = (
        len(password) == 64
        and all(c in "0123456789abcdefABCDEF"
                for c in password)
    )

    if not (valid_passphrase or valid_hex_key):
        raise ValueError(
            "Enter a valid WPA2 Wi-Fi password"
        )


def connect_to_wifi(ssid, password, hidden=False):
    validate_credentials(ssid, password)

    profile_uuid = str(uuid.uuid4())
    profile_name = f"weatherstation-wifi-{profile_uuid[:8]}"

    success = False

    logger.info("Attempting Wi-Fi connection")

    try:
        result = run_nmcli(
            "connection", "add",
            "type", "wifi",
            "ifname", INTERFACE,
            "con-name", profile_name,
            "connection.uuid", profile_uuid,
            "connection.autoconnect", "no",
            "ssid", ssid,
            "802-11-wireless.hidden",
            "yes" if hidden else "no",
            "802-11-wireless-security.key-mgmt",
            "wpa-psk",
            "802-11-wireless-security.psk",
            password,
            "ipv4.method", "auto",
            "ipv6.method", "auto"
        )

        if result.returncode != 0:
            logger.warning("Could not create Wi-Fi profile")
            return False

        result = run_nmcli(
            "--wait", str(CONNECTION_TIMEOUT),
            "connection", "up",
            "uuid", profile_uuid,
            "ifname", INTERFACE,
            timeout=CONNECTION_TIMEOUT + 10
        )

        if (
            result.returncode != 0
            or active_wifi_uuid() != profile_uuid
        ):
            logger.warning("Wi-Fi connection unsuccessful")
            return False

        result = run_nmcli(
            "connection", "modify",
            "uuid", profile_uuid,
            "connection.autoconnect", "yes",
            "connection.autoconnect-priority", "100"
        )

        if result.returncode != 0:
            logger.warning("Could not save Wi-Fi profile")
            return False

        success = True

        logger.info("Wi-Fi connection successful")

        return True

    except (OSError, subprocess.TimeoutExpired):
        logger.error("Wi-Fi connection attempt failed")
        return False

    finally:
        if not success:
            try:
                run_nmcli(
                    "connection", "delete",
                    "uuid", profile_uuid
                )
            except (OSError, subprocess.TimeoutExpired):
                logger.warning(
                    "Could not remove temporary profile"
                )

            if not start_hotspot():
                logger.error(
                    "Could not restore setup hotspot"
                )


if __name__ == "__main__":
    print(f"Wi-Fi connected: {wifi_connected()}")
    print(f"Hotspot active: {hotspot_active()}")
