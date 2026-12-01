"""Saídas para quem usa o resultado: pontos do mapa do app e a página web autocontida.

A página (data/processed/miravec_app.html) abre no navegador sem servidor e sem login, com os
dados embutidos: serve para apresentar e para quem não tem acesso ao app. Nada é recalculado
aqui; só se recorta e empacota o que as etapas anteriores produziram.
"""
import json

import numpy as np
import pandas as pd

from .config import DIR_SAIDA, DS_ROMANO, LIMITE_ATRASO_D, MIN_ARMADILHAS_BAIRRO, TEMPLATE_APP
from .analise.indices import calcular_indices
from .analise.mapa import _js


def pontos_mapa(arm_janela, edl):
    """Armadilhas da janela do mapa com a faixa do IDO em quartis, e as EDLs ativas."""
    q = np.nanquantile(arm_janela.ido, [0.25, 0.5, 0.75])
    rot = [f"1º quartil: até {round(q[0])}", f"2º quartil: {round(q[0])} a {round(q[1])}",
           f"3º quartil: {round(q[1])} a {round(q[2])}", f"4º quartil (ponto quente): {round(q[2])} ou mais"]
    classes = ["sem leitura válida"] + rot + ["EDL ativa"]
    ordem = np.where(arm_janela.ido.isna(), 0, np.searchsorted(q, arm_janela.ido.fillna(0), side="right") + 1)
    ovt = pd.DataFrame(dict(id=arm_janela.id_ovt, tipo="ovitrampa", ds=arm_janela.ds, bairro=arm_janela.bairro,
                            lat=arm_janela.lat, lon=arm_janela.lon, ido=arm_janela.ido.round(1),
                            classe_ordem=ordem.astype(int),
                            prioridade=np.where(arm_janela.prioridade, "sim", "não")))
    e = edl[(edl.status == "ativa") & edl.lat.notna() & edl.lon.notna()]
    edls = pd.DataFrame(dict(id=e.id_edl, tipo="EDL", ds=e.ds, bairro=e.bairro, lat=e.lat, lon=e.lon,
                             ido=np.nan, classe_ordem=5, prioridade="não"))
    p = pd.concat([ovt, edls], ignore_index=True)
    p["classe"] = [classes[i] for i in p.classe_ordem]
    return p


def _nulo(v):
    if v is None or v is pd.NaT or (isinstance(v, (float, np.floating)) and not np.isfinite(v)):
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d")
    return v


def _linhas(df):
    return [{k: _nulo(v) for k, v in r.items()} for r in df.to_dict("records")]


def painel_recorte(tidy, ranking, ini, fim, inicio_base):
    jan = tidy[tidy.dt_coleta.notna() & (tidy.dt_coleta >= ini) & (tidy.dt_coleta <= fim)]
    ult = calcular_indices(jan[jan.dt_coleta > fim - pd.Timedelta(days=30)])
    ant = calcular_indices(jan[(jan.dt_coleta <= fim - pd.Timedelta(days=30)) & (jan.dt_coleta > fim - pd.Timedelta(days=60))])
    atraso = (jan.dt_dig - jan.dt_coleta).dt.days
    atraso = atraso[(atraso >= 0) & (atraso < 400)]
    s = tidy[tidy.dt_coleta.notna() & (tidy.dt_coleta <= fim)].assign(mes=lambda d: d.dt_coleta.dt.strftime("%Y-%m"))
    serie = calcular_indices(s, ["mes"]).sort_values("mes")
    serie["parcial"] = ((serie.mes == f"{fim:%Y-%m}") & (fim.day < 28)) | \
                       ((serie.mes == f"{inicio_base:%Y-%m}") & (inicio_base.day > 3))
    b = ranking[ranking.armadilhas >= MIN_ARMADILHAS_BAIRRO].sort_values("ido", ascending=False, kind="stable",
                                                                         na_position="last").head(10)
    return dict(
        kpi=dict(ido=_nulo(ult["ido"]), ido_anterior=_nulo(ant["ido"]), ipo=_nulo(ult["ipo"]),
                 atraso_mediana=_nulo(atraso.median()) if len(atraso) else None,
                 atraso_acima_ciclo=float((atraso > LIMITE_ATRASO_D).mean()) if len(atraso) else None,
                 leituras=len(jan), leituras_sem_contagem=int((~jan.examinada).sum())),
        serie=_linhas(pd.DataFrame(dict(mes=serie.mes, ido=serie.ido.round(1), ipo=serie.ipo.round(1),
                                        parcial=serie.parcial))),
        bairros=_linhas(pd.DataFrame(dict(bairro=b.bairro, ds=[DS_ROMANO.index(d) + 1 for d in b.ds], ido=b.ido,
                                          armadilhas=b.armadilhas, pct_coberta=b.pct_coberta,
                                          quentes_descobertos=b.pontos_quentes_descobertos))))


def _csv_como_lista(caminho):
    if not caminho.exists():
        return None
    t = pd.read_csv(caminho)
    return {c: [_nulo(v) for v in t[c]] if len(t) != 1 else _nulo(t[c].iloc[0]) for c in t.columns}


def gerar_pagina(tidy, edl, mapa, ef, diag):
    ini, fim = (pd.Timestamp(d) for d in mapa["meta"]["janela"])
    inicio_base = tidy.dt_coleta.min()
    recortes = {"0": painel_recorte(tidy, mapa["ranking"], ini, fim, inicio_base)}
    for i, d in enumerate(DS_ROMANO, 1):
        recortes[str(i)] = painel_recorte(tidy[tidy.ds == d], mapa["ranking"][mapa["ranking"].ds == d], ini, fim, inicio_base)
    jan = tidy[tidy.dt_coleta.notna() & (tidy.dt_coleta >= ini) & (tidy.dt_coleta <= fim)].copy()
    jan["atraso"] = (jan.dt_dig - jan.dt_coleta).dt.days
    jan = jan[(jan.atraso >= 0) & (jan.atraso < 400)]
    atraso_ds = jan.groupby("ds").atraso.agg(mediana="median", leituras="size").reset_index()
    atraso_ds["ds"] = [DS_ROMANO.index(d) + 1 for d in atraso_ds.ds]
    atraso_ds = atraso_ds.sort_values("ds")

    g = ef["grupos"]
    eficacia = dict(
        resumo={k: _nulo(v) for k, v in ef["resumo"].iloc[0].items()},
        coortes=_linhas(pd.DataFrame(dict(coorte=ef["coortes"].coorte.dt.strftime("%Y-%m-%d"),
                                          tratadas=ef["coortes"].armadilhas_tratadas,
                                          variacao_tratadas=ef["coortes"].variacao_tratadas,
                                          variacao_controle=ef["coortes"].variacao_controle,
                                          efeito=ef["coortes"].efeito_ido))),
        sensibilidade=_linhas(ef["sensibilidade"].rename(columns=dict(
            raio_m="raio", armadilhas_tratadas="tratadas", armadilhas_controle="controle", efeito_ido="efeito",
            ic95_inf="inf", ic95_sup="sup"))),
        excluidas_por_edl_sem_data=int(((g.grupo == "fora") & g.tem_edl_sem_data).sum()))
    cadastro = _linhas(pd.DataFrame(dict(
        id=edl.id_edl, ds=[DS_ROMANO.index(d) + 1 for d in edl.ds], categoria=edl.categoria, nome=edl.nome_pe,
        logradouro=edl.logradouro, bairro=edl.bairro, qt=edl.qt_edl, instalacao=edl.data_instalacao,
        precisao=edl.data_precisao, status=edl.status, coordenada=edl.coord_fonte.fillna("sem coordenada"))))

    v = lambda tab, item: int(tab.valor[tab.item == item].iloc[0])
    L, J, E = diag["leituras"], diag["juncao"], diag["espacial"]
    qualidade = dict(
        leituras=dict(linhas=v(L, "linhas"), armadilhas=v(L, "armadilhas distintas"),
                      com_contagem=v(L, "com contagem de ovos"), com_data_coleta=v(L, "com data de coleta"),
                      ciclos=v(L, "ciclos distintos")),
        juncao=dict(sem_normalizar=v(J, "casadas sem normalizar a chave"),
                    normalizada=v(J, "casadas com a chave normalizada"), ganho=v(J, "ganho da normalizacao")),
        espacial=dict(armadilhas_geo=v(E, "armadilhas georreferenciadas"),
                      armadilhas_sem_coord=v(E, "armadilhas sem coordenada valida"),
                      edl_planilha=v(E, "  com coordenada da planilha"), edl_shapefile=v(E, "  com coordenada do shapefile"),
                      edl_sem_coord=v(E, "  sem coordenada"), edl_com_data=v(E, "  com data de instalacao"),
                      edl_retiradas=v(E, "locais com EDL retirada"), edl_locais=v(E, "locais com EDL ativa"),
                      edls=v(E, "EDLs ativas no cadastro")),
        mapa=dict(armadilhas=mapa["meta"]["ovitrampas"], fora_do_recife=mapa["meta"]["ovt_fora_do_recife"]),
        historico=diag["historico"], verificacoes=_linhas(diag["verificacoes"]),
        conferencia=_csv_como_lista(DIR_SAIDA / "conferencia_manual_indices_resumo.csv"),
        testes=_csv_como_lista(DIR_SAIDA / "testes_unitarios.csv"),
        neon=_csv_como_lista(DIR_SAIDA / "conferencia_neon_planilhas.csv"))
    geral = dict(base_coletas=[f"{tidy.dt_coleta.min():%Y-%m-%d}", f"{tidy.dt_coleta.max():%Y-%m-%d}"],
                 gerado_em=f"{pd.Timestamp.today():%Y-%m-%d}", limite_atraso_d=LIMITE_ATRASO_D,
                 origem=diag["origem"])
    corpo = ('{"geral":' + _js(geral) + ',"mapa":{' + mapa["json"] + "}" +
             ',"painel":' + _js(dict(janela=mapa["meta"]["janela"], recortes=recortes, atraso_ds=_linhas(atraso_ds))) +
             ',"eficacia":' + _js(eficacia) + ',"cadastro":' + _js(cadastro) + ',"qualidade":' + _js(qualidade) + "}")
    arq = DIR_SAIDA / "miravec_app.html"
    arq.write_text(TEMPLATE_APP.read_text(encoding="utf-8").replace("/*DATA*/null", corpo, 1), encoding="utf-8")
    return arq
