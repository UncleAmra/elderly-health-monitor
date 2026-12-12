# kernel – Linux 核心模組（Netfilter 連線速率限制）

`mqtt_synlimit` hooks Netfilter (`NF_INET_LOCAL_IN`) and counts TCP SYN packets
(new connection attempts) to the broker's TLS port **8883**, per source IP.
If one IP sends more than `max_syn` SYNs within `window_ms`, the extra SYNs are
dropped and one line per window is written to `dmesg`.

每個來源 IP 在 `window_ms` 內最多 `max_syn` 個新連線（SYN）；超過的直接在核心丟棄並記錄到 dmesg，
避免大量 TLS 握手拖垮 Mosquitto。

| 參數 | 預設 | 說明 |
|---|---|---|
| `port` | 8883 | 要保護的 TCP port |
| `max_syn` | 10 | 每個來源 IP 每個時間窗允許的 SYN 數 |
| `window_ms` | 1000 | 時間窗長度（毫秒） |

## 1. 準備（Ubuntu VM，只做一次）

```bash
sudo apt update
sudo apt install -y build-essential linux-headers-$(uname -r) python3
```

**載入任何模組前先建 VM 快照。**

## 2. M1 檢查：hello 模組

```bash
cd kernel/hello
make
sudo insmod hello.ko
sudo dmesg | tail -3        # 應看到 hello: module loaded
sudo rmmod hello
```

## 3. 編譯與載入 mqtt_synlimit

```bash
cd kernel
make
sudo insmod mqtt_synlimit.ko                 # 預設值
# 或自訂：sudo insmod mqtt_synlimit.ko max_syn=5 window_ms=1000
sudo dmesg | grep mqtt_synlimit              # loaded, port=8883 ...
lsmod | grep mqtt_synlimit
sudo rmmod mqtt_synlimit                     # 卸載時會印出總共看到/丟掉幾個 SYN
```

## 4. 測試

需要有程式在聽 8883：真的 Mosquitto，或另開一個終端機跑測試用 listener
（不要用 `python3 -m http.server`，它的佇列只有 5，同時 50 個連線會自己失敗）：

```bash
python3 tests/syn_burst.py --serve --port 8883
```

```bash
# 未載入模組：50 個同時連線全部成功
python3 tests/syn_burst.py --host 127.0.0.1 --port 8883 --count 50

# 載入模組後：同一秒內約 10 個成功，其餘 40 個被丟棄
sudo insmod kernel/mqtt_synlimit.ko
python3 tests/syn_burst.py --host 127.0.0.1 --port 8883 --count 50
sudo dmesg | grep mqtt_synlimit
# mqtt_synlimit: DROP SYN from 127.0.0.1 to port 8883 (more than 10 SYN in 1000 ms)

# 正常裝置不受影響：模擬器一般只連一次
```

截圖：`syn_burst.py` 前後對照＋`dmesg` 的 DROP 行 → 放到 `docs/`。

## 設計說明（報告用）

- **Hook 點**：`NF_INET_LOCAL_IN`、`NF_IP_PRI_FIRST` → 封包送進 TCP 協定堆疊之前就處理，Mosquitto 完全看不到被丟的連線。
- **只看 SYN（SYN=1、ACK=0）**：已建立連線的正常資料不受影響。
- **固定大小雜湊表（256 格）**：攻擊者偽造再多來源 IP，記憶體用量也不會增加。
- **dmesg 限流**：每個來源每個時間窗只記一行，避免攻擊順便灌爆 log。
- **限制**：只處理 IPv4；雜湊碰撞時兩個 IP 會共用一格（demo 規模可接受）。
