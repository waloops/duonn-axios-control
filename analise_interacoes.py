import json
from collections import Counter

with open(r"C:\Users\walte\Documents\Documentos\VScode\duonn-axios-control\captura_mesa\websocket_log.json", "r") as f:
    data = json.load(f)

msgs = data["ws_messages"]

meter_polling = [
    "80230600020003000400050006000700080009000e0029002a002b002c002d002e002f0f40",
    "800506002b0c85",
]
meter_resp_prefixes = ["8043060002", "800706002b", "800f71"]

print("=" * 70)
print("ANALISE 1: Comandos por tipo (byte de comando)")
print("=" * 70)

cmd_counter = Counter()
for msg in msgs:
    raw = bytes.fromhex(msg["raw"])
    if len(raw) >= 3:
        cmd_byte = raw[2]
        cmd_counter[f"0x{cmd_byte:02x}"] += 1

for cmd, count in cmd_counter.most_common():
    print(f"  Comando {cmd}: {count} ocorrencias")

print()
print("=" * 70)
print("ANALISE 2: Mensagens ENVIADAS unicas (nao-polling) apos 30s")
print("           (provaveis interacoes do usuario)")
print("=" * 70)

first_ts = msgs[0]["timestamp"]
import datetime
t0 = datetime.datetime.fromisoformat(first_ts)

for msg in msgs:
    t = datetime.datetime.fromisoformat(msg["timestamp"])
    elapsed = (t - t0).total_seconds()
    if elapsed < 30:
        continue

    raw = msg["raw"]
    if msg["direction"] == "ENVIADO" and raw not in meter_polling:
        raw_bytes = bytes.fromhex(raw)
        cmd = f"0x{raw_bytes[2]:02x}" if len(raw_bytes) >= 3 else "?"

        ascii_part = ""
        for b in raw_bytes[3:]:
            if 32 <= b < 127:
                ascii_part += chr(b)
            else:
                ascii_part += "."

        ts = msg["timestamp"][11:19]
        print(f"  [{ts}] #{msg['id']:5d} CMD={cmd} ({msg['size']:3d}B): {raw[:80]}")
        if any(c.isalpha() for c in ascii_part):
            print(f"           ASCII: {ascii_part[:60]}")

print()
print("=" * 70)
print("ANALISE 3: Mensagens cmd=0x03 (set/get parametro unico)")
print("=" * 70)

for msg in msgs:
    raw_bytes = bytes.fromhex(msg["raw"])
    if len(raw_bytes) >= 3 and raw_bytes[2] == 0x03:
        t = datetime.datetime.fromisoformat(msg["timestamp"])
        elapsed = (t - t0).total_seconds()
        d = msg["direction"][:4]
        param_id = int.from_bytes(raw_bytes[3:5], "big") if len(raw_bytes) >= 5 else 0
        value = int.from_bytes(raw_bytes[5:7], "big") if len(raw_bytes) >= 7 else 0
        print(f"  [{elapsed:6.1f}s] {d} param=0x{param_id:04x} value=0x{value:04x} ({value}) raw={msg['raw']}")

print()
print("=" * 70)
print("ANALISE 4: Mensagens com texto ASCII (cmd=0x39, cmd=0x04, etc.)")
print("=" * 70)

for msg in msgs:
    raw_bytes = bytes.fromhex(msg["raw"])
    text_bytes = raw_bytes[2:-2]
    try:
        text = text_bytes.decode("ascii", errors="ignore")
        if len(text) > 3 and sum(c.isalpha() for c in text) > 3:
            d = msg["direction"][:4]
            ts = msg["timestamp"][11:19]
            cmd = f"0x{raw_bytes[2]:02x}" if len(raw_bytes) >= 3 else "?"
            print(f"  [{ts}] {d} CMD={cmd}: {text[:80]}")
    except Exception:
        pass
