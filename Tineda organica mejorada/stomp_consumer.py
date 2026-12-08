import asyncio
import os
import websockets

STOMP_WS_URL = os.getenv("STOMP_WS_URL", "ws://127.0.0.1:8200/ws/stomp")
STOMP_TOPIC = os.getenv("STOMP_TOPIC", "/topic/ordenes.eventos")

async def consumir() -> None:
    connect_frame = "CONNECT\naccept-version:1.2\nhost:localhost\n\n\x00"
    sub_frame = f"SUBSCRIBE\nid:sub-ordenes\ndestination:{STOMP_TOPIC}\n\n\x00"
    print(f"Conectando a STOMP en {STOMP_WS_URL} -^> {STOMP_TOPIC} ...")
    async with websockets.connect(STOMP_WS_URL) as ws:
        await ws.send(connect_frame)
        connected = await ws.recv()
        print("Broker respondio:", connected.strip().splitlines()[0])
        await ws.send(sub_frame)
        print("Suscrito a eventos de ordenes y pagos. Esperando mensajes...\n")
        while True:
            raw = await ws.recv()
            for chunk in raw.split("\x00"):
                frame = chunk.strip()
                if not frame:
                    continue
                if frame.startswith("MESSAGE"):
                    body = frame.split("\n\n", 1)[1] if "\n\n" in frame else frame
                    print(f"[EVENTO STOMP RECIBIDO] {body}")

if __name__ == "__main__":
    asyncio.run(consumir())
