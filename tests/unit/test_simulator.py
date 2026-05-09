"""Testes unitários do simulador da mesa."""

import struct
import pytest

from duonn.protocol import (
    CMD_DEVICE_INFO, CMD_SET_PARAM, CMD_SCENE_NAME,
    CMD_BULK_PARAMS, CMD_TEXT_CMD, CMD_HEARTBEAT,
    FADER_PARAMS, MUTE_PARAMS, FADER_UNITY,
    MASTER_L_FADER_PARAM, MASTER_R_FADER_PARAM,
    METER_PARAMS_CH, METER_PARAMS_BUS,
    build_packet, parse_packet, parse_param_response,
)
from duonn.simulator import MesaSimulator

pytestmark = pytest.mark.unit


class TestSimulatorState:
    """Testes do estado inicial do simulador."""

    def test_faders_inicializados(self, simulator):
        for ch in range(1, 17):
            pid = FADER_PARAMS[ch]
            assert simulator.params[pid] == FADER_UNITY

    def test_masters_inicializados(self, simulator):
        assert simulator.params[MASTER_L_FADER_PARAM] == FADER_UNITY
        assert simulator.params[MASTER_R_FADER_PARAM] == FADER_UNITY

    def test_mutes_desmutados(self, simulator):
        for ch in range(1, 17):
            pid = MUTE_PARAMS[ch]
            assert simulator.params[pid] == 1

    def test_meters_zerados(self, simulator):
        for pid in METER_PARAMS_CH + METER_PARAMS_BUS:
            assert pid in simulator.params

    def test_16_cenas_criadas(self, simulator):
        assert len(simulator.scenes) == 16
        for i in range(1, 17):
            assert i in simulator.scenes


class TestSimulatorProtocol:
    """Testes do simulador respondendo ao protocolo."""

    def test_device_info(self, simulator):
        pkt = build_packet(CMD_DEVICE_INFO, struct.pack(">H", 0x0000))
        responses = simulator._handle_packet(pkt)
        assert len(responses) == 1
        parsed = parse_packet(responses[0])
        assert parsed["valid"]
        assert parsed["cmd"] == CMD_DEVICE_INFO
        assert b"AXIOS16E-SIM" in parsed["data"]

    def test_set_param_echo(self, simulator):
        pkt = build_packet(CMD_SET_PARAM, struct.pack(">HH", 0x004C, 900))
        responses = simulator._handle_packet(pkt)
        assert len(responses) == 1
        parsed = parse_packet(responses[0])
        assert parsed["valid"]
        assert parsed["cmd"] == CMD_SET_PARAM
        pid, val = struct.unpack(">HH", parsed["data"][:4])
        assert pid == 0x004C
        assert val == 900

    def test_set_param_atualiza_estado(self, simulator):
        pkt = build_packet(CMD_SET_PARAM, struct.pack(">HH", 0x004C, 500))
        simulator._handle_packet(pkt)
        assert simulator.params[0x004C] == 500

    def test_bulk_params(self, simulator):
        ids = [FADER_PARAMS[1], FADER_PARAMS[2]]
        data = b"".join(struct.pack(">H", pid) for pid in ids)
        pkt = build_packet(CMD_BULK_PARAMS, data)
        responses = simulator._handle_packet(pkt)
        assert len(responses) == 1
        parsed = parse_packet(responses[0])
        assert parsed["valid"]
        params = parse_param_response(parsed["data"])
        for pid in ids:
            assert pid in params

    def test_scene_name(self, simulator):
        pkt = build_packet(CMD_SCENE_NAME, bytes([5]))
        responses = simulator._handle_packet(pkt)
        assert len(responses) == 1
        parsed = parse_packet(responses[0])
        assert parsed["valid"]
        assert parsed["cmd"] == CMD_SCENE_NAME
        assert parsed["data"][0] == 5

    def test_text_cmd_devname(self, simulator):
        pkt = build_packet(CMD_TEXT_CMD, b"DEVNAME=\nFW_VER=")
        responses = simulator._handle_packet(pkt)
        assert len(responses) == 1
        parsed = parse_packet(responses[0])
        assert parsed["valid"]
        text = parsed["data"].decode("ascii")
        assert "DEVNAME=AXIOS16E-SIM" in text
        assert "FW_VER=" in text

    def test_pacote_invalido_ignorado(self, simulator):
        responses = simulator._handle_packet(b"\xFF\xFF\xFF")
        assert responses == []

    def test_crc_invalido_ignorado(self, simulator):
        pkt = build_packet(CMD_SET_PARAM, struct.pack(">HH", 0x004C, 100))
        corrupted = pkt[:-1] + bytes([(pkt[-1] + 1) % 256])
        responses = simulator._handle_packet(corrupted)
        assert responses == []

    def test_meters_retornam_valores(self, simulator):
        data = b"".join(struct.pack(">H", pid) for pid in METER_PARAMS_CH[:3])
        pkt = build_packet(CMD_BULK_PARAMS, data)
        responses = simulator._handle_packet(pkt)
        parsed = parse_packet(responses[0])
        params = parse_param_response(parsed["data"])
        for pid in METER_PARAMS_CH[:3]:
            assert pid in params
            assert params[pid] >= 0

    def test_heartbeat_build(self, simulator):
        hb = simulator._build_heartbeat()
        parsed = parse_packet(hb)
        assert parsed["valid"]
        assert parsed["cmd"] == CMD_HEARTBEAT
