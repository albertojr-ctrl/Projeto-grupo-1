"""Servidor MCP do MIRAVEC com FastMCP (Aula 11).

Execução via stdio (Claude Desktop, VS Code, cliente_teste.py):
    python -m mcp_server.servidor

Interface visual de testes (MCP Inspector):
    fastmcp dev inspector mcp_server/servidor.py
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastmcp import FastMCP

try:
    from .assistente import MODELO_PADRAO, AssistenteGPT
    from .banco import BancoComLimite, BancoSQLiteComLimite
except ImportError:  # permite executar `python mcp_server/servidor.py` diretamente
    from assistente import MODELO_PADRAO, AssistenteGPT
    from banco import BancoComLimite, BancoSQLiteComLimite

RAIZ = Path(__file__).resolve().parent.parent
BANCO_SQLITE_PADRAO = RAIZ / "data" / "processed" / "miravec.sqlite"

for _arq in (RAIZ / ".env.local", RAIZ / ".env"):
    if _arq.exists():
        load_dotenv(_arq, override=False)

mcp = FastMCP("MIRAVEC - Servidor Neon/SQLite + GPT (GEVACZ)")


def _obter_banco():
    fonte = os.getenv("MIRAVEC_MCP_FONTE", "").strip().lower()
    url_neon = os.getenv("NEON") or os.getenv("DATABASE_URL") or os.getenv("DATABASE_URL_UNPOOLED")
    limite = int(os.getenv("MIRAVEC_MCP_LIMITE", "50"))
    if fonte != "sqlite" and url_neon:
        return BancoComLimite(url_neon, limite=limite)
    return BancoSQLiteComLimite(BANCO_SQLITE_PADRAO, limite=limite)


def _obter_assistente() -> AssistenteGPT:
    chave = os.getenv("GPT") or os.getenv("OPENAI_API_KEY")
    if not chave:
        raise RuntimeError(
            "Chave de API não encontrada (defina GPT ou OPENAI_API_KEY no .env.local ou .env)."
        )
    modelo = os.getenv("MODELO", MODELO_PADRAO)
    base_url = os.getenv("LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL")
    return AssistenteGPT(chave, modelo=modelo, base_url=base_url)


@mcp.tool
def listar_tabelas() -> list[str]:
    """Lista as tabelas existentes no banco de dados (somente leitura)."""
    return _obter_banco().listar_tabelas()


@mcp.tool
def descrever_tabela(tabela: str) -> list[dict[str, str]]:
    """Mostra as colunas e os tipos de uma tabela do banco de dados."""
    return _obter_banco().descrever_tabela(tabela)


@mcp.tool
def contar_linhas(tabela: str) -> int:
    """Conta quantas linhas uma tabela possui (valida o nome antes para evitar SQL Injection)."""
    banco = _obter_banco()
    if tabela not in banco.listar_tabelas():
        raise ValueError(f"Tabela '{tabela}' não existe.")
    return int(banco.consultar(f'SELECT COUNT(*) AS total FROM "{tabela}"')[0]["total"])


@mcp.tool
def executar_select(sql: str) -> list[dict[str, Any]]:
    """Executa um comando SELECT somente leitura no banco e devolve as linhas."""
    return _obter_banco().consultar(sql)


@mcp.tool
def perguntar_ao_banco(pergunta: str) -> dict[str, Any]:
    """Responde uma pergunta em português: o GPT gera o SELECT, o banco executa e o GPT explica."""
    banco = _obter_banco()
    gpt = _obter_assistente()
    sql = gpt.gerar_sql(pergunta, banco.esquema_completo(), dialeto=banco.dialeto)
    dados = banco.consultar(sql)
    resposta = gpt.explicar_resultado(pergunta, dados)
    return {"sql": sql, "dados": dados, "resposta": resposta}


if __name__ == "__main__":
    mcp.run()
