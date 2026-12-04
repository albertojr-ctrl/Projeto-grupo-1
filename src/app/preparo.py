"""preparo.py -- gera os dados do app a partir do Neon quando o app sobe sem eles.

O app lê data/processed/miravec.sqlite, gravado pelo pipeline. Esse arquivo não vai para o
GitHub (os dados da GEVACZ não são públicos), então o app publicado (Streamlit Community Cloud)
começa sem ele. Se houver DATABASE_URL, o app roda `python main.py --fonte neon` uma vez, em
segundo plano, enquanto a pessoa faz o login.

O pipeline só lê do Neon e grava o SQLite local; o banco só aparece se todas as verificações
passarem (Write-Audit-Publish). Roda em outro processo: o app continua respondendo, e um erro do
pipeline não derruba o app.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
COMANDO = [sys.executable, str(RAIZ / "main.py"), "--fonte", "neon"]
_ETAPA = re.compile(r"^\[\d\d:\d\d:\d\d\] (\d) ([^:]+)")


def tem_neon() -> bool:
    """O app já leu o .env.local (ou os Secrets do Streamlit) para as variáveis de ambiente."""
    return bool(os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get("DATABASE_URL"))


class Preparo:
    """Uma execução do pipeline em segundo plano, com a etapa atual e o fim da saída."""

    def __init__(self, comando: list[str] | None = None):
        self.inicio = time.time()
        self.fim: float | None = None
        self.codigo: int | None = None
        self.etapa = "conectando ao Neon"
        self.saida: deque[str] = deque(maxlen=40)
        self._thread = threading.Thread(target=self._rodar, args=(comando or COMANDO,), daemon=True)
        self._thread.start()

    def _rodar(self, comando: list[str]) -> None:
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
        try:
            p = subprocess.Popen(comando, cwd=RAIZ, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, encoding="utf-8", errors="replace")
            for linha in p.stdout:
                linha = linha.rstrip()
                self.saida.append(linha)
                m = _ETAPA.match(linha)
                if m:
                    self.etapa = f"etapa {m[1]} de 8, {m[2].strip()}"
            self.codigo = p.wait()
        except Exception as e:  # não achou o Python, sem memória...
            self.saida.append(f"{type(e).__name__}: {e}")
            self.codigo = -1
        finally:
            self.fim = time.time()

    @property
    def rodando(self) -> bool:
        return self.fim is None

    @property
    def ok(self) -> bool:
        return self.codigo == 0

    @property
    def minutos(self) -> str:
        s = int((self.fim or time.time()) - self.inicio)
        return f"{s // 60} min {s % 60:02d} s"

    def esperar(self, segundos: float | None = None) -> None:
        self._thread.join(segundos)
