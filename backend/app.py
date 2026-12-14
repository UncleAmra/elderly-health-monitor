import os
from functools import wraps
from flask import Flask, jsonify, request, session, g
from database import init_db, get_user_by_username, get_devices, get_vitals, get_alert_recipients
from mqtt_client import start_mqtt, stop_mqtt
from auth import verify_password
import hmac
from datetime import datetime, timezone
from database import record_failed_login, reset_failed_login
app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.getenv("FLASK_SECRET_KEY"),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("FLASK_COOKIE_SECURE", "1") == "1"
)

if not app.config["SECRET_KEY"]:
    raise RuntimeError("FLASK_SECRET_KEY is required.")

def login_required(func):
    """確認使用者已登入。"""
    @wraps(func)
    def wrapper(*args, **kwargs):
        user_id = session.get("user_id")
        username = session.get("username")

        if user_id is None or username is None:
            return jsonify({"error": "Unauthorized."}), 401

        user = get_user_by_username(username)

        if user is None or user["id"] != user_id:
            session.clear()
            return jsonify({"error": "Unauthorized."}), 401

        g.current_user = {
            "id": user["id"],
            "username": user["username"],
            "role": user["role"]
        }

        return func(*args, **kwargs)

    return wrapper

@app.route("/", methods=["GET"])

def index():
    return jsonify({
        "service": "Elderly Health Monitor",
        "status": "running"
    })


@app.route("/api/health", methods=["GET"])


def health_check():
    return jsonify({
        "status": "ok"
    }), 200


# -------------------- Login --------------------

@app.route("/api/login", methods=["POST"])

def login():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request."}), 400

    username = data.get("username")
    password = data.get("password")

    if not isinstance(username, str) or not isinstance(password, str):
        return jsonify({"error": "Invalid credentials."}), 400

    if not username or not 1 <= len(password.encode("utf-8")) <= 72:
        return jsonify({"error": "Invalid credentials."}), 400

    user = get_user_by_username(username)

    if user is None:
        return jsonify({"error": "Invalid username or password."}), 401

    if user["locked_until"]:
        locked_until = datetime.fromisoformat(user["locked_until"])

        if locked_until > datetime.now(timezone.utc):
            return jsonify({"error": "Invalid username or password."}), 401

    if not verify_password(password, user["password_hash"]):
        record_failed_login(user["id"])

        return jsonify({"error": "Invalid username or password."}), 401

    if not reset_failed_login(user["id"]):
        return jsonify({"error": "Invalid username or password."}), 401

    session.clear()
    session["user_id"] = user["id"]
    session["username"] = user["username"]

    return jsonify({
        "message": "Login successful.",
        "user": {
            "id": user["id"],
            "username": user["username"],
            "role": user["role"]
        }
    }), 200

@app.route("/api/logout", methods=["POST"])

def logout():
    session.clear()

    return jsonify({
        "message": "Logout successful."
    }), 200


@app.route("/api/me", methods=["GET"])
@login_required
def current_user():
    return jsonify(g.current_user), 200

@app.route("/api/devices", methods=["GET"])
@login_required
def devices():
    return jsonify(get_devices()), 200

@app.route("/api/devices/<device_id>/vitals", methods=["GET"])
@login_required
def device_vitals(device_id):
    return jsonify(get_vitals(device_id)), 200

@app.route("/api/alert/recipients", methods=["GET"])

def alert_recipients():
    expected_token = os.getenv("ALERT_API_TOKEN")

    if not expected_token:
        return jsonify({"error": "Service unavailable."}), 503

    authorization = request.headers.get("Authorization", "")
    expected = f"Bearer {expected_token}"

    if not hmac.compare_digest(
        authorization.encode("utf-8"),
        expected.encode("utf-8")
    ):
        return jsonify({"error": "Unauthorized."}), 401

    response = jsonify(get_alert_recipients())
    response.headers["Cache-Control"] = "no-store"

    return response, 200

if __name__ == "__main__":

    # 初始化 SQLite
    init_db()

    # 啟動 MQTT 背景執行緒
    mqtt_client = start_mqtt()

    try:
        # 啟動 Flask
        app.run(
            host="127.0.0.1",
            port=5000,
            debug=False
        )

    finally:
        # 結束程式時關閉 MQTT
        stop_mqtt(mqtt_client)
