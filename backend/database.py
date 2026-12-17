import sqlite3
from pathlib import Path
from datetime import datetime, timezone, timedelta
import secrets
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "health_monitor.db"
MAX_LOGIN_ATTEMPTS = 5
LOCKOUT_MINUTES = 15
SESSION_DURATION_MINUTES = 30

def get_db():
    """建立 SQLite 資料庫連線。"""
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """初始化資料庫及資料表。"""
    conn = get_db()

    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS devices (
                device_id TEXT PRIMARY KEY,
                last_seen TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS vitals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                device_id TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                heart_rate INTEGER NOT NULL,
                fall INTEGER NOT NULL CHECK (fall IN (0, 1)),
                motion INTEGER NOT NULL CHECK (motion IN (0, 1)),
                received_at TEXT NOT NULL,
                FOREIGN KEY (device_id)
                    REFERENCES devices(device_id)
            );

            CREATE INDEX IF NOT EXISTS idx_vitals_device_time
            ON vitals(device_id, received_at);
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            -- ==================== Sessions Table ====================

            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (user_id)
                    REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_sessions_user_id
            ON sessions(user_id);
        """)
        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(users)")
        }

        if "telegram_chat_id" not in columns:
            conn.execute("""
                ALTER TABLE users
                ADD COLUMN telegram_chat_id TEXT
            """)
            
        if "failed_attempts" not in columns:
            conn.execute("""
                ALTER TABLE users
                ADD COLUMN failed_attempts INTEGER NOT NULL DEFAULT 0
                CHECK (failed_attempts >= 0)
            """)

        if "locked_until" not in columns:
            conn.execute("""
                ALTER TABLE users
                ADD COLUMN locked_until TEXT
            """)
        conn.commit()
        print("[Database] Initialized successfully.")

    finally:
        conn.close()


def get_server_time():
    """取得伺服器目前的 UTC 時間。"""
    return datetime.now(timezone.utc).isoformat()


def update_device(conn, device_id, received_at):
    """登記裝置或更新最後收到訊息的時間。"""
    conn.execute("""
        INSERT INTO devices (device_id, last_seen)
        VALUES (?, ?)
        ON CONFLICT(device_id)
        DO UPDATE SET last_seen = excluded.last_seen
    """, (device_id, received_at))


def save_vitals(device_id, data, received_at):
    """儲存健康資料並更新 last_seen。"""
    conn = get_db()

    try:
        with conn:
            update_device(conn, device_id, received_at)

            conn.execute("""
                INSERT INTO vitals (
                    device_id,
                    timestamp,
                    heart_rate,
                    fall,
                    motion,
                    received_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                device_id,
                data["timestamp"],
                data["heart_rate"],
                int(data["fall"]),
                int(data["motion"]),
                received_at
            ))

        print(f"[Database] Vitals saved: {device_id}")

    finally:
        conn.close()


def save_heartbeat(device_id, received_at):
    """收到 heartbeat 時更新 last_seen。"""
    conn = get_db()

    try:
        with conn:
            update_device(conn, device_id, received_at)

        print(f"[Database] Heartbeat saved: {device_id}")

    finally:
        conn.close()


def get_devices():
    """取得所有裝置資料。"""
    conn = get_db()

    try:
        rows = conn.execute("""
            SELECT device_id, last_seen
            FROM devices
            ORDER BY device_id
        """).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


def get_vitals(device_id):
    """取得指定裝置最近 100 筆健康紀錄。"""
    conn = get_db()

    try:
        rows = conn.execute("""
            SELECT *
            FROM vitals
            WHERE device_id = ?
            ORDER BY received_at DESC, id DESC
            LIMIT 100
        """, (device_id,)).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()

def create_user(username, password_hash, role):
    """建立使用者帳號。"""
    conn = get_db()

    try:
        with conn:
            cursor = conn.execute("""
                INSERT INTO users (
                    username,
                    password_hash,
                    role,
                    created_at
                )
                VALUES (?, ?, ?, ?)
            """, (
                username,
                password_hash,
                role,
                get_server_time()
            ))

            return cursor.lastrowid

    finally:
        conn.close()


def get_user_by_username(username):
    """根據帳號查詢使用者。"""
    conn = get_db()

    try:
        row = conn.execute("""
            SELECT id, username, password_hash, role,
                failed_attempts, locked_until
            FROM users
            WHERE username = ?
        """, (username,)).fetchone()

        return dict(row) if row else None

    finally:
        conn.close()
        
def get_alert_recipients():
    """取得已設定 Telegram Chat ID 的通知接收者。"""
    conn = get_db()

    try:
        rows = conn.execute("""
            SELECT id, username, role, telegram_chat_id
            FROM users
            WHERE telegram_chat_id IS NOT NULL
              AND TRIM(telegram_chat_id) != ''
            ORDER BY id
        """).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()

def set_telegram_chat_id(user_id, chat_id):
    """設定或解除使用者的 Telegram Chat ID。"""
    conn = get_db()

    try:
        with conn:
            cursor = conn.execute("""
                UPDATE users
                SET telegram_chat_id = ?
                WHERE id = ?
            """, (chat_id, user_id))

            return cursor.rowcount == 1

    finally:
        conn.close()

def record_failed_login(user_id):
    """記錄登入失敗，達到上限時鎖定帳號。"""
    conn = get_db()

    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")

            user = conn.execute("""
                SELECT failed_attempts, locked_until
                FROM users
                WHERE id = ?
            """, (user_id,)).fetchone()

            if user is None:
                return None

            now = datetime.now(timezone.utc)
            attempts = user["failed_attempts"]

            if user["locked_until"]:
                locked_until = datetime.fromisoformat(
                    user["locked_until"]
                )

                if locked_until > now:
                    return user["locked_until"]

                attempts = 0

            attempts += 1
            locked_until = None

            if attempts >= MAX_LOGIN_ATTEMPTS:
                locked_until = (
                    now + timedelta(minutes=LOCKOUT_MINUTES)
                ).isoformat()

            conn.execute("""
                UPDATE users
                SET failed_attempts = ?, locked_until = ?
                WHERE id = ?
            """, (attempts, locked_until, user_id))

            return locked_until

    finally:
        conn.close()
        
def reset_failed_login(user_id):
    """確認帳號未被鎖定，並重置登入失敗紀錄。"""
    conn = get_db()

    try:
        with conn:
            conn.execute("BEGIN IMMEDIATE")

            now = get_server_time()

            cursor = conn.execute("""
                UPDATE users
                SET failed_attempts = 0,
                    locked_until = NULL
                WHERE id = ?
                  AND (
                      locked_until IS NULL
                      OR locked_until <= ?
                  )
            """, (user_id, now))

            return cursor.rowcount == 1

    finally:
        conn.close()
        
# ==================================================
# Session Management
# ==================================================

def create_session(user_id):
    """建立具有有效期限的 Session。"""
    session_id = secrets.token_urlsafe(32)

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(
        minutes=SESSION_DURATION_MINUTES
    )

    conn = get_db()

    try:
        with conn:
            conn.execute("""
                INSERT INTO sessions (
                    session_id,
                    user_id,
                    created_at,
                    expires_at
                )
                VALUES (?, ?, ?, ?)
            """, (
                session_id,
                user_id,
                now.isoformat(),
                expires_at.isoformat()
            ))

        return session_id

    finally:
        conn.close()

# -------------------- Session Validation --------------------

def validate_session(session_id, user_id):
    """驗證 Session 是否存在、屬於該使用者且尚未過期。"""
    conn = get_db()

    try:
        row = conn.execute("""
            SELECT session_id
            FROM sessions
            WHERE session_id = ?
              AND user_id = ?
              AND expires_at > ?
        """, (
            session_id,
            user_id,
            get_server_time()
        )).fetchone()

        return row is not None

    finally:
        conn.close()

# -------------------- Session Revocation --------------------

def revoke_session(session_id):
    """撤銷指定的 Session，使舊 Cookie 失效。"""
    conn = get_db()

    try:
        with conn:
            cursor = conn.execute("""
                DELETE FROM sessions
                WHERE session_id = ?
            """, (session_id,))

            return cursor.rowcount == 1

    finally:
        conn.close()


# ==================== Main ====================

if __name__ == "__main__":
    init_db()
