"""
01_coletor.py - Coletor de arquivos da interface web da Duonn Axios 16

O que este script faz:
  1. Acessa http://172.14.52.1 (IP da mesa)
  2. Baixa a pagina HTML principal
  3. Encontra todos os arquivos JS, CSS e imagens referenciados
  4. Baixa cada um deles
  5. Salva tudo na pasta 'captura_mesa/'

Como usar:
  1. Conecte seu computador no Wi-Fi da mesa Duonn
  2. Abra o terminal nesta pasta
  3. Rode: python 01_coletor.py
  4. Aguarde a mensagem "COLETA FINALIZADA"
  5. Volte para o Wi-Fi da internet e me mostre a pasta 'captura_mesa/'
"""

import os
import sys
import time
import requests
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

MESA_IP = "172.14.52.1"
MESA_URL = f"http://{MESA_IP}"
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "captura_mesa")


def print_banner():
    print("=" * 60)
    print("  COLETOR - Duonn Axios 16")
    print("  Este script baixa os arquivos da interface da mesa")
    print("=" * 60)
    print()


def test_connection():
    """Testa se a mesa esta acessivel na rede."""
    print(f"[1/4] Testando conexao com a mesa em {MESA_URL} ...")
    try:
        r = requests.get(MESA_URL, timeout=10)
        r.raise_for_status()
        print(f"       CONECTADO! (Status: {r.status_code})")
        return True
    except requests.exceptions.ConnectionError:
        print(f"       ERRO: Nao foi possivel conectar em {MESA_URL}")
        print(f"       Verifique se:")
        print(f"         - A mesa esta ligada")
        print(f"         - Voce esta conectado no Wi-Fi da mesa")
        print(f"         - O IP esta correto (padrao: 172.14.52.1)")
        return False
    except Exception as e:
        print(f"       ERRO inesperado: {e}")
        return False


def download_file(url, filepath):
    """Baixa um arquivo e salva no caminho especificado."""
    try:
        r = requests.get(url, timeout=15)
        r.raise_for_status()
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        with open(filepath, "wb") as f:
            f.write(r.content)
        return True
    except Exception as e:
        print(f"       Aviso: Nao consegui baixar {url} -> {e}")
        return False


def collect_main_page():
    """Baixa a pagina HTML principal e retorna o conteudo."""
    print(f"[2/4] Baixando pagina principal ...")
    r = requests.get(MESA_URL, timeout=15)
    r.raise_for_status()

    html_path = os.path.join(OUTPUT_DIR, "index.html")
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(html_path, "w", encoding="utf-8", errors="replace") as f:
        f.write(r.text)
    print(f"       Salvo: index.html ({len(r.text)} caracteres)")
    return r.text


def find_and_download_assets(html_content):
    """Encontra e baixa todos os JS, CSS e outros assets referenciados."""
    print(f"[3/4] Procurando arquivos referenciados (JS, CSS, imagens) ...")
    soup = BeautifulSoup(html_content, "html.parser")

    assets = []

    for script in soup.find_all("script", src=True):
        assets.append(("JS", script["src"]))

    for link in soup.find_all("link", href=True):
        if link.get("rel") and "stylesheet" in link.get("rel", []):
            assets.append(("CSS", link["href"]))
        elif link.get("href", "").endswith((".css", ".ico", ".png", ".svg")):
            assets.append(("Asset", link["href"]))

    for img in soup.find_all("img", src=True):
        assets.append(("IMG", img["src"]))

    if not assets:
        print("       Nenhum arquivo externo encontrado no HTML.")
        print("       Isso pode significar que a interface usa JS inline.")
        print("       O HTML ja foi salvo e sera analisado.")
        return []

    print(f"       Encontrados {len(assets)} arquivos:")
    downloaded = []
    for tipo, src in assets:
        full_url = urljoin(MESA_URL + "/", src)
        parsed = urlparse(src)
        local_path = parsed.path.lstrip("/")
        if not local_path:
            local_path = src.replace("://", "_").replace("/", "_")
        filepath = os.path.join(OUTPUT_DIR, local_path)

        success = download_file(full_url, filepath)
        status = "OK" if success else "FALHOU"
        print(f"         [{tipo:5s}] {src} -> {status}")
        if success:
            downloaded.append(filepath)

    return downloaded


def scan_js_for_more_urls(downloaded_files):
    """Analisa arquivos JS baixados procurando URLs/endpoints adicionais."""
    print(f"[4/4] Analisando arquivos JS em busca de endpoints ...")
    findings = []

    for filepath in downloaded_files:
        if not filepath.endswith((".js", ".mjs")):
            continue

        try:
            with open(filepath, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
        except Exception:
            continue

        interesting_patterns = []

        for keyword in ["WebSocket", "websocket", "ws://", "wss://",
                        "new WebSocket", "socket", "Socket",
                        "/ws", "/api", "/cmd", "/control",
                        "fetch(", "XMLHttpRequest",
                        "fader", "mute", "gain", "eq",
                        "channel", "aux", "bus", "master"]:
            if keyword.lower() in content.lower():
                interesting_patterns.append(keyword)

        if interesting_patterns:
            findings.append((os.path.basename(filepath), interesting_patterns))
            print(f"         {os.path.basename(filepath)}: "
                  f"encontrado {', '.join(interesting_patterns[:8])}")

    return findings


def try_common_endpoints():
    """Tenta acessar endpoints comuns que mesas digitais costumam usar."""
    print()
    print("[BONUS] Testando endpoints comuns ...")
    endpoints = [
        "/ws", "/websocket", "/socket", "/api",
        "/control", "/cmd", "/mixer", "/data",
        "/status", "/info", "/config",
    ]

    results = []
    for ep in endpoints:
        url = MESA_URL + ep
        try:
            r = requests.get(url, timeout=5)
            status = r.status_code
            content_type = r.headers.get("Content-Type", "desconhecido")
            size = len(r.content)
            print(f"         {ep:15s} -> Status {status} "
                  f"({content_type}, {size} bytes)")
            results.append({
                "endpoint": ep,
                "status": status,
                "content_type": content_type,
                "size": size
            })
            if status == 200 and size > 0:
                ep_path = os.path.join(OUTPUT_DIR, "endpoints",
                                       ep.strip("/").replace("/", "_") + ".txt")
                os.makedirs(os.path.dirname(ep_path), exist_ok=True)
                with open(ep_path, "wb") as f:
                    f.write(r.content)
        except requests.exceptions.ConnectionError:
            pass
        except Exception:
            pass

    return results


def generate_report(html_content, downloaded, findings, endpoints):
    """Gera um relatorio resumido da coleta."""
    report_path = os.path.join(OUTPUT_DIR, "_RELATORIO.txt")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write("RELATORIO DE COLETA - Duonn Axios 16\n")
        f.write(f"Data: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"IP da mesa: {MESA_IP}\n")
        f.write("=" * 50 + "\n\n")

        f.write(f"HTML principal: {len(html_content)} caracteres\n")
        f.write(f"Arquivos baixados: {len(downloaded)}\n\n")

        if findings:
            f.write("PADROES ENCONTRADOS NOS ARQUIVOS JS:\n")
            for filename, patterns in findings:
                f.write(f"  {filename}: {', '.join(patterns)}\n")
            f.write("\n")

        if endpoints:
            f.write("ENDPOINTS TESTADOS:\n")
            for ep in endpoints:
                f.write(f"  {ep['endpoint']}: "
                        f"Status {ep['status']} ({ep['size']} bytes)\n")

    print(f"\n       Relatorio salvo em: _RELATORIO.txt")


def main():
    print_banner()

    if not test_connection():
        print("\nAbortando. Corrija a conexao e tente novamente.")
        sys.exit(1)

    html_content = collect_main_page()
    downloaded = find_and_download_assets(html_content)
    findings = scan_js_for_more_urls(downloaded)
    endpoints = try_common_endpoints()
    generate_report(html_content, downloaded, findings, endpoints)

    print()
    print("=" * 60)
    print("  COLETA FINALIZADA!")
    print(f"  Todos os arquivos estao em: {OUTPUT_DIR}")
    print()
    print("  PROXIMO PASSO:")
    print("    1. Volte para o Wi-Fi da internet")
    print("    2. Abra o Cursor")
    print("    3. Me mostre a pasta 'captura_mesa/'")
    print("=" * 60)


if __name__ == "__main__":
    main()
