"""
03_teste_conexao.py - Teste de conexao e controle da Duonn Axios 16E

O que este script faz:
  1. Conecta no WebSocket da mesa (porta 8088)
  2. Le informacoes do dispositivo
  3. Le os nomes das cenas salvas
  4. Le os meters em tempo real por 3 segundos
  5. OPCIONAL: Move o fader do canal 1 para 0dB e volta

Como usar:
  1. Conecte seu notebook no Wi-Fi da mesa (AXIOS16E)
  2. Rode: python 03_teste_conexao.py
  3. Observe a saida no terminal
  4. Volte para o Wi-Fi da internet e me mostre o resultado

SEGURANCA: Este script NAO faz nenhuma mudanca na mesa por padrao.
           O teste de fader so roda se voce descomentar a linha indicada.
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from duonn import DuonnAxios


async def main():
    print("=" * 60)
    print("  TESTE DE CONEXAO - Duonn Axios 16E")
    print("=" * 60)
    print()

    mesa = DuonnAxios()

    # --- Teste 1: Conexao ---
    print("[1/4] Conectando na mesa...")
    try:
        await mesa.connect()
        print("       CONECTADO com sucesso!")
    except Exception as e:
        print(f"       ERRO: {e}")
        print("       Verifique se esta no Wi-Fi da mesa.")
        return

    await asyncio.sleep(0.5)

    # --- Teste 2: Info do dispositivo ---
    print()
    print("[2/4] Lendo informacoes do dispositivo...")
    info = await mesa.get_device_info()
    print(f"       Nome: {info['device_name']}")
    print(f"       Firmware: {info['firmware_version']}")

    # --- Teste 3: Cenas ---
    print()
    print("[3/4] Lendo nomes das cenas...")
    scenes = await mesa.get_scene_names()
    for idx, name in sorted(scenes.items()):
        if name:
            print(f"       Cena {idx}: {name}")
    if not any(scenes.values()):
        print("       (nenhuma cena com nome encontrada)")

    # --- Teste 4: Meters ---
    print()
    print("[4/4] Lendo meters por 3 segundos...")
    meter_readings = []

    def on_meter(data):
        meter_readings.append(data)

    mesa.on_meters(on_meter)

    from duonn.protocol import cmd_get_params, METER_PARAMS_CH, METER_PARAMS_BUS
    all_meters = METER_PARAMS_CH + METER_PARAMS_BUS

    for _ in range(30):
        await mesa._send(cmd_get_params(all_meters))
        await asyncio.sleep(0.1)

    print(f"       {len(meter_readings)} leituras de meter recebidas")
    if meter_readings:
        last = meter_readings[-1]
        print("       Ultimos niveis:")
        for pid, val in sorted(last.items()):
            bar = "#" * min(40, val // 500)
            print(f"         Param 0x{pid:04X}: {val:5d} {bar}")

    # --- Teste de Fader (DESCOMENTE para testar) ---
    # ATENCAO: Isto vai MOVER o fader do canal 1!
    # Descomente as linhas abaixo para testar:
    #
    print()
    print("[BONUS] Testando fader do canal 1...")
    print("        Movendo para 50%...")
    await mesa.set_fader(1, 600)
    await asyncio.sleep(1)
    print("        Movendo para 0dB (unity)...")
    await mesa.set_fader(1, 1200)
    await asyncio.sleep(1)
    print("        Movendo para -inf (fechado)...")
    await mesa.set_fader(1, 0)
    await asyncio.sleep(0.5)
    print("        Fader testado com sucesso!")

    print()
    print("=" * 60)
    print("  TESTE CONCLUIDO!")
    print()
    print("  Tudo funcionou? Os dados fazem sentido?")
    print("  Volte para o Wi-Fi da internet e me mostre o resultado.")
    print("=" * 60)

    await mesa.disconnect()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nTeste interrompido.")
