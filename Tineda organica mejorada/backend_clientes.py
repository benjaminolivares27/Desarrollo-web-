import os
import secrets
import sqlite3

from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel, EmailStr

INTERNAL_GATEWAY_SECRET = os.getenv("INTERNAL_GATEWAY_SECRET")
if not INTERNAL_GATEWAY_SECRET:
    raise RuntimeError("INTERNAL_GATEWAY_SECRET no está configurado")

DB_PATH = os.getenv("CLIENTES_DB_PATH", "clientes_tienda_organica.db")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS clientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT UNIQUE NOT NULL,
            username TEXT NOT NULL,
            nombre TEXT NOT NULL,
            correo TEXT NOT NULL
        )
        """
    )
    seed = [
        ("ORG-USR-001", "benjamin", "Benjamín Olivares", "benjamin@example.com"),
        ("ORG-USR-002", "ana", "Ana Gómez", "ana@example.com"),
        ("ORG-USR-003", "carlos", "Carlos Pérez", "carlos@example.com"),
    ]
    for uid, uname, nombre, correo in seed:
        if not cur.execute("SELECT 1 FROM clientes WHERE user_id = ?", (uid,)).fetchone():
            cur.execute(
                "INSERT INTO clientes (user_id, username, nombre, correo) VALUES (?, ?, ?, ?)",
                (uid, uname, nombre, correo),
            )
    conn.commit()
    conn.close()


init_db()


def verify_gateway(x_gateway_secret: str | None = Header(default=None)) -> str:
    if not x_gateway_secret or not secrets.compare_digest(
        x_gateway_secret.encode("utf-8"),
        INTERNAL_GATEWAY_SECRET.encode("utf-8"),
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acceso directo denegado: falta o es inválido X-Gateway-Secret",
        )
    return x_gateway_secret


def require_admin(x_authenticated_roles: str | None = Header(default="")) -> list[str]:
    roles = [r.strip() for r in (x_authenticated_roles or "").split(",") if r.strip()]
    if "admin" not in roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requiere rol admin para esta operación",
        )
    return roles


app = FastAPI(
    title="API de Clientes Segura",
    dependencies=[Depends(verify_gateway)],
)


class ClienteCreate(BaseModel):
    user_id: str
    username: str
    nombre: str
    correo: EmailStr


@app.get("/health")
def health():
    return {"estado": "OK", "servicio": "API de Clientes"}


@app.get("/clientes/me")
def mi_perfil(x_authenticated_user_id: str | None = Header(default=None)):
    if not x_authenticated_user_id:
        raise HTTPException(status_code=400, detail="Falta identidad de usuario")
    conn = get_db()
    row = conn.execute(
        "SELECT id, user_id, username, nombre, correo FROM clientes WHERE user_id = ?",
        (x_authenticated_user_id,),
    ).fetchone()
    conn.close()
    if not row:
        raise HTTPException(status_code=404, detail="Perfil de cliente no encontrado")
    return dict(row)


@app.get("/clientes", dependencies=[Depends(require_admin)])
def listar_clientes():
    conn = get_db()
    rows = conn.execute(
        "SELECT id, user_id, username, nombre, correo FROM clientes"
    ).fetchall()
    conn.close()
    return {"clientes": [dict(r) for r in rows]}


@app.post("/clientes", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)])
def crear_cliente(payload: ClienteCreate):
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO clientes (user_id, username, nombre, correo) VALUES (?, ?, ?, ?)",
            (payload.user_id, payload.username, payload.nombre, str(payload.correo)),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=409, detail="El user_id ya existe")
    conn.close()
    return {"mensaje": "Cliente registrado", "user_id": payload.user_id}