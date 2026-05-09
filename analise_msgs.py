import json

with open(r"C:\Users\walte\Documents\Documentos\VScode\duonn-axios-control\captura_mesa\websocket_log.json", "r") as f:
    data = json.load(f)

common_sent = [
    "80230600020003000400050006000700080009000e0029002a002b002c002d002e002f0f40",
    "800506002b0c85",
]
common_recv_prefixes = ["8043060002", "800706002b", "800f71"]

unique = []
for msg in data["ws_messages"]:
    raw = msg["raw"]
    if msg["direction"] == "ENVIADO" and raw in common_sent:
        continue
    if msg["direction"] == "RECEBIDO":
        if any(raw.startswith(p) for p in common_recv_prefixes):
            continue
    unique.append(msg)

total = len(data["ws_messages"])
print(f"Total msgs: {total}")
print(f"Unique/non-polling msgs: {len(unique)}")
print()

for msg in unique[:120]:
    d = msg["direction"][:4]
    raw = msg["raw"][:140]
    ts = msg["timestamp"][11:19]
    size = msg["size"]
    mid = msg["id"]
    print(f"[{ts}] {d} #{mid:5d} ({size:3d}B): {raw}")
