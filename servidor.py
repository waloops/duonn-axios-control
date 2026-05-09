"""
servidor.py - Interface web de controle da Duonn Axios 16E

Arquitetura:
  Navegador <--WebSocket (localhost:8000)--> FastAPI <--WebSocket (porta 8088)--> Mesa Duonn

Como usar:
  1. Conecte no Wi-Fi da mesa (AXIOS16E)
  2. Rode: python servidor.py
  3. Abra no navegador: http://localhost:8000
  4. Controle a mesa pela interface!
"""

import asyncio
import json
import struct
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse

from duonn.protocol import (
    CMD_BULK_PARAMS, CMD_SET_PARAM, CMD_TEXT_CMD, CMD_SCENE_NAME,
    CMD_DEVICE_INFO, CMD_HEARTBEAT,
    FADER_PARAMS, MUTE_PARAMS, METER_PARAMS_CH, METER_PARAMS_BUS,
    MASTER_L_FADER_PARAM, MASTER_L_MUTE_PARAM,
    MASTER_R_FADER_PARAM, MASTER_R_MUTE_PARAM, FADER_MAX,
    build_packet, cmd_set_param, cmd_get_params, cmd_text,
    cmd_get_scene_name, cmd_get_device_info,
    parse_packet, parse_param_response, parse_text_response,
    parse_scene_response, crc16_modbus,
)

import websockets as ws_lib

app = FastAPI()

MESA_IP = os.environ.get("MESA_HOST", "172.14.52.1")
MESA_PORT = int(os.environ.get("MESA_PORT", "8088"))
MESA_URI = f"ws://{MESA_IP}:{MESA_PORT}/"


class MesaBridge:
    """Ponte entre a interface web e a mesa Duonn."""

    def __init__(self):
        self.mesa_ws = None
        self.clients: list[WebSocket] = []
        self.param_values: dict[int, int] = {}
        self.device_name = ""
        self.fw_version = ""
        self.scenes: dict[int, str] = {}
        self._connected = False
        self._meter_task = None

    async def connect_mesa(self):
        try:
            self.mesa_ws = await ws_lib.connect(
                MESA_URI,
                max_size=None,
                ping_interval=None,
                ping_timeout=None,
                close_timeout=5,
            )
            self._connected = True
            print(f"[OK] Conectado na mesa: {MESA_URI}")
            asyncio.create_task(self._mesa_receive_loop())
            await self._init_mesa()
            self._meter_task = asyncio.create_task(self._meter_poll_loop())
        except Exception as e:
            print(f"[ERRO] Nao conectou na mesa: {e}")
            self._connected = False
            asyncio.create_task(self._reconnect_loop())

    async def _init_mesa(self):
        await self._send_mesa(cmd_get_device_info())
        await self._send_mesa(cmd_text("DEVNAME=\nFW_VER=\nFW_BUILD="))
        await asyncio.sleep(0.3)
        for i in range(1, 17):
            await self._send_mesa(cmd_get_scene_name(i))
            await asyncio.sleep(0.03)

        all_fader_ids = list(FADER_PARAMS.values()) + [MASTER_L_FADER_PARAM, MASTER_R_FADER_PARAM]
        all_mute_ids = list(MUTE_PARAMS.values()) + [MASTER_L_MUTE_PARAM, MASTER_R_MUTE_PARAM]
        await self._send_mesa(cmd_get_params(all_fader_ids + all_mute_ids))

    async def _reconnect_loop(self):
        while not self._connected:
            print("[...] Tentando reconectar na mesa em 3s...")
            await asyncio.sleep(3)
            await self.connect_mesa()

    async def _send_mesa(self, data: bytes):
        if self.mesa_ws and self._connected:
            try:
                await self.mesa_ws.send(data)
            except Exception as e:
                print(f"[ERRO] Falha ao enviar para mesa: {e}")
                self._connected = False
                asyncio.create_task(self._reconnect_loop())

    async def _mesa_receive_loop(self):
        try:
            async for message in self.mesa_ws:
                if isinstance(message, bytes):
                    await self._handle_mesa_msg(message)
        except Exception as e:
            print(f"[AVISO] Conexao com mesa perdida: {e}")
            self._connected = False
            await self._broadcast({"type": "info", "connected": False,
                                   "device_name": self.device_name,
                                   "fw_version": self.fw_version,
                                   "scenes": self.scenes})
            asyncio.create_task(self._reconnect_loop())

    async def _handle_mesa_msg(self, raw: bytes):
        parsed = parse_packet(raw)
        if not parsed["valid"]:
            return

        cmd = parsed["cmd"]
        data = parsed["data"]

        if cmd == CMD_BULK_PARAMS:
            params = parse_param_response(data)
            self.param_values.update(params)

            meter_set = set(METER_PARAMS_CH + METER_PARAMS_BUS)
            meter_data = {k: v for k, v in params.items() if k in meter_set}
            if meter_data:
                await self._broadcast({
                    "type": "meters",
                    "data": {f"0x{k:04X}": v for k, v in meter_data.items()}
                })

            param_data = {k: v for k, v in params.items() if k not in meter_set}
            if param_data:
                await self._broadcast({
                    "type": "params",
                    "data": {f"0x{k:04X}": v for k, v in param_data.items()}
                })

        elif cmd == CMD_SET_PARAM:
            if len(data) >= 4:
                pid = struct.unpack(">H", data[0:2])[0]
                val = struct.unpack(">H", data[2:4])[0]
                self.param_values[pid] = val
                await self._broadcast({
                    "type": "param_change",
                    "param": f"0x{pid:04X}",
                    "value": val,
                })

        elif cmd == CMD_TEXT_CMD:
            text = parse_text_response(data)
            for line in text.split("\n"):
                if "=" in line:
                    k, _, v = line.partition("=")
                    if k.strip() == "DEVNAME":
                        self.device_name = v.strip()
                    elif k.strip() == "FW_VER":
                        self.fw_version = v.strip()

        elif cmd == CMD_SCENE_NAME:
            idx, name = parse_scene_response(data)
            if name:
                self.scenes[idx] = name

    async def _meter_poll_loop(self):
        all_meters = METER_PARAMS_CH + METER_PARAMS_BUS
        all_faders = list(FADER_PARAMS.values()) + [MASTER_L_FADER_PARAM, MASTER_R_FADER_PARAM]
        all_mutes = list(MUTE_PARAMS.values()) + [MASTER_L_MUTE_PARAM, MASTER_R_MUTE_PARAM]
        param_poll_counter = 0
        while self._connected:
            try:
                await self._send_mesa(cmd_get_params(all_meters))
                param_poll_counter += 1
                if param_poll_counter >= 3:
                    await self._send_mesa(cmd_get_params(all_faders + all_mutes))
                    param_poll_counter = 0
                await asyncio.sleep(0.15)
            except Exception:
                break

    async def _broadcast(self, msg: dict):
        dead = []
        text = json.dumps(msg)
        for client in self.clients:
            try:
                await client.send_text(text)
            except Exception:
                dead.append(client)
        for d in dead:
            self.clients.remove(d)

    async def handle_client_cmd(self, data: dict):
        action = data.get("action")

        if action == "set_fader":
            ch = data["channel"]
            val = max(0, min(FADER_MAX, data["value"]))
            pid = FADER_PARAMS.get(ch, ch)
            await self._send_mesa(cmd_set_param(pid, val))

        elif action == "set_mute":
            ch = data["channel"]
            state = 0 if data["state"] else 1
            pid = MUTE_PARAMS.get(ch, ch)
            await self._send_mesa(cmd_set_param(pid, state))

        elif action == "set_param":
            pid = data["param"]
            val = data["value"]
            await self._send_mesa(cmd_set_param(pid, val))

        elif action == "get_info":
            await self._broadcast({
                "type": "info",
                "device_name": self.device_name,
                "fw_version": self.fw_version,
                "scenes": self.scenes,
                "connected": self._connected,
            })


bridge = MesaBridge()


@app.on_event("startup")
async def startup():
    await bridge.connect_mesa()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    bridge.clients.append(websocket)

    await websocket.send_text(json.dumps({
        "type": "info",
        "device_name": bridge.device_name,
        "fw_version": bridge.fw_version,
        "scenes": bridge.scenes,
        "connected": bridge._connected,
    }))

    fader_ids = list(FADER_PARAMS.values()) + [MASTER_L_FADER_PARAM, MASTER_R_FADER_PARAM]
    mute_ids = list(MUTE_PARAMS.values()) + [MASTER_L_MUTE_PARAM, MASTER_R_MUTE_PARAM]
    current_params = {}
    for pid in fader_ids + mute_ids:
        if pid in bridge.param_values:
            current_params[f"0x{pid:04X}"] = bridge.param_values[pid]
    if current_params:
        await websocket.send_text(json.dumps({
            "type": "params",
            "data": current_params,
        }))

    try:
        while True:
            text = await websocket.receive_text()
            data = json.loads(text)
            await bridge.handle_client_cmd(data)
    except WebSocketDisconnect:
        bridge.clients.remove(websocket)


@app.get("/")
async def get_index():
    html_path = os.path.join(os.path.dirname(__file__), "interface.html")
    with open(html_path, "r", encoding="utf-8") as f:
        return HTMLResponse(f.read())


if __name__ == "__main__":
    import uvicorn
    print("=" * 60)
    print("  INTERFACE DUONN AXIOS 16E")
    print("  Abra no navegador: http://localhost:8000")
    print("=" * 60)
    uvicorn.run(app, host="0.0.0.0", port=8000)
