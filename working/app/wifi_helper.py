#!/usr/bin/python3

import configparser
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
import uuid

NMCLI = "/usr/bin/nmcli"
INTERFACE = "wlan0"
HOTSPOT_UUID = "21b83828-8f78-4391-b6ec-de152675d116"


def nmcli(*args, timeout=60):
    return subprocess.run(
        [NMCLI, *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False
    )


def active_uuid():
    result = nmcli(
        "-t", "-f", "UUID,DEVICE",
        "connection", "show", "--active"
    )

    for line in result.stdout.splitlines():
        connection_uuid, _, device = line.partition(":")

        if device == INTERFACE:
            return connection_uuid

    return None


def start_hotspot():
    if active_uuid() == HOTSPOT_UUID:
        return True

    result = nmcli(
        "--wait", "30",
        "connection", "up",
        "uuid", HOTSPOT_UUID,
        "ifname", INTERFACE,
        timeout=40
    )

    return (
        result.returncode == 0
        and active_uuid() == HOTSPOT_UUID
    )

def retry_saved():
    current = active_uuid()

    if current is not None and current != HOTSPOT_UUID:
        return {
            "ok": True,
            "wifi_connected": True
        }

    try:
        if current == HOTSPOT_UUID:
            result = nmcli(
                "--wait", "15",
                "connection", "down",
                "uuid", HOTSPOT_UUID,
                timeout=20
            )

            if result.returncode != 0:
                raise RuntimeError("Could not stop hotspot")

        # Allow NetworkManager to select a saved network.
        result = nmcli(
            "--wait", "60",
            "device", "connect", INTERFACE,
            timeout=70
        )

        current = active_uuid()

        if (
            result.returncode == 0
            and current is not None
            and current != HOTSPOT_UUID
        ):
            return {
                "ok": True,
                "wifi_connected": True
            }

    except Exception:
        pass

    try:
        restored = start_hotspot()

    except Exception:
        restored = False

    return {
        "ok": False,
        "wifi_connected": False,
        "hotspot_restored": restored
    }

def validate_credentials(ssid, password, hidden):
    if not isinstance(ssid, str):
        raise ValueError("Invalid network name")

    if not 1 <= len(ssid.encode("utf-8")) <= 32:
        raise ValueError("Invalid network name length")

    if any(ord(c) < 32 or ord(c) == 127 for c in ssid):
        raise ValueError("Invalid network name")

    if not isinstance(password, str):
        raise ValueError("Invalid password")

    if not isinstance(hidden, bool):
        raise ValueError("Invalid hidden network setting")

    valid_passphrase = (
        8 <= len(password) <= 63
        and all(32 <= ord(c) <= 126 for c in password)
    )

    valid_hex_key = (
        len(password) == 64
        and all(
            c in "0123456789abcdefABCDEF"
            for c in password
        )
    )

    if not (valid_passphrase or valid_hex_key):
        raise ValueError("Invalid WPA2 password")


def derive_key(ssid, password):
    if len(password) == 64:
        return password.lower()

    return hashlib.pbkdf2_hmac(
        "sha1",
        password.encode("ascii"),
        ssid.encode("utf-8"),
        4096,
        32
    ).hex()


def create_profile(ssid, password, hidden, profile_uuid):
    key = derive_key(ssid, password)

    # Encode the SSID as bytes to avoid keyfile escaping issues.
    ssid_bytes = "".join(
        f"{byte};" for byte in ssid.encode("utf-8")
    )

    config = configparser.ConfigParser(
        interpolation=None
    )

    config["connection"] = {
        "id": f"weatherstation-wifi-{profile_uuid[:8]}",
        "uuid": profile_uuid,
        "type": "wifi",
        "interface-name": INTERFACE,
        "autoconnect": "false"
    }

    config["wifi"] = {
        "mode": "infrastructure",
        "ssid": ssid_bytes,
        "hidden": str(hidden).lower()
    }

    config["wifi-security"] = {
        "key-mgmt": "wpa-psk",
        "psk": key
    }

    config["ipv4"] = {
        "method": "auto",
        "may-fail": "false"
    }

    config["ipv6"] = {
        "method": "auto"
    }

    buffer = io.StringIO()
    config.write(buffer, space_around_delimiters=False)

    directory = "/etc/NetworkManager/system-connections"

    fd, path = tempfile.mkstemp(
        prefix="weatherstation-",
        suffix=".nmconnection",
        dir=directory
    )

    try:
        os.fchmod(fd, 0o600)

        with os.fdopen(fd, "w") as file:
            file.write(buffer.getvalue())

        result = nmcli(
            "connection", "load", path
        )

        if result.returncode != 0:
            raise RuntimeError("Profile loading failed")

        return path

    except Exception:
        if os.path.exists(path):
            os.unlink(path)
        raise


def connect(ssid, password, hidden):
    validate_credentials(ssid, password, hidden)

    if active_uuid() != HOTSPOT_UUID:
        return {
            "ok": False,
            "message": "Setup hotspot is not active"
        }

    profile_uuid = str(uuid.uuid4())
    profile_path = None
    success = False
    restored = False

    try:
        profile_path = create_profile(
            ssid,
            password,
            hidden,
            profile_uuid
        )

        result = nmcli(
            "--wait", "60",
            "connection", "up",
            "uuid", profile_uuid,
            "ifname", INTERFACE,
            timeout=70
        )

        if (
            result.returncode == 0
            and active_uuid() == profile_uuid
        ):
            result = nmcli(
                "connection", "modify",
                "uuid", profile_uuid,
                "connection.autoconnect", "yes",
                "connection.autoconnect-priority", "100"
            )

            success = result.returncode == 0

    except Exception:
        success = False

    finally:
        if not success:
            try:
                nmcli(
                    "connection", "delete",
                    "uuid", profile_uuid
                )
            except Exception:
                pass

            if profile_path and os.path.exists(profile_path):
                try:
                    os.unlink(profile_path)
                except OSError:
                    pass

            try:
                restored = start_hotspot()
            except Exception:
                restored = False

    if success:
        return {
            "ok": True,
            "message": "Wi-Fi connected"
        }

    return {
        "ok": False,
        "hotspot_restored": restored,
        "message": "Unable to connect to Wi-Fi"
    }


def main():
    try:
        raw = sys.stdin.buffer.read(4097)

        if len(raw) > 4096:
            raise ValueError("Request too large")

        request = json.loads(raw)

        if not isinstance(request, dict):
            raise ValueError("Invalid request")

        action = request.get("action")

        if action == "status":
            current = active_uuid()

            response = {
                "ok": True,
                "wifi_connected": (
                    current is not None
                    and current != HOTSPOT_UUID
                ),
                "hotspot_active": (
                    current == HOTSPOT_UUID
                )
            }

        elif action == "start_hotspot":
            response = {
                "ok": start_hotspot()
            }

        elif action == "retry_saved":
            response = retry_saved()

        elif action == "connect":
            response = connect(
                request.get("ssid"),
                request.get("password"),
                request.get("hidden", False)
            )

        else:
            response = {
                "ok": False,
                "message": "Unsupported action"
            }

    except Exception:
        response = {
            "ok": False,
            "message": "Wi-Fi operation failed"
        }

    print(json.dumps(response))


if __name__ == "__main__":
    main()
