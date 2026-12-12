"""Connection-burst test for the mqtt_synlimit kernel module.

Opens many TCP connections to the broker port as fast as possible and
counts how many succeed vs. time out. Run it against OUR OWN VM only.

    python3 tests/syn_burst.py --host 127.0.0.1 --port 8883 --count 50

Expected:
  module NOT loaded -> all connections succeed
  module loaded     -> about max_syn succeed, the rest time out,
                       and `sudo dmesg | grep mqtt_synlimit` shows a DROP line
"""
import argparse
import socket
import time


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8883)
    p.add_argument("--count", type=int, default=50)
    p.add_argument("--timeout", type=float, default=0.5)
    a = p.parse_args()

    ok = failed = 0
    start = time.time()
    for _ in range(a.count):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(a.timeout)
        try:
            s.connect((a.host, a.port))
            ok += 1
        except OSError:
            failed += 1
        finally:
            s.close()
    print(f"{a.count} attempts in {time.time() - start:.2f}s: "
          f"{ok} connected, {failed} blocked/timed out")


if __name__ == "__main__":
    main()
