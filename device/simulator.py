import argparse
import json
import random
import ssl
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import paho.mqtt.client as mqtt

BROKER = "localhost"          # 要和 broker 憑證 SAN 裡的名稱一致
DEFAULT_PORT = 8883           # TLS + 雙向認證
HEARTBEAT_EVERY = 10          # seconds
CERT_DIR = Path(__file__).resolve().parents[1] / "certs"


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def make_reading(device_id, mode, step):
    heart_rate = random.randint(65, 90)
    fall = False
    motion = True
    if mode == "high_hr":
        heart_rate = random.randint(125, 150)
    elif mode == "fall":
        fall = (step == 0)
        motion = False
    return {"device_id": device_id, "timestamp": now(),
            "heart_rate": heart_rate, "fall": fall, "motion": motion}


def make_tls_context(cert, key):
    """建立 TLS 設定：驗證 broker 是我們 CA 簽的，並出示裝置自己的憑證。"""
    ca = CERT_DIR / "ca.crt"
    for f in (ca, cert, key):
        if not Path(f).is_file():
            sys.exit(f"找不到檔案：{f}")
    ctx = ssl.create_default_context(cafile=str(ca))   # 會檢查 broker 憑證與主機名稱
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(certfile=str(cert), keyfile=str(key))
    return ctx


CONNECT_TIMEOUT = 10        # 秒：等 broker 回 CONNACK 的時間
connected = threading.Event()


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        print(f"連線被拒絕：{reason_code}")
    else:
        print("已連線到 broker")
        connected.set()


def on_disconnect(client, userdata, flags, reason_code, properties):
    connected.clear()
    print(f"與 broker 斷線：{reason_code}")


def publish(client, topic, data):
    """只有確定已連線才送；並檢查 publish() 的結果，避免資料默默遺失。"""
    if not connected.is_set():
        print("⚠️  尚未連線，這筆沒有送出")
        return False
    info = client.publish(topic, json.dumps(data))
    if info.rc != mqtt.MQTT_ERR_SUCCESS:
        print(f"⚠️  發送失敗：{mqtt.error_string(info.rc)}")
        return False
    return True


def main():
    parser = argparse.ArgumentParser(description="Wearable device simulator")
    parser.add_argument("--device", default="dev01")
    parser.add_argument("--mode", choices=["normal", "high_hr", "fall", "silent"], default="normal")
    parser.add_argument("--interval", type=int, default=3)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help="8883 = TLS（預設）；1883 = 未加密，只供過渡測試")
    parser.add_argument("--cert", help="裝置憑證（預設 certs/<device>.crt）")
    parser.add_argument("--key", help="裝置私鑰（預設 certs/<device>.key）")
    args = parser.parse_args()

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=args.device)
    client.on_connect = on_connect
    client.on_disconnect = on_disconnect

    if args.port == 1883:
        print("⚠️  使用 1883：未加密、無憑證，只供過渡測試")
    else:
        cert = args.cert or CERT_DIR / f"{args.device}.crt"
        key = args.key or CERT_DIR / f"{args.device}.key"
        client.tls_set_context(make_tls_context(cert, key))
        print(f"TLS 連線：{BROKER}:{args.port}，憑證 {Path(cert).name}")

    try:
        client.connect(BROKER, args.port)
    except (ssl.SSLError, OSError) as e:
        sys.exit(f"無法連線（TLS 或網路錯誤）：{type(e).__name__}: {e}")
    client.loop_start()

    # 等 broker 回 CONNACK 才開始送資料（connect() 只送出 CONNECT，不代表已被接受）
    if not connected.wait(CONNECT_TIMEOUT):
        client.loop_stop()
        sys.exit(f"{CONNECT_TIMEOUT} 秒內沒有完成連線：憑證可能已被撤銷，或 broker 拒絕連線")

    vitals_topic = f"elder/{args.device}/vitals"
    heartbeat_topic = f"elder/{args.device}/heartbeat"
    print(f"[{args.device}] mode={args.mode} – press Ctrl+C to stop")

    step = 0
    last_heartbeat = 0
    try:
        while True:
            if args.mode != "silent":
                data = make_reading(args.device, args.mode, step)
                if publish(client, vitals_topic, data):
                    print("vitals   ", data)
                if time.time() - last_heartbeat >= HEARTBEAT_EVERY:
                    beat = {"device_id": args.device, "timestamp": now()}
                    if publish(client, heartbeat_topic, beat):
                        print("heartbeat", beat)
                    last_heartbeat = time.time()
            step += 1
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("stopped")
    finally:
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
