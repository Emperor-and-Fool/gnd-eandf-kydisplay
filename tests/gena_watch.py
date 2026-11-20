#!/usr/bin/env python3
"""Subscribe to a DLNA renderer's AVTransport events and print them.

Usage:
    python3 gena_watch.py http://192.168.2.60:1212/

Prints every NOTIFY the renderer sends while a cast is active, so you can
see what it reports about transport state, duration, position.

Ctrl-C to stop.
"""
import http.client
import http.server
import socket
import sys
import threading
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

if len(sys.argv) < 2:
    print("Usage: gena_watch.py <TV_description_URL>")
    sys.exit(1)

TV_LOCATION = sys.argv[1]
CALLBACK_PORT = 7237

# Find the LAN IP the TV can reach us on.
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.connect(("8.8.8.8", 80))
LOCAL_IP = "192.168.2.20" 
sock.close()

# Fetch the device description, find AVTransport eventSubURL.
desc = urllib.request.urlopen(TV_LOCATION, timeout=5).read().decode()
root = ET.fromstring(desc)
NS = "{urn:schemas-upnp-org:device-1-0}"
event_sub_url = None
for svc in root.iter(f"{NS}service"):
    if svc.findtext(f"{NS}serviceType", "") == "urn:schemas-upnp-org:service:AVTransport:1":
        event_sub_url = svc.findtext(f"{NS}eventSubURL", "")
        break
if not event_sub_url:
    sys.exit("No AVTransport eventSubURL in device description")
event_sub_url = urllib.parse.urljoin(TV_LOCATION, event_sub_url)
print(f"TV event URL: {event_sub_url}")
print(f"Our callback: http://{LOCAL_IP}:{CALLBACK_PORT}/events")

# Local HTTP server to receive NOTIFY callbacks.
class Handler(http.server.BaseHTTPRequestHandler):
    def do_NOTIFY(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode(errors="replace")
        print("\n=== NOTIFY ===")
        print(body)
        print("==============\n")
        self.send_response(200)
        self.end_headers()
    def log_message(self, *args):
        pass

server = http.server.HTTPServer(("0.0.0.0", CALLBACK_PORT), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()

# Send SUBSCRIBE to the TV.
parsed = urllib.parse.urlsplit(event_sub_url)
conn = http.client.HTTPConnection(parsed.hostname, parsed.port, timeout=5)
conn.request("SUBSCRIBE", parsed.path, headers={
    "HOST": f"{parsed.hostname}:{parsed.port}",
    "CALLBACK": f"<http://{LOCAL_IP}:{CALLBACK_PORT}/events>",
    "NT": "upnp:event",
    "TIMEOUT": "Second-1800",
})
resp = conn.getresponse()
print(f"SUBSCRIBE response: {resp.status} {resp.reason}")
print(f"SID: {resp.getheader('SID')}")
print(f"TIMEOUT: {resp.getheader('TIMEOUT')}")

if resp.status != 200:
    sys.exit(f"Subscription refused: HTTP {resp.status}")

print("\nWaiting for events (Ctrl-C to stop)...\n")
try:
    threading.Event().wait()
except KeyboardInterrupt:
    print("Done.")
