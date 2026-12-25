"""Check that a freshly started app works: sign in and look for alerts.

Usage:  python3 .github/smoke_test.py http://127.0.0.1:8080
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request


def call(url, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body else None
    with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=10) as reply:
        return json.load(reply)


base = sys.argv[1]
login = {"username": "viewer", "password": os.getenv("DEMO_PASSWORD", "brother-eye-demo")}
for _ in range(30):
    try:
        token = call(f"{base}/api/login", login)["token"]
        break
    except (urllib.error.URLError, ConnectionError):
        time.sleep(1)
else:
    sys.exit("The app did not start.")

alerts = call(f"{base}/api/objects/Alert?sort=score&descending=true", token=token)
kinds = {alert["alert_type"] for alert in alerts}
print(f"{len(alerts)} alerts: {sorted(kinds)}")
if kinds != {"gps_spoofing", "jamming", "command_attack"}:
    sys.exit("Expected alerts of all three types.")
graph = call(f"{base}/api/graph", token=token)
print(f"Graph: {len(graph['nodes'])} objects, {len(graph['edges'])} links")
