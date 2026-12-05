"""dados.py -- o que o app le do pipeline, sempre recortado pelo perfil.

O app nao recalcula indice nenhum: le o banco que o pipeline (python -m pipeline)
grava em data/processed/miravec.sqlite e, no maximo, soma o que ja vem pronto.
Toda funcao recebe o usuario e devolve so a parte dele:

    gestor       o Recife inteiro
    gerente_ds   o seu distrito
    agente       os seus bairros
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

from auth import Usuario

RAIZ = Path(__file__).resolve().parents[2]
DIR_DADOS = RAIZ / "data" / "processed"
BANCO_PIPELINE = DIR_DADOS / "miravec.sqlite"

SITUACAO = {None: "lida", "F": "fechada", "E": "extraviada", "R": "recusada", "D": "desaparecida",
            "REC": "palheta recuperada", "REC-2025": "palheta recuperada", "REC-2026": "palheta recuperada"}


# O pipeline grava os motivos sem acento (ASCII); aqui so para mostrar.
ACENTOS = {"digitacao": "digitação", "situacao": "situação", "contagem descartada": "contagem descartada",
           "conferir a digitacao": "conferir a digitação", "laboratorio": "laboratório",
           "fechada/extraviada/recusada": "fechada, extraviada ou recusada", "ha contagem": "há contagem"}


def com_acento(texto: str) -> str:
    for a, b in ACENTOS.items():
        texto = texto.replace(a, b)
    return texto


def situacao(l: pd.DataFrame) -> pd.Series:
    """Lida, sem contagem ou o motivo (fechada, extraviada...) de cada leitura."""
    return pd.Series([("lida" if pd.notna(n) else "sem contagem") if pd.isna(o) else SITUACAO.get(o, o)
                      for o, n in zip(l.obs, l.n_ovos)], index=l.index)


class SemDados(Exception):
    pass


def _ler(sql: str, params: tuple = ()) -> pd.DataFrame:
    if not BANCO_PIPELINE.exists():
        raise SemDados("O pipeline ainda não rodou: falta data/processed/miravec.sqlite. "
                       "Rode o executar_windows.bat (ou python -m pipeline).")
    with sqlite3.connect(BANCO_PIPELINE) as con:
        return pd.read_sql_query(sql, con, params=params)


# --- Modo visitante: posicao aproximada (LGPD) --------------------------------------
# A ovitrampa fica numa casa: a coordenada exata identifica o morador. Quem entra sem conta
# recebe o centro de uma celula de 0,001 grau (cerca de 110 m no Recife, um quarteirao).
# A distancia ate a EDL continua exata, porque o pipeline a calcula antes, com o ponto real.
GRADE_VISITANTE_GRAUS = 0.001


def aproximar(df: pd.DataFrame, u: Usuario) -> pd.DataFrame:
    if not u.visitante or df.empty or "lat" not in df.columns:
        return df
    g = GRADE_VISITANTE_GRAUS
    return df.assign(lat=(df.lat // g + 0.5) * g, lon=(df.lon // g + 0.5) * g)


def recortar(df: pd.DataFrame, u: Usuario, col_ds: str = "ds", col_bairro: str = "bairro") -> pd.DataFrame:
    """Aplica o recorte do perfil. E a unica porta de saida dos dados."""
    if u.perfil == "gestor":
        return df
    if u.perfil == "gerente_ds":
        return df[df[col_ds] == u.ds]
    if u.perfil == "agente":
        return df[df[col_bairro].str.upper().isin(u.bairros)]
    return df.iloc[0:0]


def bairros_disponiveis() -> pd.DataFrame:
    return _ler("SELECT DISTINCT ds, bairro FROM cobertura WHERE bairro IS NOT NULL ORDER BY ds, bairro")


def ultima_execucao() -> dict:
    e = _ler("SELECT fonte, fim, linhas_leituras FROM execucoes ORDER BY fim DESC LIMIT 1")
    return e.iloc[0].to_dict() if len(e) else {}


# --- Visão geral (gestor e gerente) ---------------------------------------------

def _ido(df: pd.DataFrame) -> float | None:
    exam = df[df.n_ovos.notna()]
    pos = exam[exam.n_ovos > 0]
    return float(pos.n_ovos.sum() / len(pos)) if len(pos) else None


def indicadores(u: Usuario, conferencias: pd.DataFrame | None = None) -> dict:
    """Os quatro numeros da visao geral, no recorte do usuario."""
    l = recortar(_ler("SELECT ds, bairro, id_ovt, ano, ciclo, n_ovos, obs, dt_coleta FROM leituras "
                      "WHERE dt_coleta IS NOT NULL"), u)
    l = l.assign(mes=l.dt_coleta.str[:7])
    meses = sorted(l.mes.unique())
    mes = meses[-2] if len(meses) > 1 else (meses[-1] if meses else None)   # o ultimo esta em coleta
    mes_ant = f"{int(mes[:4]) - 1}{mes[4:]}" if mes else None
    ido_mes, ido_ant = (_ido(l[l.mes == mes]), _ido(l[l.mes == mes_ant])) if mes else (None, None)

    ultimo = l[["ano", "ciclo"]].drop_duplicates().sort_values(["ano", "ciclo"]).tail(1)
    sem_leitura = 0
    if len(ultimo):
        a, c = int(ultimo.ano.iloc[0]), int(ultimo.ciclo.iloc[0])
        uc = l[(l.ano == a) & (l.ciclo == c)]
        sem_leitura = int(uc[uc.n_ovos.isna()].id_ovt.nunique())
        ciclo_txt = f"ciclo {c} de {a}"
    else:
        ciclo_txt = "—"

    prio = recortar(_ler("SELECT * FROM prioridade_bairros"), u)
    return {
        "mes": mes, "mes_anterior": mes_ant, "ido_mes": ido_mes, "ido_ano_anterior": ido_ant,
        "pontos_quentes_sem_edl": int(prio.pontos_quentes_descobertos.sum()) if len(prio) else 0,
        "pendencias_abertas": int((pendencias(u, conferencias).status == "aberta").sum()),
        "ultimo_ciclo": ciclo_txt, "sem_leitura_ultimo_ciclo": sem_leitura,
    }


def onde_instalar(u: Usuario) -> pd.DataFrame:
    prio = recortar(_ler("SELECT * FROM prioridade_bairros ORDER BY posicao"), u)
    return prio[prio.pontos_quentes_descobertos > 0].rename(columns={
        "posicao": "posição no Recife", "bairro": "bairro", "ds": "DS",
        "pontos_quentes_descobertos": "pontos quentes sem EDL", "armadilhas": "armadilhas",
        "pct_coberta": "% coberta por EDL", "ido": "IDO"})[
        ["posição no Recife", "bairro", "DS", "pontos quentes sem EDL", "armadilhas", "% coberta por EDL", "IDO"]]


# --- Minha área (agente) ----------------------------------------------------------

def armadilhas_da_area(u: Usuario) -> pd.DataFrame:
    """Ultima leitura de cada armadilha da area, com a faixa do IDO dos ultimos 90 dias."""
    l = recortar(_ler("SELECT ds, bairro, id_ovt, ano, ciclo, n_ovos, obs, dt_coleta FROM leituras"), u)
    if l.empty:
        return l
    ultima = l.sort_values(["ano", "ciclo"]).groupby("id_ovt").tail(1).copy()
    ultima["situacao"] = situacao(ultima)
    pontos = _ler("SELECT id, classe, prioridade, lat, lon FROM pontos_mapa WHERE tipo = 'ovitrampa'")
    t = ultima.merge(pontos, left_on="id_ovt", right_on="id", how="left")
    t["mapa"] = [f"https://www.google.com/maps?q={a},{b}" if pd.notna(a) else None for a, b in zip(t.lat, t.lon)]
    t["ponto quente sem EDL"] = t.prioridade.eq("sim")
    colunas = ["armadilha", "bairro", "ciclo", "ano", "coleta", "situação", "ovos",
               "faixa do IDO (90 dias)", "ponto quente sem EDL", "mapa"]
    if u.visitante:   # o link leva a porta da casa: so para quem vai a campo
        colunas.remove("mapa")
    return t.rename(columns={"id_ovt": "armadilha", "n_ovos": "ovos", "dt_coleta": "coleta",
                             "situacao": "situação", "classe": "faixa do IDO (90 dias)"})[
        colunas].sort_values(["bairro", "armadilha"])


# --- Pendências (todos, cada um no seu recorte) --------------------------------

def chave_pendencia(r) -> str:
    return f"{r['ano']}|{r['ciclo']}|{r['id_ovt']}|{r['motivo']}"


def pendencias(u: Usuario, conferencias: pd.DataFrame | None = None) -> pd.DataFrame:
    p = _ler("""SELECT p.ano, p.ciclo, p.ds, l.bairro, p.id_ovt, p.n_ovos, p.obs, p.dt_coleta,
                       p.dt_leitura, p.dt_dig, p.motivo
                FROM pendencias_leituras p
                LEFT JOIN leituras l ON l.ano = p.ano AND l.ciclo = p.ciclo AND l.id_ovt = p.id_ovt""")
    p = recortar(p, u)
    p["chave"] = p.apply(chave_pendencia, axis=1)
    p["motivo"] = p.motivo.map(com_acento)
    p["situação"] = situacao(p)
    if conferencias is not None and len(conferencias):
        ultima = conferencias.sort_values("quando").groupby("chave").tail(1)
        p = p.merge(ultima[["chave", "status", "nota", "email", "quando"]], on="chave", how="left")
    else:
        p = p.assign(status=None, nota=None, email=None, quando=None)
    p["status"] = p.status.fillna("aberta")
    return p


# --- Mapa (todos, cada um no seu recorte) ------------------------------------------

def tem_tabela(nome: str) -> bool:
    return len(_ler("SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?", (nome,))) > 0


def pontos_do_mapa(u: Usuario) -> pd.DataFrame:
    """Ovitrampas da janela do mapa (faixa do IDO) e EDLs ativas, no recorte."""
    return recortar(_ler("SELECT * FROM pontos_mapa"), u)


def mapa_interativo(u: Usuario) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Ovitrampas e EDLs ativas do recorte, para o mapa com filtros.

    Cada ovitrampa vem com a distancia ate a EDL mais proxima de TODO o Recife (a estacao do
    bairro vizinho tambem cobre), calculada pelo pipeline. O alcance e escolhido na tela: e
    ponto quente sem EDL quem esta no 4o quartil do IDO e mais longe que o alcance de qualquer
    EDL. Com 500 m isso da exatamente a prioridade do pipeline."""
    ovt = _ler("""SELECT p.id, p.ds, p.bairro, p.lat, p.lon, p.ido, p.classe_ordem, p.classe,
                         c.dist_edl_m, COALESCE(c.edl_oculta_no_bairro, 0) AS edl_oculta
                  FROM pontos_mapa p LEFT JOIN cobertura c ON c.id_ovt = p.id
                  WHERE p.tipo = 'ovitrampa' AND p.lat IS NOT NULL""")
    edl = _ler("""SELECT p.id, p.ds, p.bairro, p.lat, p.lon, e.nome_pe, COALESCE(e.qt_edl, 1) AS qt_edl
                  FROM pontos_mapa p LEFT JOIN pontos_edl e ON e.id_edl = p.id
                  WHERE p.tipo = 'EDL' AND p.lat IS NOT NULL""")
    return aproximar(recortar(ovt, u), u), aproximar(recortar(edl, u), u)


def grade_calor(u: Usuario) -> pd.DataFrame:
    """Células de 500 m com o IDO das armadilhas de dentro (só as com 3 ou mais armadilhas)."""
    if not tem_tabela("grade_calor"):
        return pd.DataFrame()
    return recortar(_ler("SELECT * FROM grade_calor WHERE valida = 1"), u)


def contorno_bairros() -> dict | None:
    """Polígonos dos bairros (data/processed/mapa/bairros.geojson): orientam o mapa mesmo sem fundo."""
    import json
    arq = DIR_DADOS / "mapa" / "bairros.geojson"
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else None


def janela_do_mapa() -> str:
    p = _ler("SELECT janela_atual FROM persistencia_pontos_quentes")
    return p.janela_atual.iloc[0] if len(p) else ""


# --- Contexto: casos, chuva e população (gestor e gerente) -------------------------

def contexto_semanal(u: Usuario) -> pd.DataFrame:
    """IDO por semana no recorte, ao lado dos casos e da chuva do Recife inteiro."""
    if not tem_tabela("contexto_semana"):
        return pd.DataFrame()
    l = recortar(_ler("SELECT ds, bairro, n_ovos, dt_coleta FROM leituras WHERE dt_coleta IS NOT NULL"), u)
    d = pd.to_datetime(l.dt_coleta)
    l = l.assign(semana=(d - pd.to_timedelta((d.dt.weekday + 1) % 7, unit="D")).dt.strftime("%Y-%m-%d"))
    pos = l[l.n_ovos > 0]
    ido = (pos.groupby("semana").n_ovos.sum() / pos.groupby("semana").size()).rename("ido_recorte")
    exam = l[l.n_ovos.notna()].groupby("semana").size().rename("examinadas_recorte")
    c = _ler("SELECT * FROM contexto_semana")
    c["semana"] = c.semana.str[:10]
    return c.merge(ido.reset_index(), on="semana", how="left").merge(exam.reset_index(), on="semana", how="left")


def contexto_defasagem() -> pd.DataFrame:
    return _ler("SELECT * FROM contexto_defasagem") if tem_tabela("contexto_defasagem") else pd.DataFrame()


def contexto_bairro(u: Usuario) -> pd.DataFrame:
    return recortar(_ler("SELECT * FROM contexto_bairro ORDER BY posicao"), u) if tem_tabela("contexto_bairro") \
        else pd.DataFrame()


def previsao_chuva() -> pd.DataFrame:
    if not tem_tabela("clima_dia"):
        return pd.DataFrame()
    return _ler("SELECT data, chuva_mm, temp_max, temp_min FROM clima_dia WHERE tipo = 'previsao' ORDER BY data")


def fontes_externas() -> pd.DataFrame:
    # arquivo vazio (o INMET sem token devolve 0 bytes) nao contribuiu com nada e nao e citado como fonte
    return _ler("SELECT fonte, arquivo, baixado_em, licenca FROM fontes_externas WHERE bytes > 0") \
        if tem_tabela("fontes_externas") \
        else pd.DataFrame()


# ---------------------------------------------------------------- eficacia
# As tabelas de eficacia nao tem coluna de DS nem de bairro: a medida e do
# Recife inteiro. Sao poucas coortes, e recortar deixaria a comparacao sem
# poder estatistico. Por isso estas funcoes nao passam por recortar().

def _tem_tabela(nome: str) -> bool:
    if not BANCO_PIPELINE.exists():
        return False
    with sqlite3.connect(BANCO_PIPELINE) as con:
        return bool(con.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nome,)).fetchone())


def eficacia_resumo() -> pd.Series | None:
    """Uma linha: efeito no raio principal, intervalo, veredito e os testes."""
    if not _tem_tabela("eficacia_resumo"):
        return None
    df = _ler("SELECT * FROM eficacia_resumo")
    return df.iloc[0] if len(df) else None


def eficacia_por_raio() -> pd.DataFrame:
    """Teste de falsificacao: o efeito deveria crescer perto da EDL."""
    if not _tem_tabela("eficacia_sensibilidade"):
        return pd.DataFrame()
    return _ler("SELECT * FROM eficacia_sensibilidade ORDER BY raio_m")


def eficacia_coortes() -> pd.DataFrame:
    """Uma linha por data de instalacao."""
    if not _tem_tabela("eficacia_coortes"):
        return pd.DataFrame()
    return _ler("""SELECT coorte, armadilhas_tratadas, variacao_tratadas,
                          variacao_controle, efeito_ido
                   FROM eficacia_coortes ORDER BY coorte""")


def eficacia_placebo() -> pd.Series | None:
    """Mesma conta um ano antes da instalacao: deveria dar zero."""
    if not _tem_tabela("eficacia_placebo"):
        return None
    df = _ler("SELECT * FROM eficacia_placebo")
    return df.iloc[0] if len(df) else None


# ------------------------------------------------- serie historica e qualidade

def serie_por_ciclo(u: Usuario) -> pd.DataFrame:
    """IPO e IDO por ciclo, somados dentro do recorte do perfil.

    Usa indices_ciclo_ds (tem coluna ds) em vez de indices_mes, que e do
    Recife inteiro e nao poderia ser recortado.
    """
    df = _ler("SELECT ano, ciclo, ds, examinadas, positivas, ovos FROM indices_ciclo_ds")
    if u.perfil == "gerente_ds":
        df = df[df.ds == u.ds]
    elif u.perfil not in ("gestor",):
        return pd.DataFrame()
    g = (df.groupby(["ano", "ciclo"], as_index=False)
           .agg(examinadas=("examinadas", "sum"), positivas=("positivas", "sum"), ovos=("ovos", "sum")))
    g = g[g.examinadas > 0]
    g["ipo"] = 100 * g.positivas / g.examinadas
    g["ido"] = g.ovos / g.positivas.where(g.positivas > 0)
    g["ciclo_rotulo"] = g.ano.astype(str) + " · c" + g.ciclo.astype(str).str.zfill(2)
    return g.sort_values(["ano", "ciclo"])


def verificacoes() -> pd.DataFrame:
    if not _tem_tabela("verificacoes"):
        return pd.DataFrame()
    return _ler("SELECT verificacao, resultado FROM verificacoes")


AUDITORIA = {
    "auditoria_datas_coleta": "Datas de coleta corrigidas",
    "auditoria_datas_processo": "Datas do processo descartadas",
    "auditoria_chaves_ovt": "Chaves de ovitrampa normalizadas",
    "auditoria_coordenadas_ovt": "Coordenadas de ovitrampa corrigidas",
    "auditoria_contagens_ovos": "Contagens de ovos descartadas",
    "auditoria_edl": "Registros de EDL corrigidos",
}


def _armadilhas_do_recorte(u: Usuario) -> set:
    """As armadilhas (id_ovt) com leitura no recorte: é por elas que a auditoria é recortada."""
    l = _ler("SELECT DISTINCT id_ovt, ds, bairro FROM leituras WHERE id_ovt IS NOT NULL")
    return set(recortar(l, u).id_ovt)


def auditoria_do_recorte(tabela: str, u: Usuario) -> pd.DataFrame:
    """Os valores que o tratamento alterou numa tabela de auditoria, só no recorte do usuário."""
    if tabela not in AUDITORIA:
        raise ValueError(f"Tabela de auditoria desconhecida: {tabela}")
    if not _tem_tabela(tabela):
        return pd.DataFrame()
    df = _ler(f'SELECT * FROM "{tabela}"')
    if u.perfil == "gestor":
        return df
    if "ds" in df.columns:  # auditoria_edl tem DS, mas não bairro
        return recortar(df, u) if u.perfil == "gerente_ds" else df.iloc[0:0]
    coluna = "valor_tratado" if tabela == "auditoria_chaves_ovt" else "id_ovt"
    return df[df[coluna].isin(_armadilhas_do_recorte(u))]


def auditoria_resumo(u: Usuario) -> pd.DataFrame:
    """Quantos valores o tratamento alterou, por tipo, no recorte. É a conta da transparência."""
    linhas = [{"O que o pipeline alterou": rotulo, "Valores": len(auditoria_do_recorte(tab, u)), "tabela": tab}
              for tab, rotulo in AUDITORIA.items() if _tem_tabela(tab)]
    if not linhas:
        return pd.DataFrame()
    return pd.DataFrame(linhas).sort_values("Valores", ascending=False)


# Os exemplos destas mostram a coordenada original e a anotacao da planilha: o visitante ve so a contagem
AUDITORIA_SEM_EXEMPLOS_PARA_VISITANTE = {"auditoria_coordenadas_ovt", "auditoria_edl"}


def auditoria_exemplos(tabela: str, u: Usuario, n: int = 20) -> pd.DataFrame:
    if u.visitante and tabela in AUDITORIA_SEM_EXEMPLOS_PARA_VISITANTE:
        return pd.DataFrame()
    return auditoria_do_recorte(tabela, u).head(n)


def dicionario() -> pd.DataFrame:
    """O catalogo de dados que o pipeline grava: tabela, camada, grao e descricao."""
    if not _tem_tabela("catalogo"):
        return pd.DataFrame()
    return _ler("SELECT camada, tabela, grao, descricao, linhas FROM catalogo ORDER BY camada, tabela")


# --------------------------------------------- distancia, cadastro e bairros

FAIXAS_SQL = """CASE WHEN dist_edl_m <= 250 THEN '1. até 250 m'
                     WHEN dist_edl_m <= 500 THEN '2. de 250 a 500 m'
                     WHEN dist_edl_m <= 1000 THEN '3. de 500 m a 1 km'
                     ELSE '4. mais de 1 km' END"""


def por_faixa_de_distancia(u: Usuario) -> pd.DataFrame:
    """IPO e IDO por faixa de distancia ate a EDL mais proxima.

    E a conta que mostra que o IPO esta saturado: ele quase nao muda entre
    estar colado numa estacao e estar a mais de um quilometro.
    """
    df = _ler(f"""
        WITH faixa AS (
          SELECT id_ovt, ds, bairro, {FAIXAS_SQL} AS faixa
          FROM cobertura WHERE dist_edl_m IS NOT NULL)
        SELECT f.faixa, f.ds, f.bairro, f.id_ovt,
               SUM(l.examinada) AS examinadas,
               SUM(l.positiva)  AS positivas,
               SUM(CASE WHEN l.positiva = 1 THEN l.n_ovos ELSE 0 END) AS ovos
        FROM faixa f JOIN leituras l ON l.id_ovt = f.id_ovt
        GROUP BY f.faixa, f.ds, f.bairro, f.id_ovt""")
    df = recortar(df, u)
    if df.empty:
        return df
    g = (df.groupby("faixa", as_index=False)
           .agg(armadilhas=("id_ovt", "nunique"), examinadas=("examinadas", "sum"),
                positivas=("positivas", "sum"), ovos=("ovos", "sum")))
    g = g[g.examinadas > 0]
    g["ipo"] = 100 * g.positivas / g.examinadas
    g["ido"] = g.ovos / g.positivas.where(g.positivas > 0)
    return g.sort_values("faixa")


def distribuicao_de_ovos(u: Usuario) -> pd.DataFrame:
    """Quantas leituras positivas caem em cada faixa de contagem de ovos."""
    df = _ler("""SELECT ds, bairro, n_ovos FROM leituras
                 WHERE positiva = 1 AND n_ovos IS NOT NULL""")
    df = recortar(df, u)
    if df.empty:
        return df
    cortes = [0, 10, 50, 100, 250, 500, 1000, float("inf")]
    nomes = ["1 a 10", "11 a 50", "51 a 100", "101 a 250",
             "251 a 500", "501 a 1.000", "mais de 1.000"]
    df = df.assign(faixa=pd.cut(df.n_ovos, bins=cortes, labels=nomes, right=True))
    g = df.groupby("faixa", as_index=False, observed=False).size()
    g = g.rename(columns={"size": "leituras"})
    g["pct"] = 100 * g.leituras / g.leituras.sum()
    return g


def cadastro_edl(u: Usuario) -> pd.DataFrame:
    """Os locais com estacao instalada. SEM o logradouro, de proposito:
    o app pode ir para uma URL publica e endereco de imovel nao vai junto."""
    df = _ler("""SELECT id_edl, ds, bairro, nome_pe, tipo_pe, qt_edl,
                        status, data_instalacao, coord_fonte, lat, lon
                 FROM pontos_edl ORDER BY ds, bairro, nome_pe""")
    df = recortar(df, u)
    return df.drop(columns=["lat", "lon"]) if u.visitante else df


def indices_por_bairro(u: Usuario) -> pd.DataFrame:
    """IPO e IDO por bairro. O indices_bairro nao tem ds, entao o distrito
    vem da cobertura, que e quem sabe a que DS cada bairro pertence."""
    df = _ler("""SELECT b.bairro, b.examinadas, b.positivas, b.ovos, b.ipo, b.ido,
                        (SELECT c.ds FROM cobertura c
                          WHERE UPPER(c.bairro) = UPPER(b.bairro) LIMIT 1) AS ds
                 FROM indices_bairro b WHERE b.examinadas > 0""")
    return recortar(df, u).sort_values("ido", ascending=False)


def impressao_digital() -> pd.DataFrame:
    """O sha256 de cada arquivo lido e de cada script executado na ultima rodada.
    E o que permite a quem avalia repetir o pipeline e conferir que chegou no
    mesmo lugar: mesma entrada, mesmo codigo, mesmo resultado."""
    if not tem_tabela("fontes"):
        return pd.DataFrame()
    return _ler("""SELECT arquivo, tipo, bytes, sha256
                   FROM fontes
                   WHERE id_execucao = (SELECT max(id_execucao) FROM fontes)
                   ORDER BY tipo DESC, arquivo""")


def atraso_digitacao(u: Usuario) -> pd.DataFrame:
    """Dias entre a coleta no campo e a digitacao na planilha, por distrito.
    Mediana, e nao media, porque uma dezena de registros muito atrasados
    deslocaria a media e esconderia o comportamento normal do distrito."""
    df = _ler("""SELECT ds, julianday(dt_dig) - julianday(dt_coleta) AS atraso
                 FROM leituras
                 WHERE dt_dig IS NOT NULL AND dt_coleta IS NOT NULL""")
    if not len(df):
        return df
    df = df[(df.atraso >= 0) & (df.atraso < 400)]      # datas invertidas e digitacao de arquivo antigo
    df = recortar(df, u)
    if not len(df):
        return pd.DataFrame()
    g = df.groupby("ds", as_index=False).agg(dias=("atraso", "median"),
                                             leituras=("atraso", "size"))
    return g.sort_values("dias", ascending=False)


def lacunas_da_base() -> pd.DataFrame:
    """O que ainda falta na base e so a GEVACZ pode resolver. Nao e erro do
    pipeline: e informacao que nunca chegou na planilha."""
    if not tem_tabela("leituras"):
        return pd.DataFrame()
    with sqlite3.connect(BANCO_PIPELINE) as con:
        def n(sql: str) -> int:
            return con.execute(sql).fetchone()[0]
        linhas = [
            (n("SELECT count(*) FROM armadilhas WHERE lat IS NULL"),
             "armadilhas sem coordenada válida no georreferenciamento"),
            (n("SELECT count(*) FROM pontos_edl WHERE status = 'ativa' "
               "AND (data_instalacao IS NULL OR data_instalacao = '')"),
             "locais de EDL ativos sem data de instalação"),
            (n("SELECT count(*) FROM pontos_edl WHERE lat IS NULL"),
             "locais de EDL sem coordenada nem par no shapefile"),
            (n("SELECT count(*) FROM leituras WHERE n_ovos IS NULL"),
             "leituras sem contagem de ovos (casa fechada, recusa, extravio)"),
        ]
    return pd.DataFrame(linhas, columns=["Quantos", "O que falta"])
