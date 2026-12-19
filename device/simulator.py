import argparse
import json
import random
import ssl
import sys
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
    # 我們的 CA 建立時沒加 keyUsage，Python 3.13 嚴格模式會拒絕；
    # 仍會驗證 CA 簽章、效期與主機名稱。正式環境應重建 CA 並加上 keyUsage。
    ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
    ctx.load_cert_chain(certfile=str(cert), keyfile=str(key))
    return ctx


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        print(f"連線被拒絕：{reason_code}")
    else:
        print("已連線到 broker")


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

    vitals_topic = f"elder/{args.device}/vitals"
    heartbeat_topic = f"elder/{args.device}/heartbeat"
    print(f"[{args.device}] mode={args.mode} – press Ctrl+C to stop")

    step = 0
    last_heartbeat = 0
    try:
        while True:
            if args.mode != "silent":
                data = make_reading(args.device, args.mode, step)
                client.publish(vitals_topic, json.dumps(data))
                print("vitals   ", data)
                if time.time() - last_heartbeat >= HEARTBEAT_EVERY:
                    beat = {"device_id": args.device, "timestamp": now()}
                    client.publish(heartbeat_topic, json.dumps(beat))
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
