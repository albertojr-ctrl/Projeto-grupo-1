"""Acesso somente leitura aos bancos do MIRAVEC (Neon PostgreSQL e SQLite local).

Implementa as classes da Aula 11 (BancoNeon e herança BancoComLimite) e as extensões
polimórficas para o SQLite analítico do pipeline (BancoSQLite, BancoSQLiteComLimite e
BancoRecortadoSQLite com isolamento por perfil no servidor).
"""

from __future__ import annotations

import re
import sqlite3
import threading
from pathlib import Path
from typing import Any

import pandas as pd

TABELAS_RESTRITAS = {"miravec_usuarios", "miravec_acessos"}

TABELAS_RECORTE = (
    "leituras",
    "cobertura",
    "pontos_edl",
    "indices_ciclo_ds",
    "indices_bairro",
    "prioridade_bairros",
    "pontos_mapa",
    "grade_calor",
    "pendencias_leituras",
    "contexto_bairro",
)


class _BaseBanco:
    """Comportamento compartilhado para montagem de esquema e formatação."""

    dialeto: str = "SQL"

    def listar_tabelas(self) -> list[str]:
        raise NotImplementedError

    def descrever_tabela(self, tabela: str) -> list[dict[str, str]]:
        raise NotImplementedError

    def consultar(self, sql: str) -> list[dict[str, Any]]:
        raise NotImplementedError

    def esquema_completo(self) -> str:
        """Monta um texto com todas as tabelas e colunas (enviado ao GPT)."""
        linhas = []
        for tabela in self.listar_tabelas():
            colunas = self.descrever_tabela(tabela)
            lista = ", ".join(f"{c['coluna']} ({c['tipo']})" for c in colunas)
            linhas.append(f"- {tabela}: {lista}")
        return "\n".join(linhas) + ("\n" if linhas else "")


class BancoNeon(_BaseBanco):
    """Conexão somente leitura ao PostgreSQL na nuvem (Neon)."""

    dialeto = "PostgreSQL"

    def __init__(self, url_conexao: str):
        # psycopg espera postgresql:// (sem +psycopg do SQLAlchemy)
        self.url_conexao = re.sub(r"^postgres(ql)?(\+[a-z0-9]+)?://", "postgresql://", url_conexao.strip())

    def _conectar(self):
        import psycopg

        conexao = psycopg.connect(self.url_conexao, connect_timeout=15)
        # Modo somente leitura: o banco recusa INSERT, UPDATE, DELETE, DROP...
        conexao.read_only = True
        return conexao

    def consultar(self, sql: str) -> list[dict[str, Any]]:
        """Executa um SELECT e devolve uma lista de dicionários."""
        with self._conectar() as conexao:
            with conexao.cursor() as cursor:
                cursor.execute(sql)
                if cursor.description is None:
                    return []
                colunas = [col[0] for col in cursor.description]
                return [dict(zip(colunas, linha)) for linha in cursor.fetchall()]

    def listar_tabelas(self) -> list[str]:
        """Retorna o nome das tabelas do schema public (excluindo tabelas sensíveis de auth)."""
        sql = """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
            ORDER BY table_name
        """
        return [
            linha["table_name"]
            for linha in BancoNeon.consultar(self, sql)
            if linha["table_name"] not in TABELAS_RESTRITAS
        ]

    def descrever_tabela(self, tabela: str) -> list[dict[str, str]]:
        """Retorna as colunas e os tipos de uma tabela (com %s contra SQL Injection)."""
        if tabela in TABELAS_RESTRITAS:
            raise ValueError(f"Tabela '{tabela}' não está disponível.")
        with self._conectar() as conexao:
            with conexao.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT column_name, data_type
                    FROM information_schema.columns
                    WHERE table_schema = 'public' AND table_name = %s
                    ORDER BY ordinal_position
                    """,
                    (tabela,),
                )
                return [{"coluna": c, "tipo": t} for c, t in cursor.fetchall()]


class BancoComLimite(BancoNeon):
    """Herda de BancoNeon e limita o número de linhas devolvidas em consultar()."""

    def __init__(self, url_conexao: str, limite: int = 50):
        super().__init__(url_conexao)
        self.limite = limite

    def consultar(self, sql: str) -> list[dict[str, Any]]:
        return super().consultar(sql)[: self.limite]


class BancoSQLite(_BaseBanco):
    """Conexão somente leitura ao SQLite analítico gerado pelo pipeline MIRAVEC."""

    dialeto = "SQLite"

    def __init__(self, caminho: str | Path):
        self.caminho = Path(caminho)
        if not self.caminho.exists():
            raise FileNotFoundError(
                f"Banco SQLite não encontrado em {self.caminho}. Rode `python -m pipeline` antes."
            )

    def _conectar(self):
        uri = f"file:{self.caminho.resolve().as_posix()}?mode=ro"
        conexao = sqlite3.connect(uri, uri=True)
        conexao.execute("PRAGMA query_only = ON")
        return conexao

    def consultar(self, sql: str) -> list[dict[str, Any]]:
        """Executa um SELECT e devolve uma lista de dicionários."""
        with self._conectar() as conexao:
            cursor = conexao.execute(sql)
            if cursor.description is None:
                return []
            colunas = [col[0] for col in cursor.description]
            return [dict(zip(colunas, linha)) for linha in cursor.fetchall()]

    def listar_tabelas(self) -> list[str]:
        """Retorna as tabelas analíticas/tratadas disponíveis no SQLite."""
        sql = """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
            ORDER BY name
        """
        return [
            linha["name"]
            for linha in BancoSQLite.consultar(self, sql)
            if linha["name"] not in TABELAS_RESTRITAS
        ]

    def descrever_tabela(self, tabela: str) -> list[dict[str, str]]:
        """Retorna as colunas e os tipos de uma tabela validando o nome antes."""
        if tabela not in self.listar_tabelas():
            raise ValueError(f"Tabela '{tabela}' não existe.")
        with self._conectar() as conexao:
            cursor = conexao.execute(f'PRAGMA table_info("{tabela}")')
            return [{"coluna": r[1], "tipo": r[2] or "TEXT"} for r in cursor.fetchall()]


class BancoSQLiteComLimite(BancoSQLite):
    """Herda de BancoSQLite e limita o número de linhas devolvidas em consultar()."""

    def __init__(self, caminho: str | Path, limite: int = 50):
        super().__init__(caminho)
        self.limite = limite

    def consultar(self, sql: str) -> list[dict[str, Any]]:
        return super().consultar(sql)[: self.limite]


class BancoRecortadoSQLite(_BaseBanco):
    """Banco SQLite em memória já recortado pelo perfil do usuário (gestor, gerente_ds, agente).

    Garante que mesmo que um prompt peça dados de outro distrito ou bairro, o SQL só
    enxergue o recorte autorizado para o usuário autenticado.
    """

    dialeto = "SQLite"

    def __init__(self, caminho: str | Path, usuario, limite: int = 50):
        self.caminho = Path(caminho)
        self.usuario = usuario
        self.limite = limite
        self._lock = threading.Lock()
        self._gestor_db: BancoSQLiteComLimite | None = None
        self._con: sqlite3.Connection | None = None

        if not self.caminho.exists():
            raise FileNotFoundError(
                f"Banco SQLite não encontrado em {self.caminho}. Rode `python -m pipeline` antes."
            )

        if usuario.perfil == "gestor":
            self._gestor_db = BancoSQLiteComLimite(self.caminho, limite=limite)
            return

        self._con = sqlite3.connect(":memory:", check_same_thread=False)
        self._carregar_recorte()
        # Ativa modo somente leitura depois de popular o recorte em memória
        self._con.execute("PRAGMA query_only = ON")

    def _carregar_recorte(self) -> None:
        uri = f"file:{self.caminho.resolve().as_posix()}?mode=ro"
        with sqlite3.connect(uri, uri=True) as origem:
            existentes = {
                r[0]
                for r in origem.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
                )
            }
            bairros_ds: set[str] = set()
            if self.usuario.perfil == "gerente_ds" and "cobertura" in existentes:
                cob_ds = pd.read_sql_query(
                    "SELECT DISTINCT bairro FROM cobertura WHERE ds = ? AND bairro IS NOT NULL",
                    origem,
                    params=(self.usuario.ds,),
                )
                bairros_ds = {str(b).upper() for b in cob_ds["bairro"]}

            bairros_agente = {b.upper() for b in getattr(self.usuario, "bairros", ())}
            leituras_bairro = None
            if self.usuario.perfil == "agente" and "leituras" in existentes:
                leituras_bairro = pd.read_sql_query(
                    "SELECT DISTINCT ano, ciclo, id_ovt, bairro FROM leituras WHERE bairro IS NOT NULL",
                    origem,
                )

            for tabela in TABELAS_RECORTE:
                if tabela not in existentes:
                    continue
                df = pd.read_sql_query(f'SELECT * FROM "{tabela}"', origem)
                if tabela == "pendencias_leituras" and "bairro" not in df.columns and leituras_bairro is not None:
                    df = df.merge(leituras_bairro, on=["ano", "ciclo", "id_ovt"], how="left")

                filtrado = self._filtrar_df(df, bairros_ds, bairros_agente)
                if filtrado is None:
                    continue
                filtrado.to_sql(tabela, self._con, if_exists="replace", index=False)
        self._con.commit()

    def _filtrar_df(
        self, df: pd.DataFrame, bairros_ds: set[str], bairros_agente: set[str]
    ) -> pd.DataFrame | None:
        if self.usuario.perfil == "gerente_ds":
            if "ds" in df.columns:
                return df[df["ds"] == self.usuario.ds]
            if "bairro" in df.columns and bairros_ds:
                return df[df["bairro"].astype(str).str.upper().isin(bairros_ds)]
            return None
        if self.usuario.perfil == "agente":
            if "bairro" in df.columns:
                return df[df["bairro"].astype(str).str.upper().isin(bairros_agente)]
            return None
        return df.iloc[0:0]

    def consultar(self, sql: str) -> list[dict[str, Any]]:
        if self._gestor_db is not None:
            return self._gestor_db.consultar(sql)
        with self._lock:
            cursor = self._con.execute(sql)
            if cursor.description is None:
                return []
            colunas = [col[0] for col in cursor.description]
            return [dict(zip(colunas, linha)) for linha in cursor.fetchall()[: self.limite]]

    def listar_tabelas(self) -> list[str]:
        if self._gestor_db is not None:
            return self._gestor_db.listar_tabelas()
        with self._lock:
            cursor = self._con.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
            return [r[0] for r in cursor.fetchall() if r[0] not in TABELAS_RESTRITAS]

    def descrever_tabela(self, tabela: str) -> list[dict[str, str]]:
        if self._gestor_db is not None:
            return self._gestor_db.descrever_tabela(tabela)
        if tabela not in self.listar_tabelas():
            raise ValueError(f"Tabela '{tabela}' não existe.")
        with self._lock:
            cursor = self._con.execute(f'PRAGMA table_info("{tabela}")')
            return [{"coluna": r[1], "tipo": r[2] or "TEXT"} for r in cursor.fetchall()]

    def fechar(self) -> None:
        if self._con is not None:
            self._con.close()
            self._con = None
