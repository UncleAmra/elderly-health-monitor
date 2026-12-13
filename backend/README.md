# Elderly Health Monitor - Backend

English | [繁體中文](README.zh-TW.md)

## Overview

The backend provides MQTT-based health monitoring, SQLite data storage, user authentication, dashboard APIs, and alert recipient management for the Elderly Health Monitor system.

## Implemented Features

### M1: Backend Prototype

- Flask HTTP server
- MQTT client using paho-mqtt
- SQLite database
- Vitals and heartbeat message processing
- Server-side last_seen tracking in UTC
- JSON payload validation
- Device ID consistency validation
- Parameterized SQL queries
- Automatic MQTT reconnection

### M2: Security and API Development

- MQTT mutual TLS (mTLS) client configuration
- CA certificate and client certificate loading
- TLS server identity verification
- Device ID format and length validation
- MQTT message exception handling
- bcrypt password hashing and verification
- Session-based user authentication
- Shared authentication decorator
- Authenticated dashboard APIs
- Telegram alert recipient management
- Token-protected alert recipient API
- SQLite schema migration

## Requirements

- Python 3.12 (development version)
- Mosquitto MQTT Broker
- Flask
- paho-mqtt
- bcrypt
- SQLite (included with Python)

## Installation

Run the following commands from the `backend` directory.

```bash
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Linux / macOS:

```bash
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

## Configuration

### Environment Variables

| Variable | Default | Description |
|---|---|---|
| MQTT_HOST | 127.0.0.1 | MQTT broker hostname |
| MQTT_PORT | 8883 | MQTT broker port |
| FLASK_SECRET_KEY | Required | Session signing key |
| FLASK_COOKIE_SECURE | 1 | Require HTTPS for session cookies |
| ALERT_API_TOKEN | Not configured | Alert service authentication token |

Generate a secret key for local development:

```powershell
$env:FLASK_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
```

For local HTTP testing only:

```powershell
$env:FLASK_COOKIE_SECURE = "0"
```

Generate an alert service token:

```powershell
$env:ALERT_API_TOKEN = python -c "import secrets; print(secrets.token_hex(32))"
```

Secret keys and service tokens must not be committed to Git.

### MQTT Mutual TLS

The backend uses port 8883 by default.

Required certificate files:

```text
certs/
├── ca.crt
├── backend.crt
└── backend.key
```

Certificate paths are resolved relative to the project directory.

The backend verifies the broker certificate and presents its client certificate for mutual TLS authentication.

Port 1883 remains available for transitional local development only:

```powershell
$env:MQTT_PORT = "1883"
```

There is no automatic fallback from TLS to unencrypted MQTT.

Private keys must never be committed to Git.

## Run

Configure the required environment variables and start the MQTT broker.

From the backend directory:

```bash
python app.py
```

The local Flask server runs at:

```text
http://127.0.0.1:5000
```

The development server is intended for local testing only. Production deployment must use HTTPS and appropriate access controls.

## MQTT Topics

- `elder/+/vitals`
- `elder/+/heartbeat`

### Vitals Payload

```json
{
    "device_id": "device01",
    "timestamp": "2026-12-08T20:00:00+08:00",
    "heart_rate": 80,
    "fall": false,
    "motion": true
}
```

### Heartbeat Payload

```json
{
    "device_id": "device01"
}
```

Device IDs must contain 1–32 characters using letters, digits, underscores, or hyphens.

The device ID in the payload must match the MQTT topic.

Retained messages are ignored.

## Database

The SQLite database is automatically initialized when the backend starts.

### Tables

| Table | Description |
|---|---|
| devices | Device IDs and last_seen timestamps |
| vitals | Device health records |
| users | User accounts and authentication information |

### Users Table

| Column | Type | Description |
|---|---|---|
| id | INTEGER | Primary key |
| username | TEXT | Unique username |
| password_hash | TEXT | bcrypt password hash |
| role | TEXT | User role |
| created_at | TEXT | Account creation time in UTC |
| telegram_chat_id | TEXT | Optional Telegram chat ID |

Existing databases are automatically migrated to include the Telegram chat ID column.

The last_seen and received_at fields use server-side UTC time, not the device-provided timestamp.

Passwords are stored as bcrypt hashes rather than plaintext.

## HTTP API

| Method | Endpoint | Authentication |
|---|---|---|
| GET | / | None |
| GET | /api/health | None |
| POST | /api/login | Username and password |
| POST | /api/logout | None; clears session |
| GET | /api/me | Session |
| GET | /api/devices | Session |
| GET | /api/devices/{device_id}/vitals | Session |
| GET | /api/alert/recipients | Bearer token |

### Login

`POST /api/login`

Request body:

```json
{
    "username": "test_admin",
    "password": "ExamplePassword"
}
```

Successful authentication returns HTTP 200 and establishes a session.

Invalid credentials return HTTP 401. Invalid request formats return HTTP 400.

Session cookies use HttpOnly and SameSite=Lax. Secure cookies are enabled by default.

### Dashboard APIs

`GET /api/devices`

Returns the device list and last_seen timestamps.

`GET /api/devices/{device_id}/vitals`

Returns up to 100 recent health records for the specified device.

A device without records returns an empty array.

Both endpoints reject unauthenticated requests with HTTP 401.

Role-specific and device-level authorization will be implemented in M3.

### Alert Recipient API

`GET /api/alert/recipients`

Required request header:

```text
Authorization: Bearer <ALERT_API_TOKEN>
```

Example response:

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

Only users with non-empty Telegram chat IDs are returned.

Password hashes are excluded from the response.

| Condition | HTTP Status |
|---|---|
| Valid service token | 200 |
| Missing or invalid token | 401 |
| Service token not configured | 503 |

Responses include `Cache-Control: no-store`.

A user session alone does not grant access to this endpoint.

The endpoint and service token scheme are proposed integration interfaces pending team confirmation. Recipient filtering and Telegram account ownership verification are not yet implemented.

## Security Measures

- MQTT mutual TLS client configuration
- TLS certificate and hostname verification
- MQTT topic and payload consistency validation
- Device ID format validation
- Parameterized SQL queries
- MQTT message exception handling
- bcrypt password hashing with cost factor 12
- Session signing using an environment-provided secret key
- HttpOnly and SameSite session cookies
- Secure cookies enabled by default
- Token-based alert API authentication
- Constant-time token comparison
- Alert recipient response cache prevention

## Test Results

### M1

- [x] Flask server startup
- [x] MQTT connection and subscription
- [x] Vitals storage
- [x] Heartbeat processing
- [x] Server-side last_seen update
- [x] Missing field rejection
- [x] Device ID mismatch rejection
- [x] Invalid JSON rejection
- [x] Invalid heart rate rejection

### M2

| Test Group | Passed | Total |
|---|---:|---:|
| Login and session authentication | 8 | 8 |
| Dashboard APIs | 10 | 10 |
| Alert recipient database operations | 9 | 9 |
| Alert recipient API | 9 | 9 |
| **Total** | **36** | **36** |

Additional checks:

- [x] Backend certificate validity inspection
- [x] Certificate and private key matching
- [x] CA certificate chain verification
- [x] Python MQTT TLS client initialization
- [x] Invalid device ID rejection
- [x] MQTT exception handling test
- [x] bcrypt password hashing and verification

API integration tests were performed locally using Flask Test Client and temporary SQLite databases.

The test results demonstrate the tested local functionality and do not constitute a complete system security assessment.

## Pending Integration

- End-to-end MQTT mutual TLS connection on port 8883
- Alert service API interface confirmation
- Abnormal reading detection integration
- Telegram notification delivery
- HTTPS deployment and cookie verification
- Recipient authorization and device-specific filtering

Real health data and notification recipients must not be used until the required access controls and integration tests are completed.

## Upcoming Milestones

### M3: Security Enhancements

- Login failure lockout
- Role-based access control (RBAC)
- Family permission management
- Device-level access control
- Access logging
- CSRF protection
- Removal of transitional unencrypted MQTT access

### M4: Deployment and Security Testing

- Ubuntu VM deployment
- Database file permission hardening
- End-to-end system testing
- Security attack simulation and validation
- Test evidence and documentation

## Development Guidelines

- Develop features in dedicated feature branches.
- Submit changes through reviewed pull requests.
- Never commit private keys, credentials, service tokens, databases, or Python virtual environments.
- Use TLS-protected MQTT and HTTPS for production deployment.