"""
Cliente de controle para a mesa de som digital Duonn Axios 16E.

Conecta-se via WebSocket na porta 8088 e permite controlar
faders, mutes, EQ, cenas e ler meters em tempo real.
"""

import asyncio
import struct
from typing import Callable, Optional

import websockets
from websockets.asyncio.client import ClientConnection

from duonn.protocol import (
    CMD_BULK_PARAMS, CMD_DEVICE_INFO, CMD_HEARTBEAT, CMD_SCENE_NAME,
    CMD_SET_PARAM, CMD_TEXT_CMD,
    FADER_MAX, FADER_MIN, FADER_PARAMS, METER_PARAMS_BUS, METER_PARAMS_CH,
    MUTE_PARAMS, MASTER_L_FADER_PARAM, MASTER_L_MUTE_PARAM,
    MASTER_R_FADER_PARAM, MASTER_R_MUTE_PARAM,
    build_packet, cmd_get_device_info, cmd_get_param, cmd_get_params,
    cmd_get_scene_name, cmd_set_param, cmd_text,
    parse_packet, parse_param_response, parse_scene_response,
    parse_text_response,
)


class DuonnAxios:
    """Cliente de controle para a Duonn Axios 16E."""

    def __init__(self, ip: str = "172.14.52.1", port: int = 8088):
        self.ip = ip
        self.port = port
        self.uri = f"ws://{ip}:{port}/"
        self.ws: Optional[ClientConnection] = None
        self._running = False
        self._listeners: list[Callable] = []
        self._meter_callback: Optional[Callable] = None
        self._param_values: dict[int, int] = {}
        self._device_name: str = ""
        self._fw_version: str = ""
        self._scenes: dict[int, str] = {}

    async def connect(self):
        """Conecta ao WebSocket da mesa."""
        print(f"Conectando em {self.uri} ...")
        self.ws = await websockets.connect(
            self.uri, max_size=None,
            ping_interval=None, ping_timeout=None,
        )
        self._running = True
        asyncio.create_task(self._receive_loop())
        print(f"Conectado!")

        await self._init_handshake()

    async def disconnect(self):
        """Desconecta da mesa."""
        self._running = False
        if self.ws:
            await self.ws.close()
            self.ws = None
        print("Desconectado.")

    async def _send(self, data: bytes):
        """Envia dados brutos pelo WebSocket."""
        if self.ws:
            await self.ws.send(data)

    async def _receive_loop(self):
        """Loop de recebimento de mensagens da mesa."""
        try:
            async for message in self.ws:
                if isinstance(message, bytes):
                    self._handle_message(message)
        except websockets.ConnectionClosed:
            print("Conexao fechada pela mesa.")
            self._running = False

    def _handle_message(self, raw: bytes):
        """Processa uma mensagem recebida da mesa."""
        parsed = parse_packet(raw)
        if not parsed["valid"]:
            return

        cmd = parsed["cmd"]
        data = parsed["data"]

        if cmd == CMD_BULK_PARAMS:
            params = parse_param_response(data)
            self._param_values.update(params)
            if self._meter_callback:
                meter_params = set(METER_PARAMS_CH + METER_PARAMS_BUS)
                meter_data = {k: v for k, v in params.items() if k in meter_params}
                if meter_data:
                    self._meter_callback(meter_data)

        elif cmd == CMD_SET_PARAM:
            if len(data) >= 4:
                param_id = struct.unpack(">H", data[0:2])[0]
                value = struct.unpack(">H", data[2:4])[0]
                self._param_values[param_id] = value

        elif cmd == CMD_TEXT_CMD:
            text = parse_text_response(data)
            self._parse_text_info(text)

        elif cmd == CMD_SCENE_NAME:
            index, name = parse_scene_response(data)
            if name:
                self._scenes[index] = name

        elif cmd == CMD_DEVICE_INFO:
            try:
                text_part = data[4:].decode("ascii", errors="replace").rstrip("\x00")
                if text_part:
                    self._device_name = text_part
            except Exception:
                pass

        for listener in self._listeners:
            listener(cmd, data)

    def _parse_text_info(self, text: str):
        """Extrai informacoes de respostas de texto."""
        for line in text.split("\n"):
            if "=" in line:
                key, _, value = line.partition("=")
                key = key.strip()
                value = value.strip()
                if key == "DEVNAME":
                    self._device_name = value
                elif key == "FW_VER":
                    self._fw_version = value

    async def _init_handshake(self):
        """Handshake inicial com a mesa."""
        await self._send(cmd_get_device_info())
        await self._send(cmd_text("DEVNAME=\nFW_VER=\nFW_BUILD="))
        await asyncio.sleep(0.3)

    # ========== API de Controle ==========

    async def set_fader(self, channel: int, value: int):
        """
        Define o nivel do fader de um canal.

        Args:
            channel: Numero do canal (1-9 mapeados, ou ID direto do parametro)
            value: Nivel do fader (0 a 1200, onde 1200 = 0dB)
        """
        value = max(FADER_MIN, min(FADER_MAX, value))
        if channel in FADER_PARAMS:
            param_id = FADER_PARAMS[channel]
        else:
            param_id = channel
        await self._send(cmd_set_param(param_id, value))

    async def set_fader_db(self, channel: int, db: float):
        """
        Define o fader em dB (aproximado).
        0dB = 1200, -inf = 0. Escala linear simplificada.
        """
        if db <= -60:
            value = 0
        else:
            value = int((db + 60) * (1200 / 60))
            value = max(0, min(1200, value))
        await self.set_fader(channel, value)

    async def mute(self, channel: int, state: bool = True):
        """
        Muta ou desmuta um canal.

        Args:
            channel: Numero do canal
            state: True para mutar, False para desmutar
        """
        if channel in MUTE_PARAMS:
            param_id = MUTE_PARAMS[channel]
        else:
            param_id = channel
        await self._send(cmd_set_param(param_id, 0 if state else 1))

    async def unmute(self, channel: int):
        """Desmuta um canal."""
        await self.mute(channel, False)

    async def toggle_mute(self, channel: int):
        """Alterna o estado do mute de um canal."""
        if channel in MUTE_PARAMS:
            param_id = MUTE_PARAMS[channel]
        else:
            param_id = channel
        current = self._param_values.get(param_id, 0)
        await self.mute(channel, current == 1)

    async def get_param(self, param_id: int) -> Optional[int]:
        """Le o valor de um parametro da mesa."""
        await self._send(cmd_get_param(param_id))
        await asyncio.sleep(0.1)
        return self._param_values.get(param_id)

    async def set_param(self, param_id: int, value: int):
        """Define um parametro generico da mesa."""
        await self._send(cmd_set_param(param_id, value))

    async def get_meters(self) -> dict[int, int]:
        """Le os niveis dos meters (VU meters) de todos os canais."""
        all_meters = METER_PARAMS_CH + METER_PARAMS_BUS
        await self._send(cmd_get_params(all_meters))
        await asyncio.sleep(0.1)
        return {pid: self._param_values.get(pid, 0) for pid in all_meters}

    async def get_scene_names(self) -> dict[int, str]:
        """Le os nomes de todas as 16 cenas."""
        for i in range(1, 17):
            await self._send(cmd_get_scene_name(i))
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.3)
        return dict(self._scenes)

    async def get_device_info(self) -> dict:
        """Retorna informacoes do dispositivo."""
        await self._send(cmd_text("DEVNAME=\nFW_VER=\nFW_BUILD="))
        await asyncio.sleep(0.3)
        return {
            "device_name": self._device_name,
            "firmware_version": self._fw_version,
        }

    async def set_layer(self, layer: int):
        """Troca a layer/camada ativa."""
        await self._send(cmd_text(f"LAYER={layer}"))

    def on_message(self, callback: Callable):
        """Registra um callback para todas as mensagens recebidas."""
        self._listeners.append(callback)

    def on_meters(self, callback: Callable):
        """Registra um callback para atualizacoes de meters."""
        self._meter_callback = callback

    @property
    def connected(self) -> bool:
        return self._running and self.ws is not None
