import network
import socket
import machine
import json
import time

# ── WiFi credentials (loaded from config.py) ─────────────────
from config import SSID, PASSWORD

# ── Valid GPIO pins on the Pico W ─────────────────────────────
# GP0-GP22 and GP26-GP28 are usable; GP23-GP25 are internal.
VALID_GPIOS = set(range(0, 23)) | {26, 27, 28}

# ── Connect to WiFi ──────────────────────────────────────────
def connect_wifi():
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    wlan.connect(SSID, PASSWORD)

    print("Connecting to WiFi", end="")
    timeout = 20
    while not wlan.isconnected() and timeout > 0:
        print(".", end="")
        time.sleep(1)
        timeout -= 1

    if wlan.isconnected():
        ip = wlan.ifconfig()[0]
        print(f"\nConnected!  IP: {ip}")
        return ip
    else:
        print("\nFailed to connect to WiFi.")
        return None

# ── Parse an incoming HTTP request ────────────────────────────
def parse_request(raw):
    try:
        line = raw.split(b"\r\n")[0].decode()
        parts = line.split(" ")
        method = parts[0]
        path = parts[1]
        return method, path
    except Exception:
        return None, None

# ── Send an HTTP response ─────────────────────────────────────
def send_response(client, status, body_dict):
    body = json.dumps(body_dict)
    client.send(f"HTTP/1.1 {status}\r\n")
    client.send("Content-Type: application/json\r\n")
    client.send(f"Content-Length: {len(body)}\r\n")
    client.send("Connection: close\r\n\r\n")
    client.send(body)

# ── Handle PUT /gpio/{pin}/{value} ────────────────────────────
def handle_gpio(pin_str, value_str):
    try:
        pin_num = int(pin_str)
        value = int(value_str)
    except ValueError:
        return 400, {"error": "pin and value must be integers"}

    if pin_num not in VALID_GPIOS:
        return 400, {"error": f"GPIO {pin_num} is not a valid user pin (0-22, 26-28)"}

    if value not in (0, 1):
        return 400, {"error": "value must be 0 or 1"}

    pin = machine.Pin(pin_num, machine.Pin.OUT)
    pin.value(value)
    return 200, {"gpio": pin_num, "value": value}

# ── Main server loop ──────────────────────────────────────────
def start_server(ip):
    addr = socket.getaddrinfo(ip, 80)[0][-1]
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(addr)
    s.listen(5)
    print(f"Listening on http://{ip}")

    while True:
        client, remote = s.accept()
        try:
            raw = client.recv(1024)
            method, path = parse_request(raw)

            if method is None:
                send_response(client, "400 Bad Request", {"error": "bad request"})
                continue

            # PUT /gpio/{pin}/{value}
            segments = [s for s in path.strip("/").split("/") if s]

            if method == "PUT" and len(segments) == 3 and segments[0].lower() == "gpio":
                status_code, body = handle_gpio(segments[1], segments[2])
                status = f"{status_code} OK" if status_code == 200 else f"{status_code} Bad Request"
                send_response(client, status, body)

            # GET / → simple health check
            elif method == "GET" and (path == "/" or path == ""):
                send_response(client, "200 OK", {"status": "ok", "ip": ip})

            else:
                send_response(client, "404 Not Found", {"error": f"{method} {path} not found"})

        except Exception as e:
            print(f"Error: {e}")
        finally:
            client.close()

# ── Entry point ───────────────────────────────────────────────
ip = connect_wifi()
if ip:
    start_server(ip)
else:
    print("No WiFi — halting.")
