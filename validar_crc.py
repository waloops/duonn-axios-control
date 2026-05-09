import sys
import struct

sys.path.insert(0, r"C:\Users\walte\Documents\Documentos\VScode\duonn-axios-control")
from duonn.protocol import crc16_modbus

test_cases = [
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
    "800506002b0c85",
    "8005060c76f541",
]

print("Validacao do CRC contra mensagens reais capturadas:")
print()
all_ok = True
for hex_msg in test_cases:
    raw = bytes.fromhex(hex_msg)
    payload = raw[:-2]
    expected_crc = struct.unpack(">H", raw[-2:])[0]
    calc_crc = crc16_modbus(payload)
    ok = calc_crc == expected_crc
    if not ok:
        all_ok = False
    status = "OK" if ok else "FALHOU"
    print(f"  {hex_msg[:40]:40s} CRC=0x{calc_crc:04X} esperado=0x{expected_crc:04X} [{status}]")

print()
if all_ok:
    print("RESULTADO: Todos os 12 testes passaram! CRC validado.")
else:
    print("RESULTADO: Algum teste falhou!")
