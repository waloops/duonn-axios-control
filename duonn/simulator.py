"""
Simulador offline da mesa Duonn Axios 16E.

Servidor WebSocket que imita o protocolo binário da mesa real,
permitindo desenvolvimento e testes sem hardware físico.

Uso:
    python -m duonn.simulator [--port 8088] [--host 0.0.0.0]
"""

import asyncio
import random
import struct
import argparse

import websockets

from duonn.protocol import (
    CMD_DEVICE_INFO, CMD_SET_PARAM, CMD_SCENE_NAME,
    CMD_BULK_PARAMS, CMD_TEXT_CMD, CMD_HEARTBEAT,
    FADER_PARAMS, MUTE_PARAMS,
    MASTER_L_FADER_PARAM, MASTER_L_MUTE_PARAM,
    MASTER_R_FADER_PARAM, MASTER_R_MUTE_PARAM,
    METER_PARAMS_CH, METER_PARAMS_BUS,
    FADER_UNITY,
    build_packet, crc16_modbus, parse_packet,
)

DEVICE_NAME = "AXIOS16E-SIM"
FW_VERSION = "1.0.0-sim"
FW_BUILD = "20260101"


class MesaSimulator:
    """Simula a mesa Duonn Axios 16E via protocolo WebSocket binário."""

    def __init__(self):
        self.params: dict[int, int] = {}
        self.scenes: dict[int, str] = {}
        self.clients: set = set()
        self._heartbeat_task: asyncio.Task | None = None
        self._init_state()

    def _init_state(self):
        for ch in range(1, 17):
            self.params[FADER_PARAMS[ch]] = FADER_UNITY
            self.params[MUTE_PARAMS[ch]] = 1  # desmutado
        self.params[MASTER_L_FADER_PARAM] = FADER_UNITY
        self.params[MASTER_R_FADER_PARAM] = FADER_UNITY
        self.params[MASTER_L_MUTE_PARAM] = 1
        self.params[MASTER_R_MUTE_PARAM] = 1

        for pid in METER_PARAMS_CH + METER_PARAMS_BUS:
            self.params[pid] = 0

        for i in range(1, 17):
            self.scenes[i] = f"Cena {i:02d}"

    def _handle_packet(self, raw: bytes) -> list[bytes]:
        parsed = parse_packet(raw)
        if not parsed["valid"]:
            return []

        cmd = parsed["cmd"]
        data = parsed["data"]
        responses = []

        if cmd == CMD_DEVICE_INFO:
            prefix = struct.pack(">HH", 0xE001, 0x3A01)
            name_bytes = DEVICE_NAME.encode("ascii") + b"\x00"
            responses.append(build_packet(CMD_DEVICE_INFO, prefix + name_bytes))

        elif cmd == CMD_SET_PARAM:
            if len(data) >= 4:
                pid = struct.unpack(">H", data[0:2])[0]
                val = struct.unpack(">H", data[2:4])[0]
                self.params[pid] = val
            responses.append(build_packet(CMD_SET_PARAM, data))

        elif cmd == CMD_BULK_PARAMS:
            result = b""
            i = 0
            while i + 1 < len(data):
                pid = struct.unpack(">H", data[i:i + 2])[0]
                val = self.params.get(pid, 0)
                if pid in set(METER_PARAMS_CH + METER_PARAMS_BUS):
                    val = self._simulated_meter(pid)
                result += struct.pack(">HH", pid, val)
                i += 2
            responses.append(build_packet(CMD_BULK_PARAMS, result))

        elif cmd == CMD_SCENE_NAME:
            if len(data) >= 1:
                idx = data[0]
                name = self.scenes.get(idx, "")
                scene_data = bytes([idx]) + name.encode("ascii") + b"\x00"
                responses.append(build_packet(CMD_SCENE_NAME, scene_data))

        elif cmd == CMD_TEXT_CMD:
            text = data.decode("ascii", errors="replace")
            response_lines = []
            for line in text.split("\n"):
                if "=" in line:
                    key = line.partition("=")[0].strip()
                    if key == "DEVNAME":
                        response_lines.append(f"DEVNAME={DEVICE_NAME}")
                    elif key == "FW_VER":
                        response_lines.append(f"FW_VER={FW_VERSION}")
                    elif key == "FW_BUILD":
                        response_lines.append(f"FW_BUILD={FW_BUILD}")
                    elif key == "LAYER":
                        response_lines.append("LAYER=0")
                    else:
                        response_lines.append(f"{key}=")
                else:
                    response_lines.append(line)
            resp_text = "\n".join(response_lines)
            responses.append(build_packet(CMD_TEXT_CMD, resp_text.encode("ascii")))

        return responses

    def _simulated_meter(self, pid: int) -> int:
        base = self.params.get(pid, 0)
        variation = random.randint(-200, 200)
        level = max(0, min(0xFFFF, 0xB000 + variation))

        fader_val = FADER_UNITY
        for ch, fpid in FADER_PARAMS.items():
            meter_ch_ids = METER_PARAMS_CH
            if ch - 1 < len(meter_ch_ids) and meter_ch_ids[ch - 1] == pid:
                fader_val = self.params.get(fpid, FADER_UNITY)
                mute_pid = MUTE_PARAMS.get(ch)
                if mute_pid and self.params.get(mute_pid, 1) == 0:
                    return 0
                break

        if fader_val == 0:
            return 0
        scale = fader_val / FADER_UNITY
        return max(0, min(0xFFFF, int(level * scale)))

    def _build_heartbeat(self) -> bytes:
        data = struct.pack(">HBH", 0x0006, 0x01, 0x1F00) + b"\x00" * 6 + struct.pack(">H", 0x0208)
        return build_packet(CMD_HEARTBEAT, data)

    async def _heartbeat_loop(self):
        while True:
            await asyncio.sleep(2.0)
            hb = self._build_heartbeat()
            dead = set()
            for ws in self.clients:
                try:
                    await ws.send(hb)
                except Exception:
                    dead.add(ws)
            self.clients -= dead

    async def handle_connection(self, websocket):
        self.clients.add(websocket)
        peer = websocket.remote_address
        print(f"[SIM] Cliente conectado: {peer}")
        try:
            async for message in websocket:
                if isinstance(message, bytes):
                    responses = self._handle_packet(message)
                    for resp in responses:
                        await websocket.send(resp)
        except websockets.ConnectionClosed:
            pass
        finally:
            self.clients.discard(websocket)
            print(f"[SIM] Cliente desconectado: {peer}")

    async def start(self, host: str = "0.0.0.0", port: int = 8088):
        self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
        print(f"[SIM] Simulador Duonn Axios 16E rodando em ws://{host}:{port}/")
        print(f"[SIM] Device: {DEVICE_NAME} | FW: {FW_VERSION}")
        print(f"[SIM] 16 canais + Master L/R inicializados")
        async with websockets.serve(self.handle_connection, host, port):
            await asyncio.Future()


async def main():
    parser = argparse.ArgumentParser(description="Simulador Duonn Axios 16E")
    parser.add_argument("--host", default="0.0.0.0", help="Host (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8088, help="Porta (default: 8088)")
    args = parser.parse_args()

    sim = MesaSimulator()
    await sim.start(host=args.host, port=args.port)


if __name__ == "__main__":
    asyncio.run(main())
