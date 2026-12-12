# 獨居長者安全物聯網健康監測系統 — 後端

[English](README.md) | 繁體中文

## 系統概述

本後端負責 MQTT 健康資料接收、SQLite 資料儲存、使用者身分驗證、監控儀表板 API，以及警報通知接收者管理。

## 已實作功能

### M1：後端原型

- Flask HTTP 伺服器
- paho-mqtt MQTT Client
- SQLite 資料庫
- 健康資料（vitals）接收與儲存
- 裝置心跳（heartbeat）處理
- 使用伺服器 UTC 時間記錄 last_seen
- JSON 資料格式驗證
- 裝置 ID 一致性驗證
- 參數化 SQL 查詢
- MQTT 自動重新連線

### M2：安全性與 API 開發

- MQTT 雙向 TLS（mTLS）客戶端設定
- CA 憑證及客戶端憑證載入
- TLS 伺服器身分驗證
- 裝置 ID 格式與長度限制
- MQTT 訊息例外處理
- bcrypt 密碼雜湊與驗證
- Session 使用者身分驗證
- 共用登入驗證裝飾器
- 受身分驗證保護的 Dashboard API
- Telegram 警報通知接收者管理
- Token 保護的 Alert Recipient API
- SQLite 資料庫結構遷移

## 開發環境

- Python 3.12（開發使用版本）
- Mosquitto MQTT Broker
- Flask
- paho-mqtt
- bcrypt
- SQLite（Python 內建）

## 安裝方式

請先進入 backend 資料夾。

### 1. 建立 Python 虛擬環境

```bash
python -m venv .venv
```

### 2. 啟用虛擬環境

Windows PowerShell：

```powershell
.\.venv\Scripts\Activate.ps1
```

Linux / macOS：

```bash
source .venv/bin/activate
```

### 3. 安裝依賴套件

```bash
python -m pip install -r requirements.txt
```

## 系統設定

### 環境變數

| 環境變數 | 預設值 | 說明 |
|---|---|---|
| MQTT_HOST | 127.0.0.1 | MQTT Broker 位址 |
| MQTT_PORT | 8883 | MQTT Broker 連接埠 |
| FLASK_SECRET_KEY | 必須設定 | Session 簽署金鑰 |
| FLASK_COOKIE_SECURE | 1 | 是否要求 HTTPS Cookie |
| ALERT_API_TOKEN | 未設定 | 警報服務驗證 Token |

產生本機開發使用的 Secret Key：

```powershell
$env:FLASK_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
```

僅供本機 HTTP 測試：

```powershell
$env:FLASK_COOKIE_SECURE = "0"
```

產生警報服務 Token：

```powershell
$env:ALERT_API_TOKEN = python -c "import secrets; print(secrets.token_hex(32))"
```

Secret Key 與服務 Token 不得提交至 Git。

### MQTT 雙向 TLS

後端預設使用 Port 8883。

所需憑證檔案：

```text
certs/
├── ca.crt
├── backend.crt
└── backend.key
```

憑證路徑以專案目錄為基準，不受程式執行目錄影響。

後端會驗證 Broker 憑證及主機身分，並提供客戶端憑證進行雙向 TLS 身分驗證。

Port 1883 僅保留供過渡期間的本機開發測試：

```powershell
$env:MQTT_PORT = "1883"
```

TLS 連線失敗時不會自動降級為未加密 MQTT。

私鑰不得提交至 Git。

## 執行方式

完成環境變數設定並啟動 MQTT Broker 後，於 backend 資料夾執行：

```bash
python app.py
```

Flask 本機伺服器位址：

```text
http://127.0.0.1:5000
```

目前的 Flask 開發伺服器僅供本機測試。正式部署必須使用 HTTPS 與適當的存取權限控制。

## MQTT Topic

後端訂閱以下 Topic：

- `elder/+/vitals`
- `elder/+/heartbeat`

### 健康資料格式（Vitals）

```json
{
    "device_id": "device01",
    "timestamp": "2026-12-08T20:00:00+08:00",
    "heart_rate": 80,
    "fall": false,
    "motion": true
}
```

### 心跳訊息格式（Heartbeat）

```json
{
    "device_id": "device01"
}
```

裝置 ID 長度限制為 1 至 32 個字元，僅允許英文字母、數字、底線及連字號。

JSON 中的裝置 ID 必須與 MQTT Topic 一致。

後端會忽略 Retained 訊息。

## SQLite 資料庫

後端啟動時會自動初始化 SQLite 資料庫。

### 資料表

| 資料表 | 說明 |
|---|---|
| devices | 裝置 ID 與最後上線時間 |
| vitals | 裝置健康監測紀錄 |
| users | 使用者帳號與身分驗證資訊 |

### users 資料表

| 欄位 | 型態 | 說明 |
|---|---|---|
| id | INTEGER | 使用者主鍵 |
| username | TEXT | 唯一登入帳號 |
| password_hash | TEXT | bcrypt 密碼雜湊 |
| role | TEXT | 使用者角色 |
| created_at | TEXT | 帳號建立時間（UTC） |
| telegram_chat_id | TEXT | 選填的 Telegram Chat ID |

既有資料庫會自動新增 telegram_chat_id 欄位，不需刪除原有資料庫。

last_seen 與 received_at 均使用伺服器 UTC 時間，而不是裝置自行提供的 timestamp。

使用者密碼以 bcrypt 雜湊值儲存，不儲存明文密碼。

## HTTP API

| HTTP Method | Endpoint | 驗證方式 |
|---|---|---|
| GET | / | 無 |
| GET | /api/health | 無 |
| POST | /api/login | 帳號與密碼 |
| POST | /api/logout | 無；清除 Session |
| GET | /api/me | Session |
| GET | /api/devices | Session |
| GET | /api/devices/{device_id}/vitals | Session |
| GET | /api/alert/recipients | Bearer Token |

### 使用者登入

`POST /api/login`

請求範例：

```json
{
    "username": "test_admin",
    "password": "ExamplePassword"
}
```

驗證成功時回傳 HTTP 200 並建立 Session。

帳號或密碼錯誤時回傳 HTTP 401，無效請求格式回傳 HTTP 400。

Session Cookie 使用 HttpOnly 與 SameSite=Lax，並預設啟用 Secure Cookie。

### Dashboard API

`GET /api/devices`

取得所有裝置及其最後上線時間。

`GET /api/devices/{device_id}/vitals`

取得指定裝置最近 100 筆健康監測紀錄。

沒有健康紀錄時回傳空陣列。

兩個 API 均要求使用者登入，未登入時回傳 HTTP 401。

角色及裝置層級的存取權限將於 M3 實作。

### Alert Recipient API

`GET /api/alert/recipients`

必要的 HTTP Request Header：

```text
Authorization: Bearer <ALERT_API_TOKEN>
```

回應範例：

```json
[
    {
        "id": 1,
        "username": "test_admin",
        "role": "admin",
        "telegram_chat_id": "123456789"
    }
]
```

僅回傳已設定非空白 Telegram Chat ID 的使用者。

回應不包含密碼雜湊值。

| 情境 | HTTP 狀態碼 |
|---|---|
| 正確服務 Token | 200 |
| 缺少或錯誤 Token | 401 |
| 尚未設定服務 Token | 503 |

回應包含 `Cache-Control: no-store`，避免通知接收者資料遭快取。

一般使用者的登入 Session 無法單獨存取此 API。

目前 API 路徑及服務 Token 驗證方式為提議的整合介面，尚待組員確認。接收者權限篩選與 Telegram 帳號所有權驗證尚未實作。

## 資料安全機制

- MQTT 雙向 TLS 客戶端設定
- TLS 憑證及主機名稱驗證
- MQTT Topic 與資料內容一致性驗證
- 裝置 ID 格式限制
- 參數化 SQL 查詢
- MQTT 訊息例外處理
- bcrypt 密碼雜湊（Cost Factor 12）
- 使用環境變數提供 Session 簽署金鑰
- HttpOnly 與 SameSite Cookie
- 預設啟用 Secure Cookie
- Token 驗證保護警報接收者 API
- 使用固定時間比較函式進行 Token 驗證
- 禁止快取警報接收者資料

## 測試結果

### M1 測試

- [x] Flask 伺服器啟動
- [x] MQTT 連線及訂閱
- [x] Vitals 健康資料儲存
- [x] Heartbeat 心跳訊息處理
- [x] 伺服器 last_seen 更新
- [x] 缺少必要欄位時拒絕資料
- [x] 裝置 ID 不一致時拒絕資料
- [x] 無效 JSON 拒絕處理
- [x] 無效心率資料拒絕處理

### M2 測試

| 測試項目 | 通過 | 總數 |
|---|---:|---:|
| 登入及 Session 驗證 | 8 | 8 |
| Dashboard API | 10 | 10 |
| 通知接收者資料庫操作 | 9 | 9 |
| Alert Recipient API | 9 | 9 |
| **合計** | **36** | **36** |

其他驗證項目：

- [x] 後端憑證有效期限檢查
- [x] 憑證與私鑰配對驗證
- [x] CA 憑證簽章驗證
- [x] Python MQTT TLS Client 初始化
- [x] 無效裝置 ID 拒絕測試
- [x] MQTT 例外處理測試
- [x] bcrypt 密碼雜湊及驗證

API 整合測試使用 Flask Test Client 與暫存 SQLite 資料庫於本機完成。

以上結果僅代表已測試功能通過，不代表整個系統已完成安全性驗證。

## 待整合事項

- [ ] Port 8883 MQTT 雙向 TLS 實際連線
- [ ] 警報服務 API 介面確認
- [ ] 異常健康資料判斷模組整合
- [ ] Telegram 實際通知傳送
- [ ] HTTPS 部署及 Cookie 驗證
- [ ] 通知接收者權限及裝置層級篩選

在完成必要存取權限及整合測試之前，不得使用真實健康資料與通知接收者進行測試。

## 後續開發里程碑

### M3：安全功能強化

- 登入失敗鎖定
- RBAC 角色存取控制
- 家屬權限管理
- 裝置層級存取權限
- 存取日誌
- CSRF 防護
- 移除過渡期間的未加密 MQTT 存取

### M4：部署與安全測試

- Ubuntu VM 部署
- 資料庫檔案權限強化
- 系統端對端整合測試
- 安全攻擊模擬及防護驗證
- 測試證據與文件整理

## 版本控制與開發規範

- 使用獨立 Feature Branch 進行開發。
- 透過 Pull Request 進行程式碼審查及合併。
- 不提交私鑰、帳號密碼、服務 Token、SQLite 資料庫及 Python 虛擬環境。
- 正式部署必須使用 TLS 保護的 MQTT 與 HTTPS。