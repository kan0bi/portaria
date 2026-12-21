"""Arranque do servidor: python run.py"""
import socket

import uvicorn

from app import config


def ips_locais() -> list[str]:
    ips = set()
    try:  # IP da interface com rota para fora (não envia nada para a internet)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))


if __name__ == "__main__":
    print("=" * 62)
    print("  PORTARIA & RECEÇÃO")
    print(f"  Neste computador:  http://localhost:{config.PORT}")
    for ip in ips_locais():
        print(f"  Na rede local:     http://{ip}:{config.PORT}")
    print(f"  Base de dados:     {config.DB_PATH}")
    print("  Para parar: Ctrl+C")
    print("=" * 62)
    uvicorn.run("app.main:app", host=config.HOST, port=config.PORT, log_level="info",
                proxy_headers=True, workers=1)
