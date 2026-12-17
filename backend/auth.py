import bcrypt
import secrets

def hash_password(password):
    """將密碼轉換為 bcrypt 雜湊值。"""
    password_bytes = password.encode("utf-8")

    if not 1 <= len(password_bytes) <= 72:
        raise ValueError("Password must be 1-72 bytes.")

    return bcrypt.hashpw(
        password_bytes,
        bcrypt.gensalt(rounds=12)
    ).decode("utf-8")


def verify_password(password, password_hash):
    """驗證密碼是否正確。"""
    try:
        return bcrypt.checkpw(
            password.encode("utf-8"),
            password_hash.encode("utf-8")
        )
    except (ValueError, TypeError):
        return False
    
# ==================================================
# Login Timing Protection
# ==================================================

DUMMY_PASSWORD_HASH = hash_password(
    secrets.token_urlsafe(32)
)