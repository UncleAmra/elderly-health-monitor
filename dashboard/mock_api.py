"""Development-only server: serves the dashboard with FAKE data.

Use this to work on the web page before the real backend API exists.
    pip install flask
    python dashboard/mock_api.py      -> open http://127.0.0.1:8000
Never deploy this; the real API comes from backend/app.py.
"""
import random
from datetime import datetime, timedelta
from pathlib import Path

from flask import Flask, jsonify, send_from_directory

STATIC = Path(__file__).parent / "static"
app = Flask(__name__)


def iso(dt):
    return dt.astimezone().isoformat(timespec="seconds")


@app.route("/")
def index():
    return send_from_directory(STATIC, "index.html")


@app.route("/<path:name>")
def static_file(name):
    return send_from_directory(STATIC, name)


@app.route("/api/devices")
def devices():
    now = datetime.now()
    return jsonify([
        {"device_id": "dev01", "last_seen": iso(now - timedelta(seconds=3))},
        {"device_id": "dev02", "last_seen": iso(now - timedelta(minutes=5))},  # offline
    ])


@app.route("/api/devices/<device_id>/vitals")
def vitals(device_id):
    now = datetime.now()
    return jsonify([
        {"device_id": device_id, "received_at": iso(now - timedelta(seconds=3 * i)),
         "heart_rate": random.choice([72, 80, 135]) if i % 7 == 0 else random.randint(65, 90),
         "fall": i == 4, "motion": i != 4}
        for i in range(20)
    ])


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000)
