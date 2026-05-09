"""Fixtures compartilhadas para todos os testes."""

import asyncio

import pytest
import websockets

from duonn.simulator import MesaSimulator


@pytest.fixture
def simulator():
    """Instância do simulador sem iniciar o servidor WS."""
    return MesaSimulator()


@pytest.fixture
async def running_simulator():
    """Simulador rodando em background numa porta livre para testes."""
    sim = MesaSimulator()
    port = 18088

    server = await websockets.serve(sim.handle_connection, "127.0.0.1", port)
    sim._heartbeat_task = asyncio.create_task(sim._heartbeat_loop())

    yield sim, port

    sim._heartbeat_task.cancel()
    server.close()
    await server.wait_closed()
