import os
import secrets
import sqlite3

from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel

INTERNAL_GATEWAY_SECRET = os.getenv("INTERNAL_GATEWAY_SECRET")
if not INTERNAL_GATEWAY_SECRET:
    raise RuntimeError("INTERNAL_GATEWAY_SECRET no está configurado")

DB_PATH = os.getenv("PRODUCTOS_DB_PATH", "productos_tienda_organica.db")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS productos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT UNIQUE NOT NULL,
            precio INTEGER NOT NULL,
            stock INTEGER NOT NULL,
            disponible INTEGER NOT NULL DEFAULT 1
        )
        """
    )
    seed = [
        ("Tomate Orgánico (Malla 1kg)", 2500, 30, 1),
        ("Palta Hass Chilena (1kg)", 5990, 20, 1),
        ("Lechuga Hidropónica Surtida", 1200, 40, 1),
        ("Miel Pura de Abejas (500g)", 5000, 15, 1),
    ]
    for nombre, precio, stock, disponible in seed:
        if not cur.execute("SELECT 1 FROM productos WHERE nombre = ?", (nombre,)).fetchone():
            cur.execute(
                "INSERT INTO productos (nombre, precio, stock, disponible) VALUES (?, ?, ?, ?)",
                (nombre, precio, stock, disponible),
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
            detail="Solo un administrador puede modificar el catálogo",
        )
    return roles


app = FastAPI(
    title="API de Productos Segura",
    dependencies=[Depends(verify_gateway)],
)


class ProductoCreate(BaseModel):
    nombre: str
    precio: int
    stock: int


class ProductoUpdate(BaseModel):
    nombre: str | None = None
    precio: int | None = None
    stock: int | None = None
    disponible: int | None = None


@app.get("/health")
def health():
    return {"estado": "OK", "servicio": "API de Productos"}


@app.get("/productos")
def listar_productos(x_authenticated_user: str | None = Header(default=None)):
    conn = get_db()
    rows = conn.execute(
        "SELECT id, nombre, precio, stock, disponible FROM productos WHERE disponible = 1"
    ).fetchall()
    conn.close()
    return {
        "solicitado_por": x_authenticated_user,
        "productos": [dict(r) for r in rows],
    }


@app.post("/productos", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_admin)])
def crear_producto(payload: ProductoCreate):
    if payload.precio <= 0 or payload.stock < 0:
        raise HTTPException(status_code=400, detail="Precio y stock deben ser válidos")
    conn = get_db()
    try:
        cur = conn.execute(
            "INSERT INTO productos (nombre, precio, stock, disponible) VALUES (?, ?, ?, 1)",
            (payload.nombre.strip(), payload.precio, payload.stock),
        )
        conn.commit()
        new_id = cur.lastrowid
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=409, detail="El producto ya existe")
    conn.close()
    return {
        "id": new_id,
        "nombre": payload.nombre.strip(),
        "precio": payload.precio,
        "stock": payload.stock,
        "disponible": 1,
    }


@app.put("/productos/{producto_id}", dependencies=[Depends(require_admin)])
def actualizar_producto(producto_id: int, payload: ProductoUpdate):
    conn = get_db()
    actual = conn.execute(
        "SELECT id, nombre, precio, stock, disponible FROM productos WHERE id = ?",
        (producto_id,),
    ).fetchone()
    if not actual:
        conn.close()
        raise HTTPException(status_code=404, detail="Producto no encontrado")

    nuevo_nombre = payload.nombre.strip() if payload.nombre is not None else actual["nombre"]
    nuevo_precio = payload.precio if payload.precio is not None else actual["precio"]
    nuevo_stock = payload.stock if payload.stock is not None else actual["stock"]
    nuevo_disp = payload.disponible if payload.disponible is not None else actual["disponible"]

    if not nuevo_nombre or nuevo_precio <= 0 or nuevo_stock < 0:
        conn.close()
        raise HTTPException(status_code=400, detail="Nombre, precio y stock deben ser válidos")

    try:
        conn.execute(
            """
            UPDATE productos
            SET nombre = ?, precio = ?, stock = ?, disponible = ?
            WHERE id = ?
            """,
            (nuevo_nombre, nuevo_precio, nuevo_stock, nuevo_disp, producto_id),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=409, detail="Ya existe otro producto con ese nombre")

    conn.close()
    return {
        "id": producto_id,
        "nombre": nuevo_nombre,
        "precio": nuevo_precio,
        "stock": nuevo_stock,
        "disponible": nuevo_disp,
    }