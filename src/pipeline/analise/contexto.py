"""Contexto: o IDO das ovitrampas ao lado de casos, chuva e população.

    contexto_semana     uma linha por semana epidemiológica (domingo a sábado): IDO, IPO,
                        casos de dengue/chikungunya/zika, chuva e temperatura
    contexto_defasagem  correlação de Spearman do IDO com os casos k semanas DEPOIS e com a
                        chuva k semanas ANTES (k = 0 a 8)
    contexto_bairro     o ranking "onde instalar" com população: armadilhas e EDLs por 10 mil
                        habitantes

Cuidados que o app repete ao mostrar: correlação não é causa (chuva, ovos e casos sobem juntos
na estação chuvosa); o Open-Meteo é uma grade de ~10 km, então a chuva é da cidade, não do
bairro; a série de chuva é a do Open-Meteo, e o INMET A301 serve para conferi-la.
"""
import numpy as np
import pandas as pd

from ..config import DEFASAGENS_SEMANAS
from .indices import calcular_indices
from ..util import chave_bairro

MIN_EXAMINADAS_SEMANA = 100


def inicio_semana_epi(d):
    """Semana epidemiológica começa no domingo."""
    d = pd.to_datetime(d)
    return (d - pd.to_timedelta((d.dt.day_of_week + 1) % 7, unit="D")).dt.normalize()


def serie_semanal(tidy, casos, clima):
    t = tidy[tidy.dt_coleta.notna()].assign(semana=lambda x: inicio_semana_epi(x.dt_coleta))
    s = calcular_indices(t, ["semana"])
    if len(casos):
        c = casos.pivot_table(index="semana", columns="doenca", values="casos", aggfunc="sum")
        c.columns = [f"casos_{d}" for d in c.columns]
        s = s.merge(c.reset_index(), on="semana", how="outer")
        if "casos_est" in casos:
            e = casos[casos.doenca == "dengue"][["semana", "casos_est"]].rename(columns={"casos_est": "casos_est_dengue"})
            s = s.merge(e, on="semana", how="left")
    if len(clima):
        om = clima[(clima.fonte == "open-meteo") & (clima.tipo == "historico")]
        if len(om):
            w = om.assign(semana=inicio_semana_epi(om.data)).groupby("semana").agg(
                chuva_mm=("chuva_mm", "sum"), temp_media=("temp_media", "mean"), dias_clima=("data", "size"))
            s = s.merge(w.reset_index(), on="semana", how="left")
            s.loc[s.dias_clima < 7, "chuva_mm"] = np.nan        # semana incompleta não soma chuva
    s = s.sort_values("semana").reset_index(drop=True)
    for c in ("ipo", "ido", "temp_media"):
        if c in s:
            s[c] = s[c].round(1)
    return s


def defasagens(s):
    """Spearman do IDO (semanas com 100+ armadilhas examinadas) com casos depois e chuva antes."""
    base = s.set_index("semana").asfreq("7D") if len(s) else s
    ido = base.ido.where(base.examinadas >= MIN_EXAMINADAS_SEMANA)
    linhas = []
    for k in DEFASAGENS_SEMANAS:
        for rel, alvo, desloc in (("casos de dengue k semanas depois", "casos_dengue", -k),
                                  ("chuva k semanas antes", "chuva_mm", k)):
            if alvo not in base:
                continue
            par = pd.DataFrame(dict(ido=ido, outro=base[alvo].shift(desloc))).dropna()
            linhas.append(dict(defasagem_semanas=k, relacao=rel, semanas=len(par),
                               spearman=round(par.ido.corr(par.outro, method="spearman"), 2) if len(par) >= 8 else np.nan))
    return pd.DataFrame(linhas)


def por_bairro(ranking, edl, pop):
    """Onde instalar, com população: um bairro populoso com poucas armadilhas vê pouco."""
    p = pop.assign(chave=pop.bairro.map(chave_bairro)).groupby("chave").agg(
        populacao=("populacao", "sum"), area_km2=("area_km2", "sum")).reset_index()
    a = edl[edl.status == "ativa"].assign(chave=lambda x: x.bairro.map(chave_bairro))
    q = a.groupby("chave").qt_edl.sum().rename("edls_ativas").reset_index()
    r = ranking.assign(chave=ranking.bairro.map(chave_bairro)).merge(p, on="chave", how="left").merge(q, on="chave", how="left")
    r["edls_ativas"] = r.edls_ativas.fillna(0)
    por10 = lambda v: (1e4 * v / r.populacao.where(r.populacao > 0)).round(2)
    out = pd.DataFrame(dict(posicao=r.posicao, bairro=r.bairro, ds=r.ds, populacao=r.populacao,
                            densidade_hab_km2=(r.populacao / r.area_km2.where(r.area_km2 > 0)).round(0),
                            armadilhas=r.armadilhas, armadilhas_por_10mil_hab=por10(r.armadilhas),
                            edls_ativas=r.edls_ativas, edls_por_10mil_hab=por10(r.edls_ativas),
                            ido=r.ido, pontos_quentes_descobertos=r.pontos_quentes_descobertos))
    return out


def analisar(tidy, edl, ranking, ext):
    casos, clima, pop = ext.get("casos", pd.DataFrame()), ext.get("clima", pd.DataFrame()), ext.get("populacao", pd.DataFrame())
    out = {}
    if len(casos):
        out["casos_semana"] = casos
    if len(clima):
        out["clima_dia"] = clima
    if len(pop):
        out["populacao_bairro"] = pop
        out["contexto_bairro"] = por_bairro(ranking, edl, pop)
    if len(casos) or len(clima):
        s = serie_semanal(tidy, casos, clima)
        out["contexto_semana"] = s
        out["contexto_defasagem"] = defasagens(s)
    return out


def conferir_chuva(clima):
    """Open-Meteo × INMET A301 nos dias em que os dois têm chuva: correlação e diferença do total."""
    om = clima[(clima.fonte == "open-meteo") & (clima.tipo == "historico")][["data", "chuva_mm"]]
    im = clima[clima.fonte.str.startswith("inmet")][["data", "chuva_mm"]]
    par = om.merge(im, on="data", suffixes=("_om", "_inmet")).dropna()
    if len(par) < 30:
        return None
    return dict(dias=len(par), spearman=round(par.chuva_mm_om.corr(par.chuva_mm_inmet, method="spearman"), 2),
                total_open_meteo=round(par.chuva_mm_om.sum()), total_inmet=round(par.chuva_mm_inmet.sum()))
