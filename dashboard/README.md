# dashboard – 網頁儀表板（HTTPS、登入、角色存取控制）

負責：Eddie。網頁只透過後端 API 取資料，權限檢查在後端做。

## 目前（M2 基本頁面）

- `static/index.html`、`app.js`、`style.css`：裝置列表（最後一筆資料時間 last_seen、超過 30 秒顯示「離線」）＋點選裝置看最近紀錄，每 5 秒更新。
- `mock_api.py`：**只供開發**的假資料伺服器，後端 API 完成前用來測頁面。

```bash
pip install flask
python dashboard/mock_api.py     # 開 http://127.0.0.1:8000
```

## 需要後端提供的 API（@冠成）

| Method | Path | 回傳 |
|---|---|---|
| GET | `/api/devices` | `[{"device_id": "dev01", "last_seen": "<ISO 時間>"}]` |
| GET | `/api/devices/<device_id>/vitals` | `[{"received_at", "heart_rate", "fall", "motion", ...}]`（新→舊） |

`backend/database.py` 已有 `get_devices()`、`get_vitals()`，只需加兩個 route。未登入時回 401，頁面會導向 `/login`。

## 之後（M3–M4）

- HTTPS：在自己電腦產生 key＋CSR（CN = 網站主機名稱），只傳 CSR 給玉璿簽；用 nginx 在 VM 上提供 HTTPS 並轉送 `/api` 到 Flask。
- 登入頁面（配合後端登入＋鎖定）。
