"""Acesso somente leitura aos bancos do MIRAVEC (Neon PostgreSQL e SQLite).

O SQL que chega aqui é escrito por quem usa o app ou pela IA, então a leitura é garantida
pelo banco, não pelo texto do SQL:

  * SQLite: um autorizador (`sqlite3.set_authorizer`) só deixa ler. ATTACH, PRAGMA (fora
    table_info), VACUUM INTO, escrita e as tabelas de login são recusados pelo próprio SQLite.
  * Neon: cada consulta vai como comando preparado, que o Postgres recusa se trouxer mais de
    um comando (fecha o `SET TRANSACTION READ WRITE; DELETE ...`), numa transação somente
    leitura e com tempo máximo.
  * Neon: só com um papel de leitura (NEON_LEITURA). Antes de usar a URL, confere no banco que
    o papel não altera tabela nenhuma nem lê as de login; se puder, recusa a conexão. O papel
    se cria com o SQL de docs/mcp-agente.md.
"""

import re
import sqlite3
from pathlib import Path

import pandas as pd

# Tabelas de autenticação: nunca chegam à IA nem ao SQL livre do app
TABELAS_RESTRITAS = {"miravec_usuarios", "miravec_acessos"}

TABELAS_RECORTE = (
    "leituras", "cobertura", "pontos_edl", "indices_ciclo_ds", "indices_bairro",
    "prioridade_bairros", "pontos_mapa", "grade_calor", "pendencias_leituras", "contexto_bairro",
)

TEMPO_MAXIMO_NEON = "15s"   # por consulta

# Modo visitante (sem conta): as colunas que localizam o imovel onde fica a armadilha, ou
# texto livre copiado da planilha, nem entram na copia em memoria que a IA consulta.
_COLUNA_PESSOAL = re.compile(
    r"^(lat|lon|latitude|longitude)(_|$)|_texto$|logradouro|endereco|geom|wkt|anotacao", re.IGNORECASE)


def coluna_pessoal(nome):
    return bool(_COLUNA_PESSOAL.search(nome))


def tabela_para_visitante(nome):
    """Auditoria guarda o valor original da planilha (coordenada, anotacao): fica fora."""
    return nome not in TABELAS_RESTRITAS and not nome.startswith("auditoria_")

_SQLITE_RECURSIVE = getattr(sqlite3, "SQLITE_RECURSIVE", 33)
_PRAGMAS_LIVRES = {"table_info"}   # usado por descrever_tabela
_PAPEIS_CONFERIDOS = set()          # URLs do Neon já conferidas neste processo


class PapelInseguro(RuntimeError):
    """O papel do Neon pode escrever ou ler as tabelas de login: não serve para a IA."""


def _montar_esquema(banco):
    texto = ""
    for tabela in banco.listar_tabelas():
        colunas = banco.descrever_tabela(tabela)
        lista = ", ".join(f"{c['coluna']} ({c['tipo']})" for c in colunas)
        texto += f"- {tabela}: {lista}\n"
    return texto


def _autorizador_leitura(acao, arg1, arg2, banco, origem):
    """O SQLite chama esta função para cada operação de cada comando; só a leitura passa."""
    if acao == sqlite3.SQLITE_READ:
        return sqlite3.SQLITE_DENY if arg1 in TABELAS_RESTRITAS else sqlite3.SQLITE_OK
    if acao in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, _SQLITE_RECURSIVE):
        return sqlite3.SQLITE_OK
    if acao == sqlite3.SQLITE_PRAGMA and (arg1 or "").lower() in _PRAGMAS_LIVRES:
        return sqlite3.SQLITE_OK
    return sqlite3.SQLITE_DENY   # ATTACH, outros PRAGMA, VACUUM INTO, INSERT, CREATE, BEGIN...


def _travar_sqlite(conexao):
    conexao.execute("PRAGMA query_only = ON")
    conexao.set_authorizer(_autorizador_leitura)
    return conexao


class BancoNeon:
    """Conexão somente leitura ao PostgreSQL na nuvem (Neon), com um papel só de leitura."""

    dialeto = "PostgreSQL"

    def __init__(self, url_conexao, conferir_papel=True):
        # psycopg espera postgresql:// (sem +psycopg do SQLAlchemy)
        self.url_conexao = re.sub(r"^postgres(ql)?(\+[a-z0-9]+)?://", "postgresql://", url_conexao.strip())
        if conferir_papel:
            self.conferir_papel()

    def _conectar(self):
        import psycopg

        conexao = psycopg.connect(self.url_conexao, connect_timeout=15)
        # Transação somente leitura: o banco recusa INSERT, UPDATE, DELETE e DROP
        conexao.read_only = True
        return conexao

    def _executar(self, sql, params=None):
        """Um comando só, preparado, numa transação somente leitura e com tempo máximo.

        prepare=True manda o SQL pelo protocolo estendido do Postgres, que recusa mais de um
        comando no mesmo texto; sem isso, `SET TRANSACTION READ WRITE; DELETE ...` passaria.
        """
        with self._conectar() as conexao:
            with conexao.cursor() as cursor:
                cursor.execute(f"SET LOCAL statement_timeout = '{TEMPO_MAXIMO_NEON}'")
                cursor.execute(sql, params, prepare=True)
                if cursor.description is None:
                    return []
                colunas = [coluna[0] for coluna in cursor.description]
                linhas = cursor.fetchall()
        return [dict(zip(colunas, linha)) for linha in linhas]

    def conferir_papel(self):
        """Recusa a URL se o papel puder alterar alguma tabela ou ler as tabelas de login."""
        if self.url_conexao in _PAPEIS_CONFERIDOS:
            return
        superusuario = self._executar("SELECT rolsuper FROM pg_roles WHERE rolname = current_user")
        privilegios = self._executar("""
            SELECT c.relname AS tabela,
                   has_table_privilege(c.oid, 'SELECT') AS le,
                   has_table_privilege(c.oid, 'INSERT, UPDATE, DELETE, TRUNCATE') AS altera
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f')
              AND n.nspname <> 'information_schema' AND n.nspname !~ '^pg_'
        """)
        problemas = []
        if superusuario and superusuario[0]["rolsuper"]:
            problemas.append("é superusuário")
        altera = sorted(p["tabela"] for p in privilegios if p["altera"])
        if altera:
            problemas.append(f"pode alterar {len(altera)} tabela(s), por exemplo {', '.join(altera[:3])}")
        restritas = sorted(p["tabela"] for p in privilegios if p["le"] and p["tabela"] in TABELAS_RESTRITAS)
        if restritas:
            problemas.append(f"pode ler {', '.join(restritas)}")
        if problemas:
            raise PapelInseguro(
                "O papel desta conexão " + "; ".join(problemas) + ". Para a IA e o SQL livre, use um "
                "papel só de leitura em NEON_LEITURA (SQL para criar em docs/mcp-agente.md).")
        _PAPEIS_CONFERIDOS.add(self.url_conexao)

    def consultar(self, sql):
        """Executa um SELECT e devolve uma lista de dicionários."""
        return self._executar(sql)

    def listar_tabelas(self):
        """Retorna o nome das tabelas do schema public (sem tabelas de senha/acesso)."""
        sql = """
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
            ORDER BY table_name
        """
        return [linha["table_name"] for linha in self._executar(sql)
                if linha["table_name"] not in TABELAS_RESTRITAS]

    def descrever_tabela(self, tabela):
        """Retorna as colunas e os tipos de uma tabela usando %s contra SQL Injection."""
        if tabela in TABELAS_RESTRITAS:
            raise ValueError(f"Tabela '{tabela}' não está disponível.")
        linhas = self._executar(
            """
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = %s
            ORDER BY ordinal_position
            """,
            (tabela,),
        )
        return [{"coluna": l["column_name"], "tipo": l["data_type"]} for l in linhas]

    def esquema_completo(self):
        """Monta o texto com todas as tabelas e colunas enviado ao assistente."""
        return _montar_esquema(self)


class BancoComLimite(BancoNeon):
    """Herda de BancoNeon e limita o máximo de linhas devolvidas em consultar()."""

    def __init__(self, url_conexao, limite=50, conferir_papel=True):
        super().__init__(url_conexao, conferir_papel=conferir_papel)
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
        return _travar_sqlite(sqlite3.connect(uri, uri=True))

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
    """SQLite em memória já filtrado pelo perfil do usuário (gestor, gerente_ds, agente).

    O gestor com conta lê o arquivo inteiro. O visitante (modo visitante, sem conta) sempre
    recebe a cópia em memória, mesmo vendo como gestor, e nela não há coordenadas, endereços
    nem tabelas de auditoria."""

    dialeto = "SQLite"

    def __init__(self, caminho, usuario, limite=50):
        self.caminho = Path(caminho)
        self.usuario = usuario
        self.limite = limite
        self.visitante = bool(getattr(usuario, "visitante", False))
        com_conta_de_gestor = usuario.perfil == "gestor" and not self.visitante
        self._gestor = BancoSQLiteComLimite(self.caminho, limite=limite) if com_conta_de_gestor else None
        self._con = None
        if self._gestor is None:
            if not self.caminho.exists():
                raise FileNotFoundError(
                    f"Banco SQLite não encontrado em {self.caminho}. Rode `python main.py` antes."
                )
            self._con = sqlite3.connect(":memory:", check_same_thread=False)
            self._carregar_recorte()
            # Depois da carga, só leitura: sem ATTACH o recorte não alcança o banco inteiro, e
            # sem escrita ninguém altera esta cópia, que o app compartilha entre usuários
            _travar_sqlite(self._con)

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

            tabelas = TABELAS_RECORTE
            if self.visitante and self.usuario.perfil == "gestor":
                tabelas = sorted(t for t in existentes if tabela_para_visitante(t))
            for tabela in tabelas:
                if tabela not in existentes:
                    continue
                colunas = [r[1] for r in origem.execute(f'PRAGMA table_info("{tabela}")')]
                if self.visitante:
                    colunas = [c for c in colunas if not coluna_pessoal(c)]
                if not colunas:
                    continue
                lista = ", ".join('"' + c.replace('"', '""') + '"' for c in colunas)
                df = pd.read_sql_query(f'SELECT {lista} FROM "{tabela}"', origem)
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
        if self.usuario.perfil == "gestor":
            return df   # so o visitante chega aqui: o gestor com conta le o arquivo direto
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
