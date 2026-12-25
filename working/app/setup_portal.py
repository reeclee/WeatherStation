import json
import secrets
import subprocess
import time

from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs


APP = Path(__file__).resolve().parent
TEMPLATE = APP / "templates" / "wifi_setup.html"

HOST = "10.42.0.1"
PORT = 8080
SETUP_URL = f"http://{HOST}:{PORT}"

HELPER = "/usr/local/sbin/weatherstation-wifi-helper"


class SetupHandler(BaseHTTPRequestHandler):

    def setup(self):
        super().setup()
        self.connection.settimeout(10)
        self.server.last_activity = time.monotonic()

    def send_html(self, content, status=200):
        if isinstance(content, str):
            content = content.encode("utf-8")

        self.send_response(status)
        self.send_header(
            "Content-Type", "text/html; charset=utf-8"
        )
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(content)
        self.wfile.flush()

    def valid_host(self):
        return self.headers.get("Host") == f"{HOST}:{PORT}"

    def do_GET(self):
        if not self.valid_host():
            self.send_error(403)
            return

        if self.path not in ("/", "/index.html"):
            self.send_error(404)
            return

        try:
            content = TEMPLATE.read_text(encoding="utf-8")

            content = content.replace(
                "</form>",
                (
                    '<input type="hidden" name="token" '
                    f'value="{self.server.token}">'
                    "</form>"
                ),
                1
            )

            self.send_html(content)

        except OSError:
            self.send_error(500, "Setup page unavailable")

    def do_POST(self):
        if not self.valid_host():
            self.send_error(403)
            return

        if self.path != "/connect":
            self.send_error(404)
            return

        origin = self.headers.get("Origin")

        if origin not in (None, "null", SETUP_URL):
            print("Setup rejected: invalid origin", flush=True)
            self.send_error(403, "Invalid request origin")
            return

        content_type = self.headers.get("Content-Type", "")

        if content_type.split(";")[0] != (
            "application/x-www-form-urlencoded"
        ):
            self.send_error(415)
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))

            if not 0 < length <= 4096:
                self.send_error(400)
                return

            body = self.rfile.read(length).decode("utf-8")

            fields = parse_qs(
                body,
                keep_blank_values=True,
                max_num_fields=10
            )

            token = fields.get("token", [""])[0]

            if not secrets.compare_digest(
                token.encode("utf-8"),
                self.server.token.encode("utf-8")
            ):
                print("Setup rejected: expired or invalid token", flush=True)
                self.send_response(303)
                self.send_header("Location", "/")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return

            ssid = fields.get("ssid", [""])[0]
            password = fields.get("password", [""])[0]
            hidden = fields.get("hidden", [""])[0] == "yes"

        except (ValueError, UnicodeError):
            self.send_error(400)
            return

        valid_ssid = (
            1 <= len(ssid.encode("utf-8")) <= 32
            and all(ord(c) >= 32 and ord(c) != 127 for c in ssid)
        )

        valid_password = (
            8 <= len(password) <= 63
            and all(32 <= ord(c) <= 126 for c in password)
        ) or (
            len(password) == 64
            and all(c in "0123456789abcdefABCDEF" for c in password)
        )

        if not valid_ssid or not valid_password:
            self.send_html(
                """
                <h2>Check your Wi-Fi credentials</h2>
                <p>Enter a valid network name and password.</p>
                <p><a href="/">Return to setup</a></p>
                """,
                400
            )
            return

        request = {
            "action": "connect",
            "ssid": ssid,
            "password": password,
            "hidden": hidden
        }

        self.send_html(
            """
            <!DOCTYPE html>
            <html lang="en">
            <head>
                <meta charset="utf-8">
                <meta name="viewport"
                      content="width=device-width, initial-scale=1">
                <title>Connecting to Wi-Fi</title>
                <style>
                    body {
                        background: #f4f6f7;
                        color: #202020;
                        font-family: Arial, sans-serif;
                        padding: 24px;
                    }
                    main {
                        max-width: 420px;
                        margin: 40px auto;
                        padding: 24px;
                        background: white;
                        border-radius: 12px;
                    }
                    h1 {
                        font-family: Georgia, serif;
                        color: #174b75;
                        font-size: 26px;
                    }
                    p {
                        line-height: 1.6;
                    }
                </style>
            </head>
            <body>
                <main>
                    <h1>Connecting to Wi-Fi</h1>
                    <p>Your weather station is attempting
                       to connect to your network.</p>
                    <p>Your phone will disconnect from the
                       setup network. This is normal.</p>
                    <p>Check the weather station display
                       for the result.</p>
                    <p>If the connection fails, reconnect
                       to WeatherStation-Setup and try again.</p>
                </main>
            </body>
            </html>
            """
        )

        time.sleep(3)

        print("Wi-Fi connection requested", flush=True)

        try:
            result = subprocess.run(
                ["sudo", "-n", HELPER],
                input=json.dumps(request),
                capture_output=True,
                text=True,
                timeout=180
            )

            response = json.loads(result.stdout)

            if result.returncode == 0 and response.get("ok"):
                self.server.outcome = "connected"
                print("Wi-Fi connection successful", flush=True)
            else:
                self.server.outcome = "failed"
                print("Wi-Fi connection failed", flush=True)

        except Exception:
            self.server.outcome = "failed"
            print("Wi-Fi helper operation failed", flush=True)

    def log_message(self, format, *args):
        pass


def main(idle_timeout=600, stop_requested=None):
    server = HTTPServer((HOST, PORT), SetupHandler)

    server.token = secrets.token_urlsafe(32)
    server.outcome = None
    server.timeout = 1
    server.last_activity = time.monotonic()

    print(
        f"Wi-Fi setup portal available at {SETUP_URL}",
        flush=True
    )

    try:
        while server.outcome is None:

            if stop_requested and stop_requested():
                return "stopped"

            idle_time = (
                time.monotonic() - server.last_activity
            )

            if idle_time >= idle_timeout:
                print(
                    "Setup portal idle timeout reached",
                    flush=True
                )
                return "idle"

            server.handle_request()

        return server.outcome

    except KeyboardInterrupt:
        return "stopped"

    finally:
        server.server_close()


if __name__ == "__main__":
    main()