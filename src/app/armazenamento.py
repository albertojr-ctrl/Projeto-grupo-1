"""armazenamento.py -- banco do app: usuarios, acessos e conferencias.

Com DATABASE_URL (o mesmo .env.local do pipeline), as tabelas ficam no Neon e
valem para todos os computadores. Sem ela, ficam num SQLite local
(data/app/miravec_app.sqlite), bom para testar e para demonstrar sem internet.

Tabelas:
    miravec_usuarios      um usuario por e-mail: perfil, distrito, bairros, senha (bcrypt)
    miravec_acessos       cada tentativa de login (sucesso ou falha), para bloqueio e auditoria
    miravec_conferencias  o que o agente ou o gerente respondeu sobre cada pendencia
"""

from __future__ import annotations

import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SQLITE_APP = RAIZ / "data" / "app" / "miravec_app.sqlite"

ESQUEMA = [
    """CREATE TABLE IF NOT EXISTS miravec_usuarios (
        email TEXT PRIMARY KEY,
        nome TEXT NOT NULL,
        perfil TEXT NOT NULL CHECK (perfil IN ('gestor', 'gerente_ds', 'agente')),
        ds TEXT,
        bairros TEXT,
        senha_hash TEXT NOT NULL,
        trocar_senha INTEGER NOT NULL DEFAULT 1,
        ativo INTEGER NOT NULL DEFAULT 1,
        criado_em TEXT NOT NULL,
        criado_por TEXT,
        ultimo_login TEXT
    )""",
    """CREATE TABLE IF NOT EXISTS miravec_acessos (
        email TEXT NOT NULL,
        quando TEXT NOT NULL,
        evento TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS miravec_conferencias (
        chave TEXT NOT NULL,
        status TEXT NOT NULL,
        nota TEXT,
        email TEXT NOT NULL,
        quando TEXT NOT NULL
    )""",
]


def agora() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")   # microssegundos: ordena tentativas no mesmo segundo


def ler_env_local() -> None:
    """Le variaveis de banco e IA de .env.local / .env, como o pipeline (sem sobrescrever)."""
    chaves = (
        "DATABASE_URL",
        "DATABASE_URL_UNPOOLED",
        "NEON_LEITURA",
        "MIRAVEC_DEMO",
        "MIRAVEC_IA_LIMITE_DIA",
        "MIRAVEC_IA_LIMITE_VISITANTE",
        "DEEPSEEK_API_KEY",
        "DEEPSEEK",
        "DEEPSEEK_BASE_URL",
        "MODELO",
        "LLM_BASE_URL",
    )
    for nome in (".env.local", ".env"):
        arq = RAIZ / nome
        if not arq.exists():
            continue
        for linha in arq.read_text(encoding="utf-8").splitlines():
            linha = linha.strip()
            if not linha or linha.startswith("#") or "=" not in linha:
                continue
            chave, valor = linha.split("=", 1)
            chave = chave.strip().removeprefix("export ").strip()
            if chave in chaves and not os.environ.get(chave):
                os.environ[chave] = valor.strip().strip('"').strip("'")
    # No Streamlit Cloud nao ha .env.local: as chaves ficam em Settings > Secrets.
    # A documentacao diz que as chaves da raiz viram variaveis de ambiente, mas nao
    # diz se ja estao la quando o app comeca; ler do st.secrets tira a duvida.
    try:
        import streamlit as st
        for chave in chaves:
            if not os.environ.get(chave) and chave in st.secrets:
                os.environ[chave] = str(st.secrets[chave])
    except Exception:       # fora do Streamlit, ou sem secrets.toml: segue com o que tem
        pass


class Armazenamento:
    """Mesmo SQL no Postgres (Neon) e no SQLite; so o marcador de parametro muda."""

    def __init__(self, url: str | None = None, caminho_sqlite: Path | None = None):
        if url is None:
            ler_env_local()
            url = os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get("DATABASE_URL")
        self.url = re.sub(r"^postgres(ql)?(\+[a-z0-9]+)?://", "postgresql://", url.strip()) if url else ""
        self.caminho_sqlite = caminho_sqlite or SQLITE_APP
        self.postgres = bool(self.url)
        self.criar_tabelas()

    @property
    def onde(self) -> str:
        return "Neon (Postgres)" if self.postgres else f"SQLite local ({self.caminho_sqlite.name})"

    @contextmanager
    def conexao(self):
        if self.postgres:
            import psycopg
            con = psycopg.connect(self.url, connect_timeout=15)
        else:
            self.caminho_sqlite.parent.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(self.caminho_sqlite)
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def _sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.postgres else sql

    def executar(self, sql: str, params: tuple = ()) -> None:
        with self.conexao() as con:
            con.execute(self._sql(sql), params)

    def consultar(self, sql: str, params: tuple = ()) -> list[dict]:
        with self.conexao() as con:
            cur = con.execute(self._sql(sql), params)
            nomes = [d[0] for d in cur.description]
            return [dict(zip(nomes, linha)) for linha in cur.fetchall()]

    def criar_tabelas(self) -> None:
        with self.conexao() as con:
            for sql in ESQUEMA:
                con.execute(sql)
