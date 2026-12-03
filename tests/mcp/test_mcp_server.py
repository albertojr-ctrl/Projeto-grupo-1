"""Testes do servidor MCP e do assistente IA (sem rede nem chave real)."""

from __future__ import annotations

import asyncio
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "src" / "app"))

import auth  # noqa: E402
from mcp_server import servidor  # noqa: E402
from mcp_server.assistente import AssistenteGPT  # noqa: E402
from mcp_server.banco import BancoRecortadoSQLite, BancoSQLite, BancoSQLiteComLimite  # noqa: E402


@pytest.fixture
def sqlite_teste(tmp_path):
    arq = tmp_path / "miravec.sqlite"
    with sqlite3.connect(arq) as con:
        con.execute(
            "CREATE TABLE leituras (ano INTEGER, ciclo INTEGER, ds TEXT, bairro TEXT, id_ovt TEXT, n_ovos REAL)"
        )
        con.executemany(
            "INSERT INTO leituras VALUES (?, ?, ?, ?, ?, ?)",
            [
                (2026, 1, "VI", "BOA VIAGEM", "BVG6001", 120.0),
                (2026, 1, "VI", "PINA", "PIN6001", 80.0),
                (2026, 1, "IV", "VÁRZEA", "VAR4001", 210.0),
                (2026, 2, "VI", "BOA VIAGEM", "BVG6002", 95.0),
            ],
        )
        con.execute("CREATE TABLE cobertura (id_ovt TEXT, ds TEXT, bairro TEXT, cobertura TEXT)")
        con.executemany(
            "INSERT INTO cobertura VALUES (?, ?, ?, ?)",
            [
                ("BVG6001", "VI", "BOA VIAGEM", "descoberta"),
                ("PIN6001", "VI", "PINA", "coberta"),
                ("VAR4001", "IV", "VÁRZEA", "coberta"),
            ],
        )
        con.execute("CREATE TABLE indices_bairro (bairro TEXT, ido REAL)")
        con.executemany(
            "INSERT INTO indices_bairro VALUES (?, ?)",
            [("BOA VIAGEM", 226.0), ("PINA", 165.2), ("VÁRZEA", 202.2)],
        )
        con.execute("CREATE TABLE miravec_usuarios (email TEXT, senha_hash TEXT)")
        con.execute("INSERT INTO miravec_usuarios VALUES ('a@x.org', 'hash')")
        con.commit()
    return arq


class _ClienteFakeOpenAI:
    def __init__(self, respostas):
        self.respostas = list(respostas)
        self.chamadas = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, model, messages):
        self.chamadas.append((model, messages))
        texto = self.respostas.pop(0)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=texto))])


def test_sqlite_somente_leitura_recusa_delete_e_oculta_usuarios(sqlite_teste):
    db = BancoSQLite(sqlite_teste)
    assert "miravec_usuarios" not in db.listar_tabelas()
    with pytest.raises(sqlite3.DatabaseError):
        db.consultar("DELETE FROM leituras")
    with pytest.raises(sqlite3.DatabaseError):
        db.consultar("DROP TABLE leituras")


def test_sqlite_recusa_attach_pragma_vacuum_e_tabelas_de_login(sqlite_teste, tmp_path):
    db = BancoSQLite(sqlite_teste)
    copia = tmp_path / "copia.sqlite"
    for sql in (f"ATTACH DATABASE '{sqlite_teste}' AS tudo",
                "PRAGMA query_only = OFF",
                f"VACUUM INTO '{copia}'",
                "SELECT * FROM miravec_usuarios",
                "SELECT COUNT(*) AS n FROM miravec_usuarios"):
        with pytest.raises(sqlite3.DatabaseError):
            db.consultar(sql)
    assert not copia.exists()
    assert [c["coluna"] for c in db.descrever_tabela("leituras")][:2] == ["ano", "ciclo"]
    assert db.consultar("SELECT COUNT(*) AS n FROM leituras") == [{"n": 4}]


def test_recorte_do_agente_nao_escapa_nem_altera_a_copia(sqlite_teste):
    agente_bv = auth.Usuario("c@x.org", "Cris", "agente", bairros=("BOA VIAGEM",))
    db = BancoRecortadoSQLite(sqlite_teste, agente_bv)
    try:
        for sql in (f"ATTACH DATABASE '{sqlite_teste}' AS tudo",
                    "PRAGMA query_only = OFF",
                    "DELETE FROM leituras",
                    "CREATE TEMP TABLE t (a)"):
            with pytest.raises(sqlite3.DatabaseError):
                db.consultar(sql)
        linhas = db.consultar("SELECT * FROM leituras")
        assert len(linhas) == 2 and {r["bairro"] for r in linhas} == {"BOA VIAGEM"}
        assert [c["coluna"] for c in db.descrever_tabela("leituras")][0] == "ano"
    finally:
        db.fechar()


def test_banco_com_limite_respeita_teto(sqlite_teste):
    db = BancoSQLiteComLimite(sqlite_teste, limite=2)
    linhas = db.consultar("SELECT * FROM leituras")
    assert len(linhas) == 2


def test_contar_linhas_bloqueia_sql_injection(sqlite_teste, monkeypatch):
    monkeypatch.setattr(servidor, "_obter_banco", lambda: BancoSQLiteComLimite(sqlite_teste))
    assert servidor.contar_linhas("leituras") == 4
    with pytest.raises(ValueError):
        servidor.contar_linhas("leituras; DROP TABLE leituras")
    with pytest.raises(ValueError):
        servidor.contar_linhas("miravec_usuarios")


def test_banco_recortado_isola_gerente_e_agente(sqlite_teste):
    gerente_vi = auth.Usuario("g@x.org", "Gil", "gerente_ds", ds="VI")
    db_gerente = BancoRecortadoSQLite(sqlite_teste, gerente_vi)
    try:
        assert {r["ds"] for r in db_gerente.consultar("SELECT * FROM leituras")} == {"VI"}
        assert {r["bairro"] for r in db_gerente.consultar("SELECT * FROM indices_bairro")} == {"BOA VIAGEM", "PINA"}
        with pytest.raises(sqlite3.DatabaseError):
            db_gerente.consultar("DELETE FROM leituras")
    finally:
        db_gerente.fechar()

    agente_bv = auth.Usuario("c@x.org", "Cris", "agente", bairros=("BOA VIAGEM",))
    db_agente = BancoRecortadoSQLite(sqlite_teste, agente_bv)
    try:
        assert {r["bairro"] for r in db_agente.consultar("SELECT * FROM leituras")} == {"BOA VIAGEM"}
    finally:
        db_agente.fechar()


def test_assistente_gera_sql_limpo_e_explica(monkeypatch):
    monkeypatch.setenv("MODELO", "modelo-teste-env")
    fake = _ClienteFakeOpenAI(
        [
            "```sql\nSELECT COUNT(*) AS total FROM leituras;\n```",
            "Existem 4 leituras registradas.",
        ]
    )
    gpt = AssistenteGPT("chave-falsa", cliente=fake)
    assert gpt.modelo == "modelo-teste-env"
    sql = gpt.gerar_sql("Quantas leituras?", "- leituras: id_ovt (TEXT)")
    assert sql == "SELECT COUNT(*) AS total FROM leituras;"
    resp = gpt.explicar_resultado("Quantas leituras?", [{"total": 4}])
    assert "4 leituras" in resp


def test_servidor_mcp_ferramentas_via_fastmcp_client(sqlite_teste, monkeypatch):
    from fastmcp import Client

    fake = _ClienteFakeOpenAI(
        [
            "SELECT COUNT(*) AS total FROM leituras",
            "A base possui 4 leituras.",
        ]
    )
    monkeypatch.setattr(servidor, "_obter_banco", lambda: BancoSQLiteComLimite(sqlite_teste, limite=50))
    monkeypatch.setattr(servidor, "_obter_assistente", lambda: AssistenteGPT("chave-falsa", cliente=fake))

    async def rodar():
        async with Client(servidor.mcp) as cliente:
            tools = {t.name for t in await cliente.list_tools()}
            assert tools == {
                "listar_tabelas",
                "descrever_tabela",
                "contar_linhas",
                "executar_select",
                "perguntar_ao_banco",
            }
            tabs = await cliente.call_tool("listar_tabelas", {})
            assert set(tabs.data) == {"cobertura", "indices_bairro", "leituras"}
            qtd = await cliente.call_tool("contar_linhas", {"tabela": "leituras"})
            assert qtd.data == 4
            resp = await cliente.call_tool("perguntar_ao_banco", {"pergunta": "Quantas leituras existem?"})
            assert resp.data["sql"] == "SELECT COUNT(*) AS total FROM leituras"
            assert resp.data["dados"] == [{"total": 4}]
            assert "4 leituras" in resp.data["resposta"]

    asyncio.run(rodar())


def test_listar_tabelas_nao_e_truncado_pelo_limite(sqlite_teste):
    db = BancoSQLiteComLimite(sqlite_teste, limite=1)
    assert db.listar_tabelas() == ["cobertura", "indices_bairro", "leituras"]
    assert len(db.consultar("SELECT * FROM leituras")) == 1


def test_assistente_padrao_usa_deepseek(monkeypatch):
    from mcp_server import assistente

    chamado = {}

    def _openai_fake(**kwargs):
        chamado.update(kwargs)
        return SimpleNamespace()

    monkeypatch.delenv("MODELO", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.setattr(assistente, "OpenAI", _openai_fake)
    ia = AssistenteGPT("chave-deepseek")
    assert ia.modelo == "deepseek-v4.1-flash-1017"
    assert chamado == {"api_key": "chave-deepseek", "base_url": "https://api.deepseek.com"}


