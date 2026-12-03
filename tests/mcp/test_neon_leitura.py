"""O Neon da IA e do SQL livre: só um papel de leitura, um comando por consulta.

Os três primeiros testes rodam sem banco. O último precisa de um Postgres de teste com um
usuário que crie papéis (MIRAVEC_TESTE_PG), como o teste de bloqueio do app.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "src" / "app"))

from mcp_server import banco as modulo_banco  # noqa: E402
from mcp_server.banco import BancoNeon, PapelInseguro  # noqa: E402

URL_TESTE = os.environ.get("MIRAVEC_TESTE_PG")


def _banco_com_privilegios(monkeypatch, privilegios, superusuario=False):
    db = BancoNeon("postgresql://u:s@host/neondb", conferir_papel=False)

    def _executar_fake(sql, params=None):
        return [{"rolsuper": superusuario}] if "rolsuper" in sql else privilegios

    monkeypatch.setattr(db, "_executar", _executar_fake)
    monkeypatch.setattr(modulo_banco, "_PAPEIS_CONFERIDOS", set())
    return db


def test_papel_so_de_leitura_e_aceito(monkeypatch):
    db = _banco_com_privilegios(monkeypatch, [
        {"tabela": "leituras", "le": True, "altera": False},
        {"tabela": "miravec_usuarios", "le": False, "altera": False},
    ])
    db.conferir_papel()
    assert db.url_conexao in modulo_banco._PAPEIS_CONFERIDOS


@pytest.mark.parametrize("privilegios, superusuario, trecho", [
    ([{"tabela": "leituras", "le": True, "altera": True}], False, "pode alterar 1 tabela"),
    ([{"tabela": "miravec_usuarios", "le": True, "altera": False}], False, "pode ler miravec_usuarios"),
    ([], True, "superusuário"),
])
def test_papel_que_altera_ou_le_o_login_e_recusado(monkeypatch, privilegios, superusuario, trecho):
    db = _banco_com_privilegios(monkeypatch, privilegios, superusuario)
    with pytest.raises(PapelInseguro, match=trecho):
        db.conferir_papel()
    assert db.url_conexao not in modulo_banco._PAPEIS_CONFERIDOS


def test_consulta_vai_como_comando_preparado_e_com_tempo_maximo(monkeypatch):
    chamadas = []

    class _Cursor:
        description = [("n",)]

        def __enter__(self):
            return self

        def __exit__(self, *erro):
            return False

        def execute(self, sql, params=None, **opcoes):
            chamadas.append((sql, opcoes))

        def fetchall(self):
            return [(1,)]

    class _Conexao(_Cursor):
        def cursor(self):
            return _Cursor()

    db = BancoNeon("postgresql://u:s@host/neondb", conferir_papel=False)
    monkeypatch.setattr(db, "_conectar", lambda: _Conexao())
    assert db.consultar("SELECT 1 AS n") == [{"n": 1}]
    assert "statement_timeout" in chamadas[0][0]
    assert chamadas[1] == ("SELECT 1 AS n", {"prepare": True})


@pytest.mark.skipif(not URL_TESTE, reason="defina MIRAVEC_TESTE_PG com a URL de um Postgres de teste")
def test_papel_de_leitura_num_postgres_de_verdade():
    import psycopg
    from psycopg.conninfo import make_conninfo

    from armazenamento import Armazenamento

    papel, senha = "miravec_leitura_teste", "Leitura-de-teste-2026"
    Armazenamento(url=URL_TESTE)        # cria miravec_usuarios e miravec_acessos
    with psycopg.connect(URL_TESTE, autocommit=True) as con:
        con.execute("CREATE TABLE IF NOT EXISTS teste_leitura_dados (n integer)")
        con.execute("DELETE FROM teste_leitura_dados")
        con.execute("INSERT INTO teste_leitura_dados VALUES (1), (2)")
        if con.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (papel,)).fetchone():
            con.execute(f"DROP OWNED BY {papel}")
            con.execute(f"DROP ROLE {papel}")
        # o mesmo SQL de docs/mcp-agente.md
        con.execute(f"CREATE ROLE {papel} WITH LOGIN PASSWORD '{senha}'")
        con.execute(f"GRANT USAGE ON SCHEMA public TO {papel}")
        con.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {papel}")
        con.execute(f"REVOKE SELECT ON miravec_usuarios, miravec_acessos FROM {papel}")
        con.execute(f"ALTER ROLE {papel} SET default_transaction_read_only = on")
    try:
        with pytest.raises(PapelInseguro):
            BancoNeon(URL_TESTE)            # o dono do banco altera tabelas: recusado
        db = BancoNeon(make_conninfo(URL_TESTE, user=papel, password=senha))
        assert "teste_leitura_dados" in db.listar_tabelas()
        assert db.consultar("SELECT COUNT(*) AS n FROM teste_leitura_dados") == [{"n": 2}]
        for sql in ("SELECT * FROM miravec_usuarios",
                    "SET TRANSACTION READ WRITE; DELETE FROM teste_leitura_dados",
                    "COMMIT; DELETE FROM teste_leitura_dados",
                    "DELETE FROM teste_leitura_dados"):
            with pytest.raises(psycopg.Error):
                db.consultar(sql)
        assert db.consultar("SELECT COUNT(*) AS n FROM teste_leitura_dados") == [{"n": 2}]
    finally:
        with psycopg.connect(URL_TESTE, autocommit=True) as con:
            con.execute(f"DROP OWNED BY {papel}")
            con.execute(f"DROP ROLE {papel}")
            con.execute("DROP TABLE teste_leitura_dados")
