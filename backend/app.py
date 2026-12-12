import os

from flask import Flask, jsonify, request, session

from database import init_db, get_user_by_username
from mqtt_client import start_mqtt, stop_mqtt
from auth import verify_password
app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.getenv("FLASK_SECRET_KEY"),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("FLASK_COOKIE_SECURE", "1") == "1"
)

if not app.config["SECRET_KEY"]:
    raise RuntimeError("FLASK_SECRET_KEY is required.")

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

    if user is None or not verify_password(password, user["password_hash"]):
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
def current_user():
    if "user_id" not in session:
        return jsonify({"error": "Unauthorized."}), 401

    user = get_user_by_username(session["username"])

    if user is None or user["id"] != session["user_id"]:
        session.clear()
        return jsonify({"error": "Unauthorized."}), 401

    return jsonify({
        "id": user["id"],
        "username": user["username"],
        "role": user["role"]
    }), 200
    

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
