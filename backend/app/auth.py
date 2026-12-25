"""Email and password accounts with signed, expiring tokens (standard library only)."""
import hashlib
import hmac
import os
import secrets
import time
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException
from pydantic import BaseModel, Field

from .limits import allow
from .mailer import send_reset

SECRET = os.getenv("SECRET_KEY") or secrets.token_hex(32)  # set it, or restarts log everyone out
router = APIRouter()


class Email(BaseModel):
    email: str = Field(max_length=254, pattern=r"^[^@\s|]+@[^@\s|]+\.[^@\s|]+$")


class Credentials(Email):
    password: str = Field(min_length=8, max_length=128)


class NewPassword(BaseModel):
    token: str = Field(max_length=400)
    password: str = Field(min_length=8, max_length=128)


def _hash(password: str, salt: str) -> str:
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()


def _sign(payload: str) -> str:
    return hmac.new(SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()


def _token(email: str) -> dict:
    payload = f"{email}|{int(time.time()) + 7 * 86400}"
    return {"token": f"{payload}|{_sign(payload)}", "email": email}


def current_user(authorization: str = Header(default="")) -> str:
    try:
        email, expires, signature = authorization.removeprefix("Bearer ").split("|")
        valid = hmac.compare_digest(_sign(f"{email}|{expires}").encode(), signature.encode())
        if valid and int(expires) > time.time():
            return email
    except ValueError:
        pass
    raise HTTPException(401, "Please log in.")


@router.post("/api/auth/register")
def register(data: Credentials):
    from .popups import query

    if os.getenv("ALLOW_SIGNUP", "true").lower() != "true":
        raise HTTPException(403, "Sign-up is closed.")
    salt = secrets.token_hex(16)
    added = query("INSERT INTO users VALUES(?,?,?) ON CONFLICT DO NOTHING RETURNING email",
                  data.email.lower(), salt, _hash(data.password, salt))
    if not added:
        raise HTTPException(409, "That email is already registered.")
    return _token(data.email.lower())


@router.post("/api/auth/login")
def login(data: Credentials):
    from .popups import query

    rows = query("SELECT salt, hash FROM users WHERE email=?", data.email.lower())
    salt, stored = rows[0] if rows else ("00", "")
    if not hmac.compare_digest(_hash(data.password, salt), stored):
        raise HTTPException(401, "Wrong email or password.")
    return _token(data.email.lower())


def _reset_signature(email: str, expires: str, stored: str) -> str:
    # Signing the current password hash makes the link stop working once it is used.
    return _sign(f"reset|{email}|{expires}|{stored}")


@router.post("/api/auth/forgot")
def forgot(data: Email, tasks: BackgroundTasks):
    from .popups import query

    email = data.email.lower()
    rows = query("SELECT hash FROM users WHERE email=?", email)
    if rows and allow(f"reset:{email}", 3, 3600):
        expires = str(int(time.time()) + 30 * 60)
        token = f"{email}|{expires}|{_reset_signature(email, expires, rows[0][0])}"
        tasks.add_task(send_reset, email, quote(token))
    # Same reply either way, so this cannot be used to find registered emails.
    return {"message": "If that account exists, a reset link has been sent."}


@router.post("/api/auth/reset")
def reset(data: NewPassword):
    from .popups import query

    try:
        email, expires, signature = data.token.split("|")
        rows = query("SELECT hash FROM users WHERE email=?", email)
        valid = bool(rows) and int(expires) > time.time() and hmac.compare_digest(
            _reset_signature(email, expires, rows[0][0]).encode(), signature.encode())
    except ValueError:
        valid = False
    if not valid:
        raise HTTPException(400, "This reset link is invalid or has expired.")
    salt = secrets.token_hex(16)
    query("UPDATE users SET salt=?, hash=? WHERE email=?", salt, _hash(data.password, salt), email)
    return _token(email)