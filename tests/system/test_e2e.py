"""
Testes de sistema (end-to-end).

Fluxo completo: DuonnAxios (cliente Python) -> Simulador -> verificação de estado.
Simula o mesmo caminho que o servidor faria ao receber comandos do browser.
"""

import asyncio
import struct

import pytest
import websockets

from duonn.axios import DuonnAxios
from duonn.protocol import (
    FADER_PARAMS, MUTE_PARAMS, FADER_UNITY,
    MASTER_L_FADER_PARAM, MASTER_R_FADER_PARAM,
    METER_PARAMS_CH,
)
from duonn.simulator import MesaSimulator

pytestmark = pytest.mark.system

SIM_PORT = 38088


@pytest.fixture
async def e2e_env():
    """Ambiente E2E: simulador + cliente DuonnAxios conectados."""
    sim = MesaSimulator()
    server = await websockets.serve(sim.handle_connection, "127.0.0.1", SIM_PORT)
    sim._heartbeat_task = asyncio.create_task(sim._heartbeat_loop())

    client = DuonnAxios(ip="127.0.0.1", port=SIM_PORT)
    await client.connect()
    await asyncio.sleep(0.5)

    yield sim, client

    await client.disconnect()
    sim._heartbeat_task.cancel()
    server.close()
    await server.wait_closed()


class TestFluxoCompleto:
    """Testes do fluxo completo cliente -> simulador."""

    async def test_handshake_device_info(self, e2e_env):
        sim, client = e2e_env
        assert client._device_name == "AXIOS16E-SIM"

    async def test_set_fader_e_verificar(self, e2e_env):
        sim, client = e2e_env
        await client.set_fader(1, 800)
        await asyncio.sleep(0.2)
        assert sim.params[FADER_PARAMS[1]] == 800
        assert client._param_values.get(FADER_PARAMS[1]) == 800

    async def test_mute_unmute(self, e2e_env):
        sim, client = e2e_env
        await client.mute(3, True)
        await asyncio.sleep(0.2)
        assert sim.params[MUTE_PARAMS[3]] == 0

        await client.unmute(3)
        await asyncio.sleep(0.2)
        assert sim.params[MUTE_PARAMS[3]] == 1

    async def test_toggle_mute(self, e2e_env):
        sim, client = e2e_env
        initial = client._param_values.get(MUTE_PARAMS[1], 1)

        val = await client.get_param(MUTE_PARAMS[1])
        await asyncio.sleep(0.2)

        await client.toggle_mute(1)
        await asyncio.sleep(0.2)
        assert sim.params[MUTE_PARAMS[1]] != initial

    async def test_set_fader_clamp(self, e2e_env):
        """Fader é limitado entre 0 e FADER_MAX."""
        sim, client = e2e_env
        await client.set_fader(1, 99999)
        await asyncio.sleep(0.2)
        assert sim.params[FADER_PARAMS[1]] <= 1300

        await client.set_fader(1, -50)
        await asyncio.sleep(0.2)
        assert sim.params[FADER_PARAMS[1]] == 0

    async def test_get_meters(self, e2e_env):
        sim, client = e2e_env
        meters = await client.get_meters()
        assert len(meters) > 0
        for pid in METER_PARAMS_CH:
            assert pid in meters

    async def test_get_scene_names(self, e2e_env):
        sim, client = e2e_env
        scenes = await client.get_scene_names()
        assert len(scenes) > 0
        for idx, name in scenes.items():
            assert isinstance(name, str)
            assert len(name) > 0

    async def test_set_layer(self, e2e_env):
        sim, client = e2e_env
        await client.set_layer(2)
        await asyncio.sleep(0.2)

    async def test_multiplos_faders_sequenciais(self, e2e_env):
        """Setar vários faders em sequência."""
        sim, client = e2e_env
        for ch in range(1, 9):
            value = ch * 100
            await client.set_fader(ch, value)
            await asyncio.sleep(0.05)

        await asyncio.sleep(0.3)
        for ch in range(1, 9):
            assert sim.params[FADER_PARAMS[ch]] == ch * 100

    async def test_get_device_info(self, e2e_env):
        sim, client = e2e_env
        info = await client.get_device_info()
        assert info["device_name"] == "AXIOS16E-SIM"
        assert "sim" in info["firmware_version"].lower()
