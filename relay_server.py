import os
import random
import socket
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import uvicorn

app = FastAPI(title="LoL Uzaktan Relay Sunucusu")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

rooms: dict[str, dict] = {}


def generate_code() -> str:
    while True:
        code = f"{random.randint(100000, 999999)}"
        if code not in rooms:
            return code


def get_local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


@app.get("/")
def serve_ui():
    html_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")
    return FileResponse(html_path)


@app.websocket("/ws/pc")
async def pc_endpoint(ws: WebSocket):
    await ws.accept()
    code = generate_code()
    rooms[code] = {"pc": ws, "phone": None}
    await ws.send_json({"type": "code", "code": code})
    print(f"[+] PC bağlandı | Oda Kodu: {code}")

    try:
        while True:
            data = await ws.receive_json()
            phone_ws = rooms.get(code, {}).get("phone")
            if phone_ws:
                await phone_ws.send_json(data)
    except WebSocketDisconnect:
        print(f"[-] PC ayrıldı | Oda Kodu: {code}")
        phone_ws = rooms.get(code, {}).get("phone")
        if phone_ws:
            try:
                await phone_ws.send_json({"type": "pc_disconnected"})
                await phone_ws.close()
            except Exception:
                pass
        rooms.pop(code, None)


@app.websocket("/ws/phone/{code}")
async def phone_endpoint(ws: WebSocket, code: str):
    await ws.accept()
    room = rooms.get(code)
    if not room or not room.get("pc"):
        await ws.send_json({"type": "error", "message": "Geçersiz kod veya bilgisayar çevrimdışı."})
        await ws.close()
        return

    room["phone"] = ws
    print(f"[+] Telefon bağlandı | Oda Kodu: {code}")
    await ws.send_json({"type": "connected"})
    await room["pc"].send_json({"type": "phone_connected"})

    try:
        while True:
            data = await ws.receive_json()
            pc_ws = rooms.get(code, {}).get("pc")
            if pc_ws:
                await pc_ws.send_json(data)
    except WebSocketDisconnect:
        print(f"[-] Telefon ayrıldı | Oda Kodu: {code}")
        if code in rooms:
            rooms[code]["phone"] = None


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    ip = get_local_ip()
    print(f"\nTelefondan açacağın adres: http://{ip}:{port}\n")
    uvicorn.run(app, host="0.0.0.0", port=port)