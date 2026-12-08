import asyncio
import uuid
from fastapi import FastAPI, WebSocket, WebSocketDisconnect

app = FastAPI(title='Broker STOMP Ligero - Tienda Organica')

class StompBroker:
    def __init__(self) -> None:
        self.subscribers: dict[str, set[WebSocket]] = {}
        self.conn_subs: dict[WebSocket, dict[str, str]] = {}
        self.lock = asyncio.Lock()

    async def subscribe(self, ws: WebSocket, destination: str, sub_id: str) -> None:
        async with self.lock:
            self.subscribers.setdefault(destination, set()).add(ws)
            self.conn_subs.setdefault(ws, {})[sub_id] = destination

    async def unsubscribe(self, ws: WebSocket, sub_id: str) -> None:
        async with self.lock:
            dest = self.conn_subs.get(ws, {}).pop(sub_id, None)
            if dest and dest in self.subscribers:
                self.subscribers[dest].discard(ws)

    async def disconnect(self, ws: WebSocket) -> None:
        async with self.lock:
            subs = self.conn_subs.pop(ws, {})
            for dest in subs.values():
                if dest in self.subscribers:
                    self.subscribers[dest].discard(ws)

    async def publish(self, destination: str, body: str, headers: dict[str, str] | None = None) -> int:
        async with self.lock:
            targets = list(self.subscribers.get(destination, set()))
        sent = 0
        for ws in targets:
            sub_id = self.conn_subs.get(ws, {})
            matching_ids = [sid for sid, d in sub_id.items() if d == destination] or ['sub-0']
            for sid in matching_ids:
                frame = self._format_frame('MESSAGE', {'destination': destination, 'subscription': sid, 'message-id': str(uuid.uuid4()), **(headers or {})}, body)
                try:
                    await ws.send_text(frame)
                    sent += 1
                except Exception:
                    await self.disconnect(ws)
        return sent

    @staticmethod
    def _parse_frame(raw: str) -> tuple[str, dict[str, str], str]:
        parts = raw.split('\n\n', 1)
        header_lines = parts[0].splitlines()
        command = header_lines[0].strip() if header_lines else ''
        headers: dict[str, str] = {}
        for line in header_lines[1:]:
            if ':' in line:
                k, v = line.split(':', 1)
                headers[k.strip().lower()] = v.strip()
        body = parts[1].rstrip('\x00') if len(parts) > 1 else ''
        return command, headers, body

    @staticmethod
    def _format_frame(command: str, headers: dict[str, str], body: str = '') -> str:
        header_str = '\n'.join(f'{k}:{v}' for k, v in headers.items())
        return f'{command}\n{header_str}\n\n{body}\x00'

broker = StompBroker()

@app.get('/health')
def health():
    return {'estado': 'OK', 'servicio': 'Broker STOMP'}

@app.websocket('/ws/stomp')
async def stomp_endpoint(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            raw = await websocket.receive_text()
            for chunk in raw.split('\x00'):
                frame_text = chunk.strip()
                if not frame_text:
                    continue
                cmd, headers, body = broker._parse_frame(frame_text)
                if cmd in ('CONNECT', 'STOMP'):
                    ack = broker._format_frame('CONNECTED', {'version': '1.2', 'heart-beat': '0,0'})
                    await websocket.send_text(ack)
                elif cmd == 'SUBSCRIBE':
                    dest = headers.get('destination')
                    sub_id = headers.get('id', f'sub-{uuid.uuid4().hex[:6]}')
                    if dest:
                        await broker.subscribe(websocket, dest, sub_id)
                elif cmd == 'UNSUBSCRIBE':
                    sub_id = headers.get('id')
                    if sub_id:
                        await broker.unsubscribe(websocket, sub_id)
                elif cmd == 'SEND':
                    dest = headers.get('destination')
                    if dest:
                        await broker.publish(dest, body, headers)
                elif cmd == 'DISCONNECT':
                    await broker.disconnect(websocket)
                    await websocket.close()
                    return
    except WebSocketDisconnect:
        await broker.disconnect(websocket)
