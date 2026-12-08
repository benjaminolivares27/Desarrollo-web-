from datetime import datetime, timedelta, timezone
import hashlib
import os
import secrets
import sqlite3

from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel

AUTH_INTROSPECTION_SECRET = os.getenv("AUTH_INTROSPECTION_SECRET")
if not AUTH_INTROSPECTION_SECRET:
    raise RuntimeError("AUTH_INTROSPECTION_SECRET no está configurado en el entorno")

DB_PATH = os.getenv("AUTH_DB_PATH", "auth_tienda_organica.db")
TOKEN_LIFETIME_MINUTES = 30


def hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000
    ).hex()


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            salt TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            roles TEXT NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            username TEXT NOT NULL,
            user_id TEXT NOT NULL,
            roles TEXT NOT NULL,
            expires_at TEXT NOT NULL
        )
        """
    )
    seed_users = [
        ("benjamin", "ORG-USR-001", "organic_admin_2026", "admin,cliente"),
        ("ana", "ORG-USR-002", "organic_pass_123", "cliente"),
        ("carlos", "ORG-USR-003", "organic_pass_456", "cliente"),
    ]
    for username, user_id, plain_pw, roles in seed_users:
        exists = cur.execute(
            "SELECT 1 FROM users WHERE username = ?", (username,)
        ).fetchone()
        if not exists:
            salt = secrets.token_hex(16)
            pw_hash = hash_password(plain_pw, salt)
            cur.execute(
                "INSERT INTO users (username, user_id, salt, password_hash, roles) VALUES (?, ?, ?, ?, ?)",
                (username, user_id, salt, pw_hash, roles),
            )
    conn.commit()
    conn.close()


init_db()


def verify_gateway_auth_secret(
    x_gateway_auth_secret: str | None = Header(default=None),
) -> str:
    if not x_gateway_auth_secret or not secrets.compare_digest(
        x_gateway_auth_secret.encode("utf-8"),
        AUTH_INTROSPECTION_SECRET.encode("utf-8"),
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Gateway no autorizado para el servicio de autenticación",
        )
    return x_gateway_auth_secret


app = FastAPI(
    title="Tienda Orgánica - Auth Service Seguro",
    dependencies=[Depends(verify_gateway_auth_secret)],
)


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenRequest(BaseModel):
    token: str


@app.post("/login")
def login(request: LoginRequest):
    conn = get_db()
    row = conn.execute(
        "SELECT username, user_id, salt, password_hash, roles FROM users WHERE username = ?",
        (request.username,),
    ).fetchone()

    if not row:
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales de usuario inválidas",
        )

    computed_hash = hash_password(request.password, row["salt"])
    if not secrets.compare_digest(computed_hash, row["password_hash"]):
        conn.close()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales de usuario inválidas",
        )

    access_token = secrets.token_urlsafe(32)
    expiration = datetime.now(timezone.utc) + timedelta(minutes=TOKEN_LIFETIME_MINUTES)
    roles_list = [r.strip() for r in row["roles"].split(",") if r.strip()]

    conn.execute(
        "INSERT INTO sessions (token, username, user_id, roles, expires_at) VALUES (?, ?, ?, ?, ?)",
        (access_token, row["username"], row["user_id"], row["roles"], expiration.isoformat()),
    )
    conn.commit()
    conn.close()

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": TOKEN_LIFETIME_MINUTES * 60,
        "user_id": row["user_id"],
        "roles": roles_list,
    }


@app.post("/introspect")
def introspect(request: TokenRequest):
    conn = get_db()
    row = conn.execute(
        "SELECT token, username, user_id, roles, expires_at FROM sessions WHERE token = ?",
        (request.token,),
    ).fetchone()

    if not row:
        conn.close()
        return {"active": False}

    expires_at = datetime.fromisoformat(row["expires_at"])
    if datetime.now(timezone.utc) > expires_at:
        conn.execute("DELETE FROM sessions WHERE token = ?", (request.token,))
        conn.commit()
        conn.close()
        return {"active": False}

    conn.close()
    return {
        "active": True,
        "user_id": row["user_id"],
        "username": row["username"],
        "roles": [r.strip() for r in row["roles"].split(",") if r.strip()],
        "expires_at": row["expires_at"],
    }


@app.post("/logout")
def logout(request: TokenRequest):
    conn = get_db()
    conn.execute("DELETE FROM sessions WHERE token = ?", (request.token,))
    conn.commit()
    conn.close()
    return {"message": "Sesión cerrada correctamente"}


@app.get("/health")
def health():
    return {"status": "OK", "service": "Auth Service"}