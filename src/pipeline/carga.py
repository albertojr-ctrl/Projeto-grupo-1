"""Carga e rastreabilidade.

    impressao_digital()  SHA-256 de cada planilha, shapefile, resposta de API e arquivo de código.
                         Se nada mudou desde a última execução boa, o pipeline não refaz o trabalho.
    gravar_banco()       tudo num SQLite (um arquivo, sem servidor), trocado de uma vez: se algo
                         falha no meio, o banco anterior fica intacto. `execucoes` e `fontes`
                         guardam o histórico de cada carga.
    catalogo()           camada, grão e descrição de cada tabela (bruto, tratado, analítico, controle).
"""
import hashlib
import os
import platform
import shutil
import sqlite3

import numpy as np
import pandas as pd

from .config import ARQ_BANCO, ARQ_MANIFESTO, DIR_BRUTOS, DIR_SAIDA, RAIZ


def sha256(caminho):
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def impressao_digital(incluir_brutos=True):
    """SHA-256 das entradas e do código: mudar uma regra muda o resultado tanto quanto mudar um dado."""
    brutos = sorted(p for p in DIR_BRUTOS.rglob("*") if p.is_file() and "readme" not in p.name.lower()) \
        if incluir_brutos else []
    codigo = sorted(list((RAIZ / "src" / "pipeline").rglob("*.py")) + list((RAIZ / "web").glob("*.html")))
    linhas = [dict(arquivo=str(p.relative_to(RAIZ)), tipo=t, bytes=p.stat().st_size, sha256=sha256(p))
              for ps, t in ((brutos, "dado"), (codigo, "codigo")) for p in ps]
    return pd.DataFrame(linhas)


def nada_mudou(digital):
    if not ARQ_MANIFESTO.exists() or not ARQ_BANCO.exists() or not (DIR_SAIDA / "miravec_app.html").exists():
        return False
    ant = pd.read_csv(ARQ_MANIFESTO)
    return sorted(ant.arquivo + " " + ant.sha256) == sorted(digital.arquivo + " " + digital.sha256)


# --- Escrita ---------------------------------------------------------------------------------

def para_saida(df):
    """Datas como texto ISO, booleanos como TRUE/FALSE, números inteiros sem ".0"."""
    out = df.copy()
    for c in out.columns:
        s = out[c]
        if pd.api.types.is_datetime64_any_dtype(s):
            out[c] = s.dt.strftime("%Y-%m-%d")
        elif pd.api.types.is_bool_dtype(s):
            out[c] = s.map({True: "TRUE", False: "FALSE"})
        elif pd.api.types.is_float_dtype(s):
            v = s.dropna()
            if len(v) and np.isfinite(v).all() and (v == v.round()).all() and v.abs().max() < 2**53:
                out[c] = s.astype("Int64")
        elif s.dtype == object and s.map(lambda x: isinstance(x, (bool, np.bool_))).any():
            out[c] = s.map(lambda x: "TRUE" if x is True or x is np.True_ else
                           "FALSE" if x is False or x is np.False_ else x)
    return out


def gravar_csv(df, caminho):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    para_saida(df).to_csv(caminho, index=False, na_rep="", lineterminator="\n")


def _para_sqlite(df):
    out = df.copy()
    for c in out.columns:
        s = out[c]
        if pd.api.types.is_datetime64_any_dtype(s):
            out[c] = s.dt.strftime("%Y-%m-%d")
        elif pd.api.types.is_bool_dtype(s):
            out[c] = s.astype(int)
        elif s.dtype == object or pd.api.types.is_string_dtype(s):
            out[c] = s.map(lambda x: None if x is None or (isinstance(x, float) and np.isnan(x)) else
                           int(x) if isinstance(x, (bool, np.bool_)) else
                           x.strftime("%Y-%m-%d") if isinstance(x, pd.Timestamp) else x).astype(object)
    return out


def gravar_banco(tabelas, digital, inicio, fonte):
    """Grava numa cópia e troca o arquivo no fim: o banco nunca fica pela metade."""
    DIR_SAIDA.mkdir(parents=True, exist_ok=True)
    tmp = ARQ_BANCO.with_suffix(".sqlite.tmp")
    if ARQ_BANCO.exists():
        shutil.copyfile(ARQ_BANCO, tmp)
    elif tmp.exists():
        tmp.unlink()
    id_exec = inicio.strftime("%Y%m%d%H%M%S")
    con = sqlite3.connect(tmp)
    try:
        for nome, df in tabelas.items():
            _para_sqlite(df).to_sql(nome, con, if_exists="replace", index=False)
        _acrescentar(con, "fontes", digital.assign(id_execucao=id_exec))
        _acrescentar(con, "execucoes", pd.DataFrame([dict(
            fonte=fonte, id_execucao=id_exec, inicio=inicio.strftime("%Y-%m-%d %H:%M:%S"),
            fim=pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"), linhas_leituras=len(tabelas["leituras"]),
            arquivos=len(digital), versao_python=platform.python_version())]))
        for sql in ("CREATE INDEX IF NOT EXISTS ix_leituras_ovt ON leituras (id_ovt, ano, ciclo)",
                    "CREATE INDEX IF NOT EXISTS ix_leituras_data ON leituras (dt_coleta)",
                    "CREATE INDEX IF NOT EXISTS ix_cobertura_ovt ON cobertura (id_ovt)"):
            con.execute(sql)
        con.commit()
        contagem = pd.DataFrame([(t, con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]) for (t,) in
                                 con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")],
                                columns=["tabela", "linhas"])
    finally:
        con.close()
    os.replace(tmp, ARQ_BANCO)
    return contagem


def _acrescentar(con, nome, df):
    """Acrescenta linhas; se a tabela antiga não tem uma coluna nova, ela ganha a coluna."""
    existe = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nome,)).fetchone()
    if existe:
        tem = {r[1] for r in con.execute(f'PRAGMA table_info("{nome}")')}
        for c in df.columns:
            if c not in tem:
                con.execute(f'ALTER TABLE "{nome}" ADD COLUMN "{c}"')
    _para_sqlite(df).to_sql(nome, con, if_exists="append", index=False)


# --- Catálogo -------------------------------------------------------------------------------

CATALOGO = [
    # tabela, camada, grão, descrição
    ("neon: monitoramento", "bruto", "celula de ciclo da planilha", "Leituras de ovitrampa gravadas pelo ETL-GEVACZ (tipadas, sem limpeza)"),
    ("neon: cadastro", "bruto", "armadilha", "Georreferenciamento das ovitrampas gravado pelo ETL-GEVACZ"),
    ("neon: miravec_planilha_edl", "bruto", "celula", "Abas do cadastro de EDL, celula a celula (python -m pipeline.extracao.neon carregar)"),
    ("neon: miravec_shapefiles", "bruto", "feicao", "Shapefiles de EDL e de bairros: atributos em JSON e geometria em WKT"),
    ("neon: miravec_cargas", "bruto", "arquivo", "Historico das cargas: arquivo de origem, SHA-256 e data"),
    ("neon: miravec_externas", "bruto", "resposta de API", "Respostas brutas do InfoDengue, Open-Meteo, IBGE e INMET, com SHA-256"),
    ("leituras", "tratado", "armadilha x ano x ciclo", "Leituras de ovitrampa limpas, com coordenada; base de todos os indices"),
    ("armadilhas", "tratado", "armadilha", "Coordenada de cada ovitrampa, convertida para grau decimal"),
    ("pontos_edl", "tratado", "local de EDL", "Cadastro unificado de EDL dos 8 distritos, com data de instalacao e coordenada"),
    ("cobertura", "tratado", "armadilha", "Distancia de cada ovitrampa a EDL mais proxima e classe de cobertura"),
    ("casos_semana", "tratado", "semana epidemiologica x doenca", "Casos notificados e estimados no Recife (InfoDengue)"),
    ("clima_dia", "tratado", "dia", "Chuva e temperatura diarias no Recife (Open-Meteo e INMET A301)"),
    ("populacao_bairro", "tratado", "bairro", "Populacao residente por bairro (IBGE, Censo 2022)"),
    ("indices_ciclo_ds", "analitico", "ano x ciclo x distrito", "IPO e IDO por ciclo e distrito"),
    ("indices_bairro", "analitico", "bairro", "IPO e IDO por bairro (periodo inteiro)"),
    ("indices_mes", "analitico", "mes", "IPO e IDO por mes de coleta"),
    ("prioridade_bairros", "analitico", "bairro", "Ranking de onde instalar: pontos quentes sem EDL (ultimos 90 dias)"),
    ("pontos_mapa", "analitico", "armadilha ou EDL", "Pontos do mapa do app: faixa do IDO (quartis) e EDLs ativas"),
    ("grade_calor", "analitico", "celula de 500 m", "Mapa de calor: IDO das armadilhas de cada celula nos ultimos 90 dias"),
    ("eficacia_coortes", "analitico", "data de instalacao", "Diferenca em diferencas por coorte de EDL"),
    ("eficacia_sensibilidade", "analitico", "raio", "Efeito no IDO a 250, 350 e 500 m, com intervalo de 95%"),
    ("eficacia_resumo", "analitico", "resultado", "Resumo da eficacia"),
    ("eficacia_placebo", "analitico", "teste", "Teste placebo: a mesma conta um ano antes da instalacao"),
    ("persistencia_pontos_quentes", "analitico", "resultado", "Os pontos quentes de hoje ja eram quentes um ano antes?"),
    ("contexto_semana", "analitico", "semana epidemiologica", "IDO, casos, chuva e temperatura na mesma semana"),
    ("contexto_defasagem", "analitico", "defasagem em semanas", "Correlacao do IDO com casos e chuva semanas depois/antes"),
    ("contexto_bairro", "analitico", "bairro", "IDO, armadilhas e EDLs por 10 mil habitantes"),
    ("verificacoes", "controle", "regra", "As verificacoes de cada execucao e o resultado"),
    ("pendencias_leituras", "controle", "leitura x motivo", "Leituras que a GEVACZ precisa conferir na origem"),
    ("auditoria_datas_coleta", "controle", "leitura", "Datas de coleta corrigidas ou descartadas, com o valor original"),
    ("auditoria_contagens_ovos", "controle", "leitura", "Contagens de ovos descartadas, com o valor original"),
    ("auditoria_chaves_ovt", "controle", "codigo", "Codigos de armadilha padronizados"),
    ("auditoria_coordenadas_ovt", "controle", "armadilha", "Coordenadas convertidas ou descartadas"),
    ("auditoria_edl", "controle", "local de EDL", "Coordenada do shapefile, data de instalacao e status de cada EDL"),
    ("auditoria_datas_processo", "controle", "leitura x campo", "Datas de leitura e digitacao descartadas por serem anteriores a coleta"),
    ("fontes_externas", "controle", "fonte", "De onde veio cada dado externo: URL, data da coleta, SHA-256, licenca"),
    ("catalogo", "controle", "tabela", "Este catalogo"),
]


def catalogo(tabelas):
    info = {t: (c, g, d) for t, c, g, d in CATALOGO}
    bruto = [dict(tabela=t, camada=c, grao=g, descricao=d, linhas=None) for t, c, g, d in CATALOGO if c == "bruto"]
    resto = [dict(tabela=t, camada=info.get(t, (None,) * 3)[0], grao=info.get(t, (None,) * 3)[1],
                  descricao=info.get(t, (None,) * 3)[2], linhas=len(df)) for t, df in tabelas.items()]
    resto.append(dict(tabela="catalogo", camada="controle", grao="tabela", descricao="Este catalogo",
                      linhas=len(bruto) + len(resto) + 1))
    return pd.DataFrame(bruto + resto).astype({"linhas": "Int64"})
