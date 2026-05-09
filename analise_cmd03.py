import json
from collections import Counter

with open(r"C:\Users\walte\Documents\Documentos\VScode\duonn-axios-control\captura_mesa\websocket_log.json", "r") as f:
    data = json.load(f)

msgs = data["ws_messages"]
import datetime
t0 = datetime.datetime.fromisoformat(msgs[0]["timestamp"])

print("=" * 70)
print("CMD 0x03 - Mudancas de parametros individuais (fader, mute, etc.)")
print("=" * 70)

param_changes = {}
for msg in msgs:
    raw = bytes.fromhex(msg["raw"])
    if len(raw) >= 7 and raw[2] == 0x03 and msg["direction"] == "ENVIADO":
        t = datetime.datetime.fromisoformat(msg["timestamp"])
        elapsed = (t - t0).total_seconds()
        param_id = int.from_bytes(raw[3:5], "big")
        value = int.from_bytes(raw[5:7], "big")
        if param_id not in param_changes:
            param_changes[param_id] = []
        param_changes[param_id].append({"time": elapsed, "value": value, "id": msg["id"]})

print(f"\nParametros unicos modificados: {len(param_changes)}")
print()

for param_id, changes in sorted(param_changes.items()):
    values = [c["value"] for c in changes]
    min_v, max_v = min(values), max(values)
    first_t = changes[0]["time"]
    last_t = changes[-1]["time"]
    print(f"  Param 0x{param_id:04x} ({param_id:5d}): {len(changes):4d} mudancas, "
          f"valores [{min_v:5d} - {max_v:5d}], "
          f"periodo [{first_t:.1f}s - {last_t:.1f}s]")
    if len(changes) <= 5:
        for c in changes:
            print(f"    t={c['time']:.1f}s val={c['value']} (0x{c['value']:04x})")

print()
print("=" * 70)
print("CMD 0x39 - Comandos de texto")
print("=" * 70)

for msg in msgs:
    raw = bytes.fromhex(msg["raw"])
    if len(raw) >= 3 and raw[2] == 0x39:
        d = msg["direction"][:4]
        ts = msg["timestamp"][11:19]
        text = raw[3:-2].decode("ascii", errors="replace")
        print(f"  [{ts}] {d}: {text}")

print()
print("=" * 70)
print("CMD 0x04 - Cenas/Presets")
print("=" * 70)

for msg in msgs:
    raw = bytes.fromhex(msg["raw"])
    if len(raw) >= 3 and raw[2] == 0x04:
        d = msg["direction"][:4]
        ts = msg["timestamp"][11:19]
        if len(raw) >= 4:
            index = raw[3]
            text = raw[4:-2].decode("ascii", errors="replace")
            print(f"  [{ts}] {d}: index={index} name='{text}'")
        else:
            print(f"  [{ts}] {d}: {msg['raw']}")
