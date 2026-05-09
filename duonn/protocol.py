"""
Protocolo binario da Duonn Axios 16E.

Formato do pacote:
  0x80 [LEN] [CMD] [DATA...] [CRC16-MODBUS]

- 0x80: byte inicial fixo
- LEN: comprimento do restante (CMD + DATA + CRC)
- CMD: byte de comando
- DATA: dados de tamanho variavel
- CRC16: checksum MODBUS sobre o pacote completo (incluindo 0x80 e LEN)
"""

import struct

# -- Comandos do protocolo --
CMD_DEVICE_INFO = 0x00
CMD_INIT = 0x01
CMD_SET_PARAM = 0x03
CMD_SCENE_NAME = 0x04
CMD_BULK_PARAMS = 0x06
CMD_ACK_SYNC = 0x2E
CMD_TEXT_CMD = 0x39
CMD_HEARTBEAT = 0x71

# -- Faixa de valores --
FADER_MIN = 0
FADER_MAX = 1300
FADER_UNITY = 1200  # 0dB

# -- Parametros de canais de entrada (Layer principal) --
# Espacamento entre canais: 0x3E (62). Mute = base, Fader = base + 2.
FADER_PARAMS = {
    1: 0x004C, 2: 0x008A, 3: 0x00C8, 4: 0x0106,
    5: 0x0144, 6: 0x0182, 7: 0x01C0, 8: 0x01FE,
    9: 0x023C, 10: 0x027A, 11: 0x02B8, 12: 0x02F6,
    13: 0x0334, 14: 0x0372, 15: 0x03B0, 16: 0x03EE,
}

MUTE_PARAMS = {
    1: 0x004A, 2: 0x0088, 3: 0x00C6, 4: 0x0104,
    5: 0x0142, 6: 0x0180, 7: 0x01BE, 8: 0x01FC,
    9: 0x023A, 10: 0x0278, 11: 0x02B6, 12: 0x02F4,
    13: 0x0332, 14: 0x0370, 15: 0x03AE, 16: 0x03EC,
}

# Master L e R
MASTER_L_FADER_PARAM = 0x09F4
MASTER_L_MUTE_PARAM = 0x09F6
MASTER_R_FADER_PARAM = 0x0A61
MASTER_R_MUTE_PARAM = 0x0A63

# Meters (VU meters em tempo real)
METER_PARAMS_CH = [0x0002, 0x0003, 0x0004, 0x0005,
                   0x0006, 0x0007, 0x0008, 0x0009, 0x000E]
METER_PARAMS_BUS = [0x0029, 0x002A, 0x002B, 0x002C,
                    0x002D, 0x002E, 0x002F]


def crc16_modbus(data: bytes) -> int:
    """Calcula CRC16-MODBUS sobre os dados."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc


def build_packet(cmd: int, data: bytes = b"") -> bytes:
    """Monta um pacote completo com header, length, comando, dados e CRC."""
    length = 1 + len(data) + 2  # CMD + DATA + CRC
    packet_without_crc = bytes([0x80, length, cmd]) + data
    crc = crc16_modbus(packet_without_crc)
    return packet_without_crc + struct.pack(">H", crc)


def parse_packet(raw: bytes) -> dict:
    """Analisa um pacote recebido e retorna seus componentes."""
    if len(raw) < 4 or raw[0] != 0x80:
        return {"valid": False, "error": "Pacote invalido"}

    length = raw[1]
    cmd = raw[2]
    data = raw[3:-2]
    received_crc = struct.unpack(">H", raw[-2:])[0]
    calculated_crc = crc16_modbus(raw[:-2])

    return {
        "valid": received_crc == calculated_crc,
        "cmd": cmd,
        "data": data,
        "length": length,
        "crc_ok": received_crc == calculated_crc,
    }


# -- Construtores de comandos especificos --

def cmd_set_param(param_id: int, value: int) -> bytes:
    """CMD 0x03: Define um parametro individual."""
    data = struct.pack(">HH", param_id, value)
    return build_packet(CMD_SET_PARAM, data)


def cmd_get_param(param_id: int) -> bytes:
    """CMD 0x06: Solicita o valor de um parametro."""
    data = struct.pack(">H", param_id)
    return build_packet(CMD_BULK_PARAMS, data)


def cmd_get_params(param_ids: list[int]) -> bytes:
    """CMD 0x06: Solicita valores de multiplos parametros."""
    data = b"".join(struct.pack(">H", pid) for pid in param_ids)
    return build_packet(CMD_BULK_PARAMS, data)


def cmd_text(text: str) -> bytes:
    """CMD 0x39: Envia um comando de texto."""
    data = text.encode("ascii")
    return build_packet(CMD_TEXT_CMD, data)


def cmd_get_scene_name(index: int) -> bytes:
    """CMD 0x04: Solicita o nome de uma cena."""
    data = bytes([index])
    return build_packet(CMD_SCENE_NAME, data)


def cmd_get_device_info() -> bytes:
    """CMD 0x00: Solicita informacoes do dispositivo."""
    data = struct.pack(">H", 0x0000)
    return build_packet(CMD_DEVICE_INFO, data)


# -- Parsers de resposta --

def parse_param_response(data: bytes) -> dict[int, int]:
    """Analisa resposta de parametros (CMD 0x06). Retorna {param_id: value}."""
    result = {}
    i = 0
    while i + 3 < len(data):
        param_id = struct.unpack(">H", data[i:i+2])[0]
        value = struct.unpack(">H", data[i+2:i+4])[0]
        result[param_id] = value
        i += 4
    return result


def parse_text_response(data: bytes) -> str:
    """Analisa resposta de texto (CMD 0x39)."""
    return data.decode("ascii", errors="replace")


def parse_scene_response(data: bytes) -> tuple[int, str]:
    """Analisa resposta de cena (CMD 0x04). Retorna (index, name)."""
    if len(data) < 1:
        return (0, "")
    index = data[0]
    name = data[1:].decode("ascii", errors="replace").rstrip("\x00")
    return (index, name)
