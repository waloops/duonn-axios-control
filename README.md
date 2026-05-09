# Duonn Axios 16E - Interface de Controle Remoto

Interface web para controle remoto da mesa de som digital **Duonn Axios 16E** via WebSocket.

## Arquitetura

```
Navegador <-- WS JSON (localhost:8000) --> FastAPI <-- WS binário (porta 8088) --> Mesa Duonn
```

## Requisitos

- Python 3.10+
- Conexão Wi-Fi com a mesa (rede AXIOS16E) — ou simulador para modo offline

## Instalação

```bash
# Dependências de produção
pip install -r requirements.txt

# Dependências de desenvolvimento (inclui testes e lint)
pip install -r requirements-dev.txt
```

## Uso

### Modo Online (mesa real)

1. Conecte no Wi-Fi da mesa (AXIOS16E)
2. Execute o servidor:

```bash
python servidor.py
```

3. Abra no navegador: http://localhost:8000

### Modo Offline (simulador)

Permite desenvolver e testar sem a mesa física:

```bash
# Terminal 1: iniciar simulador
python -m duonn.simulator

# Terminal 2: iniciar servidor apontando para o simulador
set MESA_HOST=127.0.0.1
python servidor.py
```

## Testes

```bash
# Todos os testes
pytest

# Apenas unitários
pytest -m unit

# Apenas integração
pytest -m integration

# Com cobertura
pytest --cov=duonn --cov-report=term-missing
```

## Estrutura do Projeto

```
duonn-axios-control/
├── duonn/                  # Pacote principal
│   ├── __init__.py
│   ├── axios.py            # Cliente WebSocket assíncrono
│   ├── protocol.py         # Protocolo binário (comandos, CRC, parsing)
│   └── simulator.py        # Simulador offline da mesa
├── tests/                  # Suíte de testes
│   ├── unit/               # Testes unitários
│   ├── integration/        # Testes de integração
│   └── system/             # Testes de sistema (e2e)
├── servidor.py             # Servidor FastAPI (ponte browser <-> mesa)
├── interface.html          # Interface web do mixer
├── requirements.txt        # Dependências de produção
├── requirements-dev.txt    # Dependências de desenvolvimento
└── pyproject.toml          # Configuração do projeto
```

## Git Flow

- `main` — código em produção
- `develop` — integração de features
- `feature/*` — desenvolvimento isolado
- `release/*` — preparação de release (homologação na mesa real)
- `hotfix/*` — correções urgentes
