"""
Analise de checksum do protocolo Duonn Axios 16E.

Cada pacote tem formato: 0x80 [LEN] [CMD] [DATA...] [2 bytes checksum]
Objetivo: descobrir qual algoritmo gera os 2 bytes finais.

Vamos testar CRC16 variantes, XOR, soma, etc.
"""

import struct

MESSAGES = [
    "8005060001d304",
    "800f710006011f0000000000000208bab1",
    "80070600010000bf42",
    "8007030c750001350c",
    "800400002568",
    "8009394c415945523da4cf",
    "80110000e0013a014158494f53313645002767",
    "800a394c415945523d0aa370",
    "8004040125ab",
    "80042e008575",
    "8004040224eb",
    "80042e0145b4",
    "80040403e42a",
    "80042e0244f4",
    "80040404266b",
    "80042e038435",
    "80040405e6aa",
    "80042e044674",
    "80040406e7ea",
    "80042e0586b5",
    "80040407272b",
    "80042e0687f5",
    "80040408236b",
    "80042e074734",
    "80040409e3aa",
    "80042e084374",
    "8004040ae2ea",
    "80042e0983b5",
    "8004040b222b",
    "80042e0a82f5",
    "8005060c76f541",
    "8007030c750000f5cd",
    "8007060c760000f5f1",
    "800506002b0c85",
]


def parse_msg(hex_str):
    raw = bytes.fromhex(hex_str)
    payload = raw[:-2]
    checksum = raw[-2:]
    return payload, checksum


def crc16_generic(data, poly, init, ref_in, ref_out, xor_out):
    crc = init
    for byte in data:
        if ref_in:
            byte = int('{:08b}'.format(byte)[::-1], 2)
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = (crc << 1) ^ poly
            else:
                crc = crc << 1
            crc &= 0xFFFF
    if ref_out:
        crc = int('{:016b}'.format(crc)[::-1], 2)
    return crc ^ xor_out


def crc16_reflected(data, poly, init, xor_out):
    crc = init
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ poly
            else:
                crc >>= 1
            crc &= 0xFFFF
    return crc ^ xor_out


CRC_CONFIGS = {
    "CRC16-CCITT (0xFFFF)": (0x1021, 0xFFFF, False, False, 0x0000),
    "CRC16-CCITT (0x0000)": (0x1021, 0x0000, False, False, 0x0000),
    "CRC16-XMODEM": (0x1021, 0x0000, False, False, 0x0000),
    "CRC16-AUG-CCITT": (0x1021, 0x1D0F, False, False, 0x0000),
    "CRC16-IBM/ARC": (0x8005, 0x0000, True, True, 0x0000),
    "CRC16-MODBUS": (0x8005, 0xFFFF, True, True, 0x0000),
    "CRC16-USB": (0x8005, 0xFFFF, True, True, 0xFFFF),
    "CRC16-MAXIM": (0x8005, 0x0000, True, True, 0xFFFF),
    "CRC16-DNP": (0x3D65, 0x0000, True, True, 0xFFFF),
    "CRC16-BUYPASS": (0x8005, 0x0000, False, False, 0x0000),
    "CRC16-DECT-R": (0x0589, 0x0000, False, False, 0x0001),
    "CRC16-DECT-X": (0x0589, 0x0000, False, False, 0x0000),
    "CRC16-GENIBUS": (0x1021, 0xFFFF, False, False, 0xFFFF),
    "CRC16-KERMIT": (0x1021, 0x0000, True, True, 0x0000),
    "CRC16-X25": (0x1021, 0xFFFF, True, True, 0xFFFF),
    "CRC16-A": (0x1021, 0xC6C6, True, True, 0x0000),
}

REFLECTED_CONFIGS = {
    "CRC16-CCITT-REF (0xFFFF)": (0x8408, 0xFFFF, 0x0000),
    "CRC16-CCITT-REF (0x0000)": (0x8408, 0x0000, 0x0000),
    "CRC16-IBM-REF": (0xA001, 0x0000, 0x0000),
    "CRC16-MODBUS-REF": (0xA001, 0xFFFF, 0x0000),
}


def simple_sum(data):
    return sum(data) & 0xFFFF


def simple_xor(data):
    result = 0
    for b in data:
        result ^= b
    return result & 0xFFFF


def xor_16bit(data):
    result = 0
    for i in range(0, len(data) - 1, 2):
        word = (data[i] << 8) | data[i + 1]
        result ^= word
    if len(data) % 2:
        result ^= data[-1] << 8
    return result


def sum_16bit(data):
    result = 0
    for i in range(0, len(data) - 1, 2):
        word = (data[i] << 8) | data[i + 1]
        result += word
    if len(data) % 2:
        result += data[-1] << 8
    return result & 0xFFFF


def neg_sum_16bit(data):
    return (~sum_16bit(data) + 1) & 0xFFFF


print("=" * 70)
print("ANALISE DE CHECKSUM - Duonn Axios 16E")
print("=" * 70)

parsed = []
for hex_str in MESSAGES:
    payload, checksum = parse_msg(hex_str)
    expected = int.from_bytes(checksum, "big")
    parsed.append((hex_str, payload, expected))

# Test each CRC variant
print("\n--- CRC16 Standard Variants ---")
for name, (poly, init, ref_in, ref_out, xor_out) in CRC_CONFIGS.items():
    matches = 0
    for hex_str, payload, expected in parsed:
        # Try different input ranges
        for start in [0, 1, 2]:
            calc = crc16_generic(payload[start:], poly, init, ref_in, ref_out, xor_out)
            if calc == expected:
                matches += 1
                break
            calc_swapped = ((calc & 0xFF) << 8) | ((calc >> 8) & 0xFF)
            if calc_swapped == expected:
                matches += 1
                break
    if matches > 0:
        print(f"  {name}: {matches}/{len(parsed)} matches")

print("\n--- CRC16 Reflected Variants ---")
for name, (poly, init, xor_out) in REFLECTED_CONFIGS.items():
    matches = 0
    for hex_str, payload, expected in parsed:
        for start in [0, 1, 2]:
            calc = crc16_reflected(payload[start:], poly, init, xor_out)
            if calc == expected:
                matches += 1
                break
            calc_swapped = ((calc & 0xFF) << 8) | ((calc >> 8) & 0xFF)
            if calc_swapped == expected:
                matches += 1
                break
    if matches > 0:
        print(f"  {name}: {matches}/{len(parsed)} matches")

print("\n--- Simple Algorithms ---")
for name, func in [
    ("Sum 8-bit", simple_sum),
    ("XOR 8-bit", simple_xor),
    ("XOR 16-bit", xor_16bit),
    ("Sum 16-bit", sum_16bit),
    ("Neg Sum 16-bit", neg_sum_16bit),
]:
    matches = 0
    for hex_str, payload, expected in parsed:
        for start in [0, 1, 2]:
            calc = func(payload[start:])
            if calc == expected:
                matches += 1
                break
            calc_swapped = ((calc & 0xFF) << 8) | ((calc >> 8) & 0xFF)
            if calc_swapped == expected:
                matches += 1
                break
    if matches > 0:
        print(f"  {name}: {matches}/{len(parsed)} matches")

# Try CRC16 with different polynomial values more broadly
print("\n--- Brute-force common polynomials (init=0x0000, no reflection) ---")
best_poly = 0
best_matches = 0
for poly in [0x1021, 0x8005, 0x0589, 0x3D65, 0xC867, 0x755B, 0xA097,
             0x1DCE, 0x5935, 0x3357, 0x8BB7, 0xA9EB, 0x2F15, 0x6815]:
    for init in [0x0000, 0xFFFF, 0x1D0F, 0xB2AA, 0x89EC]:
        matches = 0
        for hex_str, payload, expected in parsed:
            for start in [0, 1, 2]:
                calc = crc16_generic(payload[start:], poly, init, False, False, 0)
                if calc == expected:
                    matches += 1
                    break
                calc_swapped = ((calc & 0xFF) << 8) | ((calc >> 8) & 0xFF)
                if calc_swapped == expected:
                    matches += 1
                    break
        if matches > best_matches:
            best_matches = matches
            best_poly = poly
            best_init = init
            print(f"  poly=0x{poly:04X} init=0x{init:04X}: {matches}/{len(parsed)} matches")

# Try including/excluding the 0x80 header byte
print("\n--- Testing input ranges more carefully ---")
print("  (trying: full packet, skip 0x80, skip 0x80+LEN, data only)")
for name, (poly, init, ref_in, ref_out, xor_out) in CRC_CONFIGS.items():
    for skip, label in [(0, "full"), (1, "skip_80"), (2, "skip_80_len")]:
        matches = 0
        for hex_str, payload, expected in parsed:
            calc = crc16_generic(payload[skip:], poly, init, ref_in, ref_out, xor_out)
            if calc == expected:
                matches += 1
            elif ((calc & 0xFF) << 8 | (calc >> 8) & 0xFF) == expected:
                matches += 1
        if matches == len(parsed):
            print(f"  *** MATCH: {name} [{label}]: {matches}/{len(parsed)} ***")
        elif matches > len(parsed) * 0.8:
            print(f"  Near: {name} [{label}]: {matches}/{len(parsed)}")

# Also try reflected with careful input ranges
for name, (poly, init, xor_out) in REFLECTED_CONFIGS.items():
    for skip, label in [(0, "full"), (1, "skip_80"), (2, "skip_80_len")]:
        matches = 0
        for hex_str, payload, expected in parsed:
            calc = crc16_reflected(payload[skip:], poly, init, xor_out)
            if calc == expected:
                matches += 1
            elif ((calc & 0xFF) << 8 | (calc >> 8) & 0xFF) == expected:
                matches += 1
        if matches == len(parsed):
            print(f"  *** MATCH: {name} [{label}]: {matches}/{len(parsed)} ***")
        elif matches > len(parsed) * 0.8:
            print(f"  Near: {name} [{label}]: {matches}/{len(parsed)}")
