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
BANCO_PIPELINE = RAIZ / "data" / "processed" / "miravec.sqlite"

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
    return t.rename(columns={"id_ovt": "armadilha", "n_ovos": "ovos", "dt_coleta": "coleta",
                             "situacao": "situação", "classe": "faixa do IDO (90 dias)"})[
        ["armadilha", "bairro", "ciclo", "ano", "coleta", "situação", "ovos",
         "faixa do IDO (90 dias)", "ponto quente sem EDL", "mapa"]].sort_values(["bairro", "armadilha"])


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


def grade_calor(u: Usuario) -> pd.DataFrame:
    """Células de 500 m com o IDO das armadilhas de dentro (só as com 3 ou mais armadilhas)."""
    if not tem_tabela("grade_calor"):
        return pd.DataFrame()
    return recortar(_ler("SELECT * FROM grade_calor WHERE valida = 1"), u)


def contorno_bairros() -> dict | None:
    """Polígonos dos bairros (data/processed/mapa/bairros.geojson): orientam o mapa mesmo sem fundo."""
    import json
    arq = RAIZ / "data" / "processed" / "mapa" / "bairros.geojson"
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
    return _ler("SELECT fonte, arquivo, baixado_em, licenca FROM fontes_externas") if tem_tabela("fontes_externas") \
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
    """As armadilhas (id_ovt) com leitura no recorte: e por elas que a auditoria e recortada."""
    l = _ler("SELECT DISTINCT id_ovt, ds, bairro FROM leituras WHERE id_ovt IS NOT NULL")
    return set(recortar(l, u).id_ovt)


def auditoria_do_recorte(tabela: str, u: Usuario) -> pd.DataFrame:
    """Os valores que o tratamento alterou numa tabela de auditoria, so no recorte do usuario.

    As tabelas de auditoria nao tem bairro. O cadastro de EDL e recortado pelo DS; as outras,
    pelas armadilhas com leitura no recorte. Armadilha sem leitura nenhuma fica de fora para
    quem nao e gestor: sem leitura, nao da para saber o distrito dela.
    """
    if tabela not in AUDITORIA:
        raise ValueError(f"Tabela de auditoria desconhecida: {tabela}")
    if not _tem_tabela(tabela):
        return pd.DataFrame()
    df = _ler(f'SELECT * FROM "{tabela}"')
    if u.perfil == "gestor":
        return df
    if "ds" in df.columns:                      # auditoria_edl: tem DS, mas nao bairro
        return recortar(df, u) if u.perfil == "gerente_ds" else df.iloc[0:0]
    coluna = "valor_tratado" if tabela == "auditoria_chaves_ovt" else "id_ovt"
    return df[df[coluna].isin(_armadilhas_do_recorte(u))]


def auditoria_resumo(u: Usuario) -> pd.DataFrame:
    """Quantos valores o tratamento alterou, por tipo, no recorte. E a conta da transparencia."""
    linhas = [{"O que o pipeline alterou": rotulo, "Valores": len(auditoria_do_recorte(tab, u)), "tabela": tab}
              for tab, rotulo in AUDITORIA.items() if _tem_tabela(tab)]
    if not linhas:
        return pd.DataFrame()
    return pd.DataFrame(linhas).sort_values("Valores", ascending=False)


def auditoria_exemplos(tabela: str, u: Usuario, n: int = 20) -> pd.DataFrame:
    return auditoria_do_recorte(tabela, u).head(n)


def dicionario() -> pd.DataFrame:
    """O catalogo de dados que o pipeline grava: tabela, camada, grao e descricao."""
    if not _tem_tabela("catalogo"):
        return pd.DataFrame()
    return _ler("SELECT camada, tabela, grao, descricao, linhas FROM catalogo ORDER BY camada, tabela")
