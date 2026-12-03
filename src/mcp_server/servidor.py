"""Servidor MCP do MIRAVEC com FastMCP (Aula 11: Neon/SQLite + DeepSeek).

    python src/mcp_server/servidor.py
    fastmcp dev inspector src/mcp_server/servidor.py
"""

import os
from pathlib import Path

from dotenv import load_dotenv
from fastmcp import FastMCP

try:
    from .assistente import MODELO_PADRAO, AssistenteGPT
    from .banco import BancoComLimite, BancoSQLiteComLimite
except ImportError:
    from assistente import MODELO_PADRAO, AssistenteGPT
    from banco import BancoComLimite, BancoSQLiteComLimite

RAIZ = Path(__file__).resolve().parents[2]
BANCO_SQLITE_PADRAO = RAIZ / "data" / "processed" / "miravec.sqlite"

# 1) Lê as variáveis do .env.local / .env (NEON ou DATABASE_URL, DEEPSEEK_API_KEY, MODELO)
for _arq in (RAIZ / ".env.local", RAIZ / ".env"):
    if _arq.exists():
        load_dotenv(_arq, override=False)

# 2) Cria o servidor MCP
mcp = FastMCP("MIRAVEC - Servidor Neon + DeepSeek")


def _obter_banco():
    fonte = os.getenv("MIRAVEC_MCP_FONTE", "").strip().lower()
    # Só o papel de leitura: a URL do DATABASE_URL escreve no banco (docs/mcp-agente.md)
    url_neon = os.getenv("NEON_LEITURA")
    limite = int(os.getenv("MIRAVEC_MCP_LIMITE", "50"))
    if fonte != "sqlite" and url_neon:
        return BancoComLimite(url_neon, limite=limite)
    return BancoSQLiteComLimite(BANCO_SQLITE_PADRAO, limite=limite)


def _obter_assistente():
    chave = (
        os.getenv("DEEPSEEK_API_KEY")
        or os.getenv("DEEPSEEK")
        or os.getenv("GPT")
        or os.getenv("OPENAI_API_KEY")
    )
    if not chave:
        raise RuntimeError(
            "Chave de API não encontrada. Defina DEEPSEEK_API_KEY (ou GPT) no .env.local."
        )
    modelo = os.getenv("MODELO") or MODELO_PADRAO
    base_url = os.getenv("LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL")
    return AssistenteGPT(chave, modelo=modelo, base_url=base_url)


# 3) Cada função com @mcp.tool vira uma ferramenta disponível para a IA
@mcp.tool
def listar_tabelas() -> list[str]:
    """Lista as tabelas existentes no banco de dados (somente leitura)."""
    return _obter_banco().listar_tabelas()


@mcp.tool
def descrever_tabela(tabela: str) -> list[dict]:
    """Mostra as colunas e os tipos de uma tabela do banco de dados."""
    return _obter_banco().descrever_tabela(tabela)


@mcp.tool
def contar_linhas(tabela: str) -> int:
    """Conta quantas linhas uma tabela possui."""
    banco = _obter_banco()
    if tabela not in banco.listar_tabelas():  # nome de tabela não vai no %s: valida contra a lista real
        raise ValueError(f"Tabela '{tabela}' não existe.")
    return int(banco.consultar(f'SELECT COUNT(*) AS total FROM "{tabela}"')[0]["total"])


@mcp.tool
def executar_select(sql: str) -> list[dict]:
    """Executa um comando SELECT no banco e devolve as linhas."""
    return _obter_banco().consultar(sql)


@mcp.tool
def perguntar_ao_banco(pergunta: str) -> dict:
    """Responde uma pergunta em português: o assistente gera o SQL, o banco executa e ele explica."""
    banco = _obter_banco()
    assistente = _obter_assistente()
    sql = assistente.gerar_sql(pergunta, banco.esquema_completo(), dialeto=banco.dialeto)
    dados = banco.consultar(sql)
    resposta = assistente.explicar_resultado(pergunta, dados)
    return {"sql": sql, "dados": dados, "resposta": resposta}


if __name__ == "__main__":
    mcp.run()  # padrão: transporte stdio
