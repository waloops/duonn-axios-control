"""
02_espiao.py - Espiao de mensagens WebSocket da Duonn Axios 16

O que este script faz:
  1. Abre um navegador automaticamente no IP da mesa (172.14.52.1)
  2. Intercepta TODAS as mensagens WebSocket (enviadas e recebidas)
  3. Tambem captura requisicoes HTTP
  4. Salva tudo em um arquivo de log com timestamps

Como usar:
  1. Conecte seu computador no Wi-Fi da mesa Duonn
  2. Rode: python 02_espiao.py
  3. Um navegador vai abrir com a interface da mesa
  4. Interaja com a interface normalmente por 2-3 minutos:
     - Mova faders para cima e para baixo
     - Aperte botoes de Mute (liga/desliga)
     - Mude algum EQ
     - Troque de cena/scene se possivel
     - Mude um auxiliar (aux send)
  5. Quando terminar, feche o navegador OU pressione Ctrl+C no terminal
  6. O arquivo de log sera salvo automaticamente

IMPORTANTE: Este script requer o Playwright instalado.
  Se ainda nao instalou, rode antes:
    pip install playwright
    python -m playwright install chromium
"""

import os
import sys
import json
import time
import asyncio
from datetime import datetime

MESA_IP = "172.14.52.1"
MESA_URL = f"http://{MESA_IP}"
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "captura_mesa")
LOG_FILE = os.path.join(OUTPUT_DIR, "websocket_log.txt")
LOG_JSON = os.path.join(OUTPUT_DIR, "websocket_log.json")


def print_banner():
    print("=" * 60)
    print("  ESPIAO WebSocket - Duonn Axios 16")
    print("  Captura automatica de mensagens")
    print("=" * 60)
    print()
    print("  INSTRUCOES:")
    print("    1. Um navegador vai abrir com a interface da mesa")
    print("    2. Interaja normalmente (faders, mute, EQ, etc.)")
    print("    3. Feche o navegador quando terminar")
    print()


def format_ws_data(data):
    """Tenta formatar dados WebSocket de forma legivel."""
    if isinstance(data, bytes):
        hex_preview = data[:100].hex()
        return f"[BINARIO {len(data)} bytes] {hex_preview}..."
    if isinstance(data, str):
        try:
            parsed = json.loads(data)
            return f"[JSON] {json.dumps(parsed, indent=2)}"
        except (json.JSONDecodeError, TypeError):
            pass
        return f"[TEXTO] {data}"
    return str(data)


async def run_capture():
    """Executa a captura principal usando Playwright."""
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        print("ERRO: Playwright nao esta instalado.")
        print("Rode os seguintes comandos:")
        print("  pip install playwright")
        print("  python -m playwright install chromium")
        sys.exit(1)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    messages = []
    http_requests = []
    msg_count = 0

    print(f"[1/3] Iniciando navegador ...")

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()

        def on_ws(ws):
            ws_url = ws.url
            print(f"\n  >> WebSocket CONECTADO: {ws_url}")

            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(f"\n{'='*50}\n")
                f.write(f"WebSocket conectado: {ws_url}\n")
                f.write(f"Horario: {datetime.now().isoformat()}\n")
                f.write(f"{'='*50}\n\n")

            def on_frame_sent(payload):
                nonlocal msg_count
                msg_count += 1
                ts = datetime.now().isoformat()
                formatted = format_ws_data(payload)

                entry = {
                    "id": msg_count,
                    "timestamp": ts,
                    "direction": "ENVIADO",
                    "ws_url": ws_url,
                    "raw": payload if isinstance(payload, str) else payload.hex(),
                    "is_binary": isinstance(payload, bytes),
                    "size": len(payload) if payload else 0
                }
                messages.append(entry)

                line = f"[{ts}] ENVIADO #{msg_count}: {formatted}\n"
                print(f"  -> ENVIADO #{msg_count} ({len(payload) if payload else 0} bytes)")

                with open(LOG_FILE, "a", encoding="utf-8") as f:
                    f.write(line)

            def on_frame_received(payload):
                nonlocal msg_count
                msg_count += 1
                ts = datetime.now().isoformat()
                formatted = format_ws_data(payload)

                entry = {
                    "id": msg_count,
                    "timestamp": ts,
                    "direction": "RECEBIDO",
                    "ws_url": ws_url,
                    "raw": payload if isinstance(payload, str) else payload.hex(),
                    "is_binary": isinstance(payload, bytes),
                    "size": len(payload) if payload else 0
                }
                messages.append(entry)

                line = f"[{ts}] RECEBIDO #{msg_count}: {formatted}\n"
                if msg_count <= 50 or msg_count % 10 == 0:
                    print(f"  <- RECEBIDO #{msg_count} "
                          f"({len(payload) if payload else 0} bytes)")

                with open(LOG_FILE, "a", encoding="utf-8") as f:
                    f.write(line)

            def on_close():
                print(f"\n  >> WebSocket DESCONECTADO: {ws_url}")

            ws.on("framesent", on_frame_sent)
            ws.on("framereceived", on_frame_received)
            ws.on("close", on_close)

        def on_request(request):
            entry = {
                "timestamp": datetime.now().isoformat(),
                "method": request.method,
                "url": request.url,
                "headers": dict(request.headers) if request.headers else {}
            }
            http_requests.append(entry)

        page.on("websocket", on_ws)
        page.on("request", on_request)

        with open(LOG_FILE, "w", encoding="utf-8") as f:
            f.write(f"CAPTURA INICIADA: {datetime.now().isoformat()}\n")
            f.write(f"URL: {MESA_URL}\n")
            f.write(f"{'='*50}\n\n")

        print(f"[2/3] Acessando {MESA_URL} ...")
        try:
            await page.goto(MESA_URL, timeout=15000)
            print(f"       Pagina carregada!")
        except Exception as e:
            print(f"       ERRO ao acessar a mesa: {e}")
            print(f"       Verifique se esta conectado no Wi-Fi da mesa.")
            await browser.close()
            return

        print(f"[3/3] Capturando mensagens ...")
        print(f"       Interaja com a interface da mesa normalmente.")
        print(f"       Feche o navegador quando terminar.\n")

        try:
            await page.wait_for_event("close", timeout=0)
        except Exception:
            pass

        try:
            while page.url and not page.is_closed():
                await asyncio.sleep(1)
        except Exception:
            pass

        try:
            await browser.close()
        except Exception:
            pass

    with open(LOG_JSON, "w", encoding="utf-8") as f:
        json.dump({
            "capture_date": datetime.now().isoformat(),
            "mesa_url": MESA_URL,
            "total_ws_messages": len(messages),
            "total_http_requests": len(http_requests),
            "ws_messages": messages,
            "http_requests": http_requests[:100]
        }, f, indent=2, ensure_ascii=False)

    print()
    print("=" * 60)
    print("  CAPTURA FINALIZADA!")
    print(f"  Total de mensagens WebSocket: {len(messages)}")
    print(f"  Total de requisicoes HTTP: {len(http_requests)}")
    print(f"  Log texto:  {LOG_FILE}")
    print(f"  Log JSON:   {LOG_JSON}")
    print()
    print("  PROXIMO PASSO:")
    print("    1. Volte para o Wi-Fi da internet")
    print("    2. Abra o Cursor")
    print("    3. Me mostre os arquivos de log")
    print("=" * 60)


def main():
    print_banner()
    try:
        asyncio.run(run_capture())
    except KeyboardInterrupt:
        print("\n\nCaptura interrompida pelo usuario.")
        print(f"Verifique os logs em: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
