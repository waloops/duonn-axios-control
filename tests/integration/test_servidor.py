"""Testes de integração do servidor FastAPI com o simulador."""

import asyncio
import json
import os
import struct

import pytest
import websockets
from httpx import ASGITransport, AsyncClient

from duonn.protocol import (
    FADER_PARAMS, MUTE_PARAMS, FADER_UNITY,
    MASTER_L_FADER_PARAM, MASTER_R_FADER_PARAM,
    build_packet, CMD_BULK_PARAMS, CMD_SET_PARAM,
    parse_packet, parse_param_response,
)
from duonn.simulator import MesaSimulator

pytestmark = pytest.mark.integration


@pytest.fixture
async def mesa_sim():
    """Simulador da mesa rodando em background."""
    sim = MesaSimulator()
    server = await websockets.serve(sim.handle_connection, "127.0.0.1", 28088)
    sim._heartbeat_task = asyncio.create_task(sim._heartbeat_loop())
    yield sim
    sim._heartbeat_task.cancel()
    server.close()
    await server.wait_closed()


@pytest.fixture
async def app_with_sim(mesa_sim):
    """App FastAPI configurada para usar o simulador."""
    os.environ["MESA_HOST"] = "127.0.0.1"
    os.environ["MESA_PORT"] = "28088"

    import importlib
    import servidor as srv_module
    importlib.reload(srv_module)

    yield srv_module

    os.environ.pop("MESA_HOST", None)
    os.environ.pop("MESA_PORT", None)


class TestHTTPEndpoints:
    """Testes dos endpoints HTTP do servidor."""

    async def test_pagina_inicial(self, app_with_sim):
        transport = ASGITransport(app=app_with_sim.app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/")
            assert response.status_code == 200
            assert "text/html" in response.headers["content-type"]
            assert "Duonn" in response.text or "mixer" in response.text.lower() or "<html" in response.text.lower()


class TestSimuladorConexao:
    """Testes da conexão direta com o simulador via WebSocket."""

    async def test_conexao_ws_simulador(self, mesa_sim):
        async with websockets.connect("ws://127.0.0.1:28088/") as ws:
            pkt = build_packet(0x00, struct.pack(">H", 0x0000))
            await ws.send(pkt)
            resp = await asyncio.wait_for(ws.recv(), timeout=2.0)
            parsed = parse_packet(resp)
            assert parsed["valid"]
            assert b"AXIOS16E-SIM" in parsed["data"]

    async def test_set_fader_simulador(self, mesa_sim):
        async with websockets.connect("ws://127.0.0.1:28088/") as ws:
            pkt = build_packet(CMD_SET_PARAM, struct.pack(">HH", FADER_PARAMS[1], 800))
            await ws.send(pkt)
            resp = await asyncio.wait_for(ws.recv(), timeout=2.0)
            parsed = parse_packet(resp)
            assert parsed["valid"]
            assert parsed["cmd"] == CMD_SET_PARAM
            pid, val = struct.unpack(">HH", parsed["data"][:4])
            assert pid == FADER_PARAMS[1]
            assert val == 800
        assert mesa_sim.params[FADER_PARAMS[1]] == 800

    async def test_bulk_params_simulador(self, mesa_sim):
        ids = [FADER_PARAMS[1], FADER_PARAMS[2], MUTE_PARAMS[1]]
        data = b"".join(struct.pack(">H", pid) for pid in ids)
        async with websockets.connect("ws://127.0.0.1:28088/") as ws:
            await ws.send(build_packet(CMD_BULK_PARAMS, data))
            resp = await asyncio.wait_for(ws.recv(), timeout=2.0)
            parsed = parse_packet(resp)
            assert parsed["valid"]
            params = parse_param_response(parsed["data"])
            assert FADER_PARAMS[1] in params
            assert FADER_PARAMS[2] in params
            assert MUTE_PARAMS[1] in params
            assert params[FADER_PARAMS[1]] == FADER_UNITY

    async def test_mute_canal(self, mesa_sim):
        """Mutar canal 1 e verificar que o estado foi atualizado."""
        async with websockets.connect("ws://127.0.0.1:28088/") as ws:
            pkt = build_packet(CMD_SET_PARAM, struct.pack(">HH", MUTE_PARAMS[1], 0))
            await ws.send(pkt)
            await asyncio.wait_for(ws.recv(), timeout=2.0)
        assert mesa_sim.params[MUTE_PARAMS[1]] == 0

    async def test_scene_name(self, mesa_sim):
        async with websockets.connect("ws://127.0.0.1:28088/") as ws:
            pkt = build_packet(0x04, bytes([3]))
            await ws.send(pkt)
            resp = await asyncio.wait_for(ws.recv(), timeout=2.0)
            parsed = parse_packet(resp)
            assert parsed["valid"]
            assert parsed["data"][0] == 3
            name = parsed["data"][1:].decode("ascii").rstrip("\x00")
            assert "Cena" in name

    async def test_multiplos_clientes(self, mesa_sim):
        """Dois clientes conectados simultaneamente."""
        async with websockets.connect("ws://127.0.0.1:28088/") as ws1:
            async with websockets.connect("ws://127.0.0.1:28088/") as ws2:
                pkt = build_packet(CMD_SET_PARAM, struct.pack(">HH", FADER_PARAMS[5], 600))
                await ws1.send(pkt)
                resp1 = await asyncio.wait_for(ws1.recv(), timeout=2.0)
                assert parse_packet(resp1)["valid"]

                pkt2 = build_packet(CMD_SET_PARAM, struct.pack(">HH", FADER_PARAMS[6], 700))
                await ws2.send(pkt2)
                resp2 = await asyncio.wait_for(ws2.recv(), timeout=2.0)
                assert parse_packet(resp2)["valid"]

        assert mesa_sim.params[FADER_PARAMS[5]] == 600
        assert mesa_sim.params[FADER_PARAMS[6]] == 700
