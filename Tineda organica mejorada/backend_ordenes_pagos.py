import os
import secrets
import sqlite3
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, status
from pydantic import BaseModel

INTERNAL_GATEWAY_SECRET = os.getenv("INTERNAL_GATEWAY_SECRET")
if not INTERNAL_GATEWAY_SECRET:
    raise RuntimeError("INTERNAL_GATEWAY_SECRET no está configurado")

DB_PATH = os.getenv("ORDENES_DB_PATH", "ordenes_tienda_organica.db")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS orders (
            order_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            direccion_despacho TEXT NOT NULL,
            total INTEGER NOT NULL,
            estado TEXT NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS payments (
            payment_id TEXT PRIMARY KEY,
            order_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            monto INTEGER NOT NULL,
            estado TEXT NOT NULL
        )
        """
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


app = FastAPI(
    title="API de Órdenes y Pagos Segura",
    dependencies=[Depends(verify_gateway)],
)


class ItemPedido(BaseModel):
    producto_id: int
    cantidad: int
    precio_unitario: int


class OrdenCreate(BaseModel):
    direccion_despacho: str
    items: list[ItemPedido]


class PagoCreate(BaseModel):
    order_id: str


@app.post("/orders", status_code=status.HTTP_201_CREATED)
def crear_orden(
    payload: OrdenCreate,
    x_authenticated_user_id: str | None = Header(default=None),
):
    if not x_authenticated_user_id:
        raise HTTPException(status_code=400, detail="Falta identidad de usuario")
    if not payload.items:
        raise HTTPException(status_code=400, detail="La orden debe tener al menos un ítem")

    total = sum(i.cantidad * i.precio_unitario for i in payload.items)
    order_id = f"ORD-{uuid4().hex[:8].upper()}"

    conn = get_db()
    conn.execute(
        "INSERT INTO orders (order_id, user_id, direccion_despacho, total, estado) VALUES (?, ?, ?, ?, ?)",
        (order_id, x_authenticated_user_id, payload.direccion_despacho, total, "PENDIENTE_PAGO"),
    )
    conn.commit()
    conn.close()

    return {
        "order_id": order_id,
        "user_id": x_authenticated_user_id,
        "total": total,
        "estado": "PENDIENTE_PAGO",
    }


@app.get("/orders")
def listar_ordenes_propias(x_authenticated_user_id: str | None = Header(default=None)):
    conn = get_db()
    rows = conn.execute(
        "SELECT order_id, user_id, direccion_despacho, total, estado FROM orders WHERE user_id = ?",
        (x_authenticated_user_id,),
    ).fetchall()
    conn.close()
    return {"orders": [dict(r) for r in rows]}


@app.patch("/orders/{order_id}/anular")
def anular_orden(
    order_id: str,
    x_authenticated_user_id: str | None = Header(default=None),
):
    conn = get_db()
    row = conn.execute(
        "SELECT order_id, user_id, estado FROM orders WHERE order_id = ?",
        (order_id,),
    ).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Orden no encontrada")
    if row["user_id"] != x_authenticated_user_id:
        conn.close()
        raise HTTPException(status_code=403, detail="No puedes modificar una orden ajena")

    conn.execute(
        "UPDATE orders SET estado = 'ANULADO' WHERE order_id = ?",
        (order_id,),
    )
    conn.commit()
    conn.close()
    return {"order_id": order_id, "estado": "ANULADO"}


@app.post("/payments", status_code=status.HTTP_201_CREATED)
def registrar_pago(
    payload: PagoCreate,
    x_authenticated_user_id: str | None = Header(default=None),
):
    conn = get_db()
    orden = conn.execute(
        "SELECT order_id, user_id, total, estado FROM orders WHERE order_id = ?",
        (payload.order_id,),
    ).fetchone()
    if not orden:
        conn.close()
        raise HTTPException(status_code=404, detail="Orden no encontrada")
    if orden["user_id"] != x_authenticated_user_id:
        conn.close()
        raise HTTPException(status_code=403, detail="No puedes pagar una orden ajena")
    if orden["estado"] == "ANULADO":
        conn.close()
        raise HTTPException(status_code=400, detail="No se puede pagar una orden anulada")

    payment_id = f"PAY-{uuid4().hex[:8].upper()}"
    conn.execute(
        "INSERT INTO payments (payment_id, order_id, user_id, monto, estado) VALUES (?, ?, ?, ?, ?)",
        (payment_id, orden["order_id"], x_authenticated_user_id, orden["total"], "PAGADO"),
    )
    conn.execute(
        "UPDATE orders SET estado = 'PAGADO' WHERE order_id = ?",
        (orden["order_id"],),
    )
    conn.commit()
    conn.close()

    return {
        "payment_id": payment_id,
        "order_id": orden["order_id"],
        "monto": orden["total"],
        "estado": "PAGADO",
    }