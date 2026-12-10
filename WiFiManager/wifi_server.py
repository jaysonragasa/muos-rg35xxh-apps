#!/usr/bin/env python3
"""
Wi-Fi Manager HTTP Server & REST API for muOS
Hosts the web interface and REST API on port 8092.
"""

import os
import sys
import json
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
from wifi_manager import WiFiManager

PORT = 8092
HTML_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")

manager = WiFiManager()

class WiFiHTTPHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Keep server output clean
        pass

    def send_json(self, data, code=200):
        body = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path in ("/", "/index.html"):
            try:
                with open(HTML_PATH, "rb") as f:
                    content = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
            except Exception as e:
                self.send_error(500, f"Error reading index.html: {e}")

        elif path == "/api/status":
            self.send_json(manager.get_status())

        elif path == "/api/scan":
            nets = manager.scan(force_refresh=True)
            self.send_json(nets)

        elif path == "/api/profiles":
            self.send_json(manager.get_profiles())

        else:
            self.send_error(404, "Endpoint Not Found")

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        content_len = int(self.headers.get("Content-Length", 0))
        post_data = self.rfile.read(content_len).decode("utf-8") if content_len > 0 else "{}"
        try:
            payload = json.loads(post_data)
        except Exception:
            payload = {}

        if path == "/api/connect":
            ssid = payload.get("ssid")
            password = payload.get("password")
            save = payload.get("save", True)
            res = manager.connect(ssid, password, auto_save=save)
            self.send_json(res)

        elif path == "/api/disconnect":
            res = manager.disconnect()
            self.send_json(res)

        elif path == "/api/profiles/delete":
            ssid = payload.get("ssid")
            ok = manager.delete_profile(ssid)
            self.send_json({"success": ok})

        elif path == "/api/profiles/save":
            ssid = payload.get("ssid")
            password = payload.get("password")
            sec = payload.get("security", "WPA2/WPA3")
            ok = manager.save_profile(ssid, password, security=sec)
            self.send_json({"success": ok})

        else:
            self.send_error(404, "Endpoint Not Found")

def run():
    server_address = ("0.0.0.0", PORT)
    httpd = HTTPServer(server_address, WiFiHTTPHandler)
    print(f"[WiFi Server] Started on http://0.0.0.0:{PORT} (Web UI & REST API)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()

if __name__ == "__main__":
    run()
