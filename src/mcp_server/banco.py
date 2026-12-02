"""Acesso somente leitura aos bancos do MIRAVEC (Aula 11: BancoNeon e BancoComLimite)."""

import re
import sqlite3
from pathlib import Path

import pandas as pd

# Tabelas de autenticação nunca ficam visíveis para a IA
TABELAS_RESTRITAS = {"miravec_usuarios", "miravec_acessos"}

TABELAS_RECORTE = (
    "leituras", "cobertura", "pontos_edl", "indices_ciclo_ds", "indices_bairro",
    "prioridade_bairros", "pontos_mapa", "grade_calor", "pendencias_leituras", "contexto_bairro",
)


def _montar_esquema(banco):
    texto = ""
    for tabela in banco.listar_tabelas():
        colunas = banco.descrever_tabela(tabela)
        lista = ", ".join(f"{c['coluna']} ({c['tipo']})" for c in colunas)
        texto += f"- {tabela}: {lista}\n"
    return texto


class BancoNeon:
    """Conexão somente leitura ao PostgreSQL na nuvem (Neon)."""

    dialeto = "PostgreSQL"

    def __init__(self, url_conexao):
        # psycopg espera postgresql:// (sem +psycopg do SQLAlchemy)
        self.url_conexao = re.sub(r"^postgres(ql)?(\+[a-z0-9]+)?://", "postgresql://", url_conexao.strip())

    def _conectar(self):
        import psycopg

        conexao = psycopg.connect(self.url_conexao, connect_timeout=15)
        # Modo somente leitura: o banco recusa INSERT, UPDATE, DELETE e DROP
        conexao.read_only = True
        return conexao

    def consultar(self, sql):
        """Executa um SELECT e devolve uma lista de dicionários."""
        with self._conectar() as conexao:
            with conexao.cursor() as cursor:
                cursor.execute(sql)
                if cursor.description is None:
                    return []
                colunas = [coluna[0] for coluna in cursor.description]
                linhas = cursor.fetchall()
        return [dict(zip(colunas, linha)) for linha in linhas]

    def listar_tabelas(self):
        """Retorna o nome das tabelas do schema public (sem tabelas de senha/acesso)."""
        sql = """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
            ORDER BY table_name
        """
        return [linha["table_name"] for linha in BancoNeon.consultar(self, sql)
                if linha["table_name"] not in TABELAS_RESTRITAS]

    def descrever_tabela(self, tabela):
        """Retorna as colunas e os tipos de uma tabela usando %s contra SQL Injection."""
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

    def esquema_completo(self):
        """Monta o texto com todas as tabelas e colunas enviado ao assistente."""
        return _montar_esquema(self)


class BancoComLimite(BancoNeon):
    """Herda de BancoNeon e limita o máximo de linhas devolvidas em consultar()."""

    def __init__(self, url_conexao, limite=50):
        super().__init__(url_conexao)
        self.limite = limite

    def consultar(self, sql):
        linhas = super().consultar(sql)
        return linhas[: self.limite]


class BancoSQLite:
    """Mesma interface do BancoNeon, lendo o miravec.sqlite local em modo somente leitura."""

    dialeto = "SQLite"

    def __init__(self, caminho):
        self.caminho = Path(caminho)
        if not self.caminho.exists():
            raise FileNotFoundError(
                f"Banco SQLite não encontrado em {self.caminho}. Rode `python main.py` antes."
            )

    def _conectar(self):
        uri = f"file:{self.caminho.resolve().as_posix()}?mode=ro"
        conexao = sqlite3.connect(uri, uri=True)
        conexao.execute("PRAGMA query_only = ON")
        return conexao

    def consultar(self, sql):
        with self._conectar() as conexao:
            cursor = conexao.execute(sql)
            if cursor.description is None:
                return []
            colunas = [coluna[0] for coluna in cursor.description]
            linhas = cursor.fetchall()
        return [dict(zip(colunas, linha)) for linha in linhas]

    def listar_tabelas(self):
        sql = "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        return [linha["name"] for linha in BancoSQLite.consultar(self, sql)
                if linha["name"] not in TABELAS_RESTRITAS]

    def descrever_tabela(self, tabela):
        if tabela not in self.listar_tabelas():
            raise ValueError(f"Tabela '{tabela}' não existe.")
        with self._conectar() as conexao:
            cursor = conexao.execute(f'PRAGMA table_info("{tabela}")')
            return [{"coluna": r[1], "tipo": r[2] or "TEXT"} for r in cursor.fetchall()]

    def esquema_completo(self):
        return _montar_esquema(self)


class BancoSQLiteComLimite(BancoSQLite):
    """Herda de BancoSQLite e limita o máximo de linhas devolvidas em consultar()."""

    def __init__(self, caminho, limite=50):
        super().__init__(caminho)
        self.limite = limite

    def consultar(self, sql):
        linhas = super().consultar(sql)
        return linhas[: self.limite]


class BancoRecortadoSQLite:
    """SQLite em memória já filtrado pelo perfil do usuário (gestor, gerente_ds, agente)."""

    dialeto = "SQLite"

    def __init__(self, caminho, usuario, limite=50):
        self.caminho = Path(caminho)
        self.usuario = usuario
        self.limite = limite
        self._gestor = BancoSQLiteComLimite(self.caminho, limite=limite) if usuario.perfil == "gestor" else None
        self._con = None
        if self._gestor is None:
            if not self.caminho.exists():
                raise FileNotFoundError(
                    f"Banco SQLite não encontrado em {self.caminho}. Rode `python main.py` antes."
                )
            self._con = sqlite3.connect(":memory:", check_same_thread=False)
            self._carregar_recorte()
            self._con.execute("PRAGMA query_only = ON")

    def _carregar_recorte(self):
        uri = f"file:{self.caminho.resolve().as_posix()}?mode=ro"
        with sqlite3.connect(uri, uri=True) as origem:
            existentes = {r[0] for r in origem.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
            )}
            bairros_ds = set()
            if self.usuario.perfil == "gerente_ds" and "cobertura" in existentes:
                cob = pd.read_sql_query(
                    "SELECT DISTINCT bairro FROM cobertura WHERE ds = ? AND bairro IS NOT NULL",
                    origem, params=(self.usuario.ds,),
                )
                bairros_ds = {str(b).upper() for b in cob["bairro"]}

            bairros_agente = {b.upper() for b in getattr(self.usuario, "bairros", ())}
            leituras_bairro = None
            if self.usuario.perfil == "agente" and "leituras" in existentes:
                leituras_bairro = pd.read_sql_query(
                    "SELECT DISTINCT ano, ciclo, id_ovt, bairro FROM leituras WHERE bairro IS NOT NULL", origem
                )

            for tabela in TABELAS_RECORTE:
                if tabela not in existentes:
                    continue
                df = pd.read_sql_query(f'SELECT * FROM "{tabela}"', origem)
                if tabela == "pendencias_leituras" and "bairro" not in df.columns and leituras_bairro is not None:
                    df = df.merge(leituras_bairro, on=["ano", "ciclo", "id_ovt"], how="left")
                filtrado = self._filtrar(df, bairros_ds, bairros_agente)
                if filtrado is not None:
                    filtrado.to_sql(tabela, self._con, if_exists="replace", index=False)
        self._con.commit()

    def _filtrar(self, df, bairros_ds, bairros_agente):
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

    def consultar(self, sql):
        if self._gestor is not None:
            return self._gestor.consultar(sql)
        cursor = self._con.execute(sql)
        if cursor.description is None:
            return []
        colunas = [coluna[0] for coluna in cursor.description]
        return [dict(zip(colunas, linha)) for linha in cursor.fetchall()[: self.limite]]

    def listar_tabelas(self):
        if self._gestor is not None:
            return self._gestor.listar_tabelas()
        cursor = self._con.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
        return [r[0] for r in cursor.fetchall() if r[0] not in TABELAS_RESTRITAS]

    def descrever_tabela(self, tabela):
        if self._gestor is not None:
            return self._gestor.descrever_tabela(tabela)
        if tabela not in self.listar_tabelas():
            raise ValueError(f"Tabela '{tabela}' não existe.")
        cursor = self._con.execute(f'PRAGMA table_info("{tabela}")')
        return [{"coluna": r[1], "tipo": r[2] or "TEXT"} for r in cursor.fetchall()]

    def esquema_completo(self):
        return _montar_esquema(self)

    def fechar(self):
        if self._con is not None:
            self._con.close()
            self._con = None
