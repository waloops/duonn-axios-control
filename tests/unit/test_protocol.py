"""Testes unitários do protocolo binário da Duonn Axios 16E."""

import struct

import pytest

from duonn.protocol import (
    CMD_BULK_PARAMS,
    CMD_DEVICE_INFO,
    CMD_SCENE_NAME,
    CMD_SET_PARAM,
    CMD_TEXT_CMD,
    FADER_MAX,
    FADER_MIN,
    FADER_PARAMS,
    FADER_UNITY,
    MASTER_L_FADER_PARAM,
    MASTER_L_MUTE_PARAM,
    MASTER_R_FADER_PARAM,
    MASTER_R_MUTE_PARAM,
    METER_PARAMS_BUS,
    METER_PARAMS_CH,
    MUTE_PARAMS,
    build_packet,
    cmd_get_device_info,
    cmd_get_param,
    cmd_get_params,
    cmd_get_scene_name,
    cmd_set_param,
    cmd_text,
    crc16_modbus,
    parse_packet,
    parse_param_response,
    parse_scene_response,
    parse_text_response,
)

pytestmark = pytest.mark.unit


class TestCRC16Modbus:
    """Testes do cálculo CRC16-MODBUS."""

    def test_crc_bytes_conhecidos(self):
        data = bytes([0x80, 0x05, 0x06, 0x00, 0x01])
        crc = crc16_modbus(data)
        assert crc == struct.unpack(">H", bytes.fromhex("d304"))[0]

    def test_crc_vazio(self):
        crc = crc16_modbus(b"")
        assert crc == 0xFFFF

    def test_crc_um_byte(self):
        crc = crc16_modbus(b"\x00")
        assert isinstance(crc, int)
        assert 0 <= crc <= 0xFFFF

    def test_crc_determinismo(self):
        data = b"DUONN_AXIOS"
        assert crc16_modbus(data) == crc16_modbus(data)

    def test_crc_dados_diferentes(self):
        assert crc16_modbus(b"\x01") != crc16_modbus(b"\x02")

    def test_crc_pacote_real_set_param(self):
        """Valida CRC com pacote real capturado: SET_PARAM 0x0C75 = 0x0001."""
        raw = bytes.fromhex("8007030c750001350c")
        payload = raw[:-2]
        expected_crc = struct.unpack(">H", raw[-2:])[0]
        assert crc16_modbus(payload) == expected_crc

    def test_crc_pacote_real_bulk(self):
        """Valida CRC com pacote real capturado: BULK read param 0x0001."""
        raw = bytes.fromhex("8005060001d304")
        payload = raw[:-2]
        expected_crc = struct.unpack(">H", raw[-2:])[0]
        assert crc16_modbus(payload) == expected_crc


class TestBuildPacket:
    """Testes da montagem de pacotes."""

    def test_estrutura_basica(self):
        pkt = build_packet(0x03, b"\x00\x01\x00\x02")
        assert pkt[0] == 0x80
        assert pkt[2] == 0x03
        assert pkt[3:7] == b"\x00\x01\x00\x02"

    def test_length_correto(self):
        data = b"\xAA\xBB"
        pkt = build_packet(0x06, data)
        expected_len = 1 + len(data) + 2  # CMD + DATA + CRC
        assert pkt[1] == expected_len

    def test_crc_integrado(self):
        pkt = build_packet(0x06, b"\x00\x01")
        payload = pkt[:-2]
        crc_in_pkt = struct.unpack(">H", pkt[-2:])[0]
        assert crc16_modbus(payload) == crc_in_pkt

    def test_sem_dados(self):
        pkt = build_packet(0x71)
        assert pkt[0] == 0x80
        assert pkt[1] == 3  # CMD + CRC(2)
        assert pkt[2] == 0x71

    def test_tamanho_total(self):
        data = bytes(10)
        pkt = build_packet(0x06, data)
        assert len(pkt) == 2 + 1 + len(data) + 2  # header(2) + CMD + DATA + CRC


class TestParsePacket:
    """Testes do parsing de pacotes."""

    def test_pacote_valido_roundtrip(self):
        original = build_packet(CMD_SET_PARAM, struct.pack(">HH", 0x004C, 1200))
        parsed = parse_packet(original)
        assert parsed["valid"] is True
        assert parsed["cmd"] == CMD_SET_PARAM
        assert parsed["crc_ok"] is True

    def test_pacote_curto_demais(self):
        parsed = parse_packet(b"\x80\x03")
        assert parsed["valid"] is False

    def test_header_invalido(self):
        parsed = parse_packet(b"\x00\x05\x03\x00\x01\xFF\xFF")
        assert parsed["valid"] is False

    def test_crc_corrompido(self):
        pkt = build_packet(CMD_SET_PARAM, struct.pack(">HH", 0x004C, 1200))
        corrupted = pkt[:-1] + bytes([(pkt[-1] + 1) % 256])
        parsed = parse_packet(corrupted)
        assert parsed["valid"] is False
        assert parsed["crc_ok"] is False

    def test_extrai_dados_corretos(self):
        data = struct.pack(">HH", 0x1234, 0x5678)
        pkt = build_packet(CMD_SET_PARAM, data)
        parsed = parse_packet(pkt)
        assert parsed["data"] == data

    def test_pacote_vazio(self):
        parsed = parse_packet(b"")
        assert parsed["valid"] is False

    def test_pacote_real_bulk_response(self):
        """Parse de resposta BULK real: param 0x0001 = 0x0000."""
        raw = bytes.fromhex("80070600010000bf42")
        parsed = parse_packet(raw)
        assert parsed["valid"] is True
        assert parsed["cmd"] == CMD_BULK_PARAMS


class TestCommandBuilders:
    """Testes dos construtores de comandos específicos."""

    def test_cmd_set_param(self):
        pkt = cmd_set_param(0x004C, 1200)
        parsed = parse_packet(pkt)
        assert parsed["valid"]
        assert parsed["cmd"] == CMD_SET_PARAM
        pid, val = struct.unpack(">HH", parsed["data"])
        assert pid == 0x004C
        assert val == 1200

    def test_cmd_get_param(self):
        pkt = cmd_get_param(0x004C)
        parsed = parse_packet(pkt)
        assert parsed["valid"]
        assert parsed["cmd"] == CMD_BULK_PARAMS
        pid = struct.unpack(">H", parsed["data"])[0]
        assert pid == 0x004C

    def test_cmd_get_params_multiplos(self):
        ids = [0x004C, 0x008A, 0x00C8]
        pkt = cmd_get_params(ids)
        parsed = parse_packet(pkt)
        assert parsed["valid"]
        assert parsed["cmd"] == CMD_BULK_PARAMS
        assert len(parsed["data"]) == 6  # 3 * 2 bytes

    def test_cmd_text(self):
        pkt = cmd_text("DEVNAME=\nFW_VER=")
        parsed = parse_packet(pkt)
        assert parsed["valid"]
        assert parsed["cmd"] == CMD_TEXT_CMD
        text = parsed["data"].decode("ascii")
        assert "DEVNAME=" in text
        assert "FW_VER=" in text

    def test_cmd_get_scene_name(self):
        pkt = cmd_get_scene_name(5)
        parsed = parse_packet(pkt)
        assert parsed["valid"]
        assert parsed["cmd"] == CMD_SCENE_NAME
        assert parsed["data"] == bytes([5])

    def test_cmd_get_device_info(self):
        pkt = cmd_get_device_info()
        parsed = parse_packet(pkt)
        assert parsed["valid"]
        assert parsed["cmd"] == CMD_DEVICE_INFO


class TestResponseParsers:
    """Testes dos parsers de resposta."""

    def test_parse_param_response_single(self):
        data = struct.pack(">HH", 0x004C, 1200)
        result = parse_param_response(data)
        assert result == {0x004C: 1200}

    def test_parse_param_response_multiple(self):
        data = struct.pack(">HHHH", 0x004C, 1200, 0x008A, 800)
        result = parse_param_response(data)
        assert result == {0x004C: 1200, 0x008A: 800}

    def test_parse_param_response_vazio(self):
        result = parse_param_response(b"")
        assert result == {}

    def test_parse_param_response_incompleto(self):
        """Dados com bytes sobrando que não formam par completo."""
        data = struct.pack(">HH", 0x004C, 1200) + b"\xFF"
        result = parse_param_response(data)
        assert result == {0x004C: 1200}

    def test_parse_text_response(self):
        data = "DEVNAME=AXIOS16E\nFW_VER=2.1.0".encode("ascii")
        result = parse_text_response(data)
        assert "DEVNAME=AXIOS16E" in result
        assert "FW_VER=2.1.0" in result

    def test_parse_scene_response(self):
        name = "Minha Cena"
        data = bytes([3]) + name.encode("ascii") + b"\x00"
        idx, parsed_name = parse_scene_response(data)
        assert idx == 3
        assert parsed_name == name

    def test_parse_scene_response_vazia(self):
        idx, name = parse_scene_response(b"")
        assert idx == 0
        assert name == ""

    def test_parse_scene_response_sem_nome(self):
        idx, name = parse_scene_response(bytes([7]))
        assert idx == 7
        assert name == ""


class TestParameterMappings:
    """Testes dos mapeamentos de parâmetros."""

    def test_fader_params_16_canais(self):
        assert len(FADER_PARAMS) == 16
        for ch in range(1, 17):
            assert ch in FADER_PARAMS

    def test_mute_params_16_canais(self):
        assert len(MUTE_PARAMS) == 16
        for ch in range(1, 17):
            assert ch in MUTE_PARAMS

    def test_fader_mute_ids_diferentes(self):
        for ch in range(1, 17):
            assert FADER_PARAMS[ch] != MUTE_PARAMS[ch]

    def test_master_params_existem(self):
        assert MASTER_L_FADER_PARAM == 0x09F4
        assert MASTER_R_FADER_PARAM == 0x0A61
        assert MASTER_L_MUTE_PARAM == 0x09F6
        assert MASTER_R_MUTE_PARAM == 0x0A63

    def test_meter_params_existem(self):
        assert len(METER_PARAMS_CH) > 0
        assert len(METER_PARAMS_BUS) > 0

    def test_constantes_fader(self):
        assert FADER_MIN == 0
        assert FADER_MAX == 1300
        assert FADER_UNITY == 1200
        assert FADER_MIN < FADER_UNITY < FADER_MAX

    def test_ids_unicos(self):
        all_ids = (
            list(FADER_PARAMS.values())
            + list(MUTE_PARAMS.values())
            + [MASTER_L_FADER_PARAM, MASTER_R_FADER_PARAM,
               MASTER_L_MUTE_PARAM, MASTER_R_MUTE_PARAM]
            + METER_PARAMS_CH
            + METER_PARAMS_BUS
        )
        assert len(all_ids) == len(set(all_ids))
