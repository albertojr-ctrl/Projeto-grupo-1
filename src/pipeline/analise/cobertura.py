"""Cruzamento espacial ovitrampa × EDL.

Não existe chave comum entre as bases: a junção é por distância. A armadilha é coberta quando há
EDL instalada a até 500 m. Fora do raio ela é "descoberta", a não ser que o bairro tenha EDL sem
coordenada: aí é "desconhecida", porque pode haver uma estação ao lado que o mapa não enxerga.
"""
import numpy as np
import pandas as pd

from ..config import RAIO_PADRAO_M
from ..util import chave_bairro, matriz_distancias


def armadilhas(tidy):
    """Uma linha por armadilha com coordenada (distrito, bairro e posição da primeira leitura)."""
    return (tidy[tidy.lat.notna()].groupby("id_ovt", sort=True)
            .agg(ds=("ds", "first"), bairro=("bairro", "first"), lat=("lat", "first"), lon=("lon", "first"))
            .reset_index())


def edl_com_coordenada(edl):
    return edl[(edl.status == "ativa") & edl.lat.notna() & edl.lon.notna() & (edl.qt_edl > 0)].reset_index(drop=True)


def bairros_com_edl_oculta(edl):
    o = edl[(edl.status == "ativa") & edl.lat.isna() & (edl.qt_edl > 0) & edl.bairro.notna()]
    return set(o.bairro.map(chave_bairro))


def calcular_cobertura(arm, edl, raio_m=RAIO_PADRAO_M):
    fontes = edl_com_coordenada(edl)
    if fontes.empty:
        raise RuntimeError("Nenhum ponto estratégico com EDL e coordenada.")
    d = matriz_distancias(arm.lat, arm.lon, fontes.lat, fontes.lon)
    c = arm.copy()
    c["dist_edl_m"] = d.min(axis=1)
    c["edl_proxima"] = fontes.id_edl.to_numpy()[d.argmin(axis=1)]
    c["edls_no_raio"] = (d <= raio_m) @ fontes.qt_edl.to_numpy()
    ocultos = bairros_com_edl_oculta(edl)
    c["edl_oculta_no_bairro"] = c.bairro.map(chave_bairro).isin(ocultos)
    c["cobertura"] = np.select([c.dist_edl_m <= raio_m, c.edl_oculta_no_bairro],
                               ["coberta", "desconhecida"], "descoberta")
    return c


def confiabilidade_por_ds(edl):
    """Quanto do parque de EDL aparece no mapa, por distrito: separa "descoberta" de "não sabemos"."""
    a = edl[edl.status == "ativa"]
    g = a.groupby("ds").apply(lambda t: pd.Series(dict(
        pe_total=len(t), pe_com_coord=int(t.lat.notna().sum()), edl_total=t.qt_edl.sum(),
        edl_visivel=t.qt_edl[t.lat.notna()].sum())), include_groups=False).reset_index()
    g["pe_total"] = g.pe_total.astype(int)
    g["pe_com_coord"] = g.pe_com_coord.astype(int)
    g["edl_oculta"] = g.edl_total - g.edl_visivel
    g["pct_visivel"] = (100 * g.edl_visivel / g.edl_total).round(1)
    return g


def resumo_cobertura(c):
    t = c.groupby(["ds", "cobertura"]).size().unstack(fill_value=0).reset_index()
    t.columns.name = None
    t["armadilhas"] = t.drop(columns="ds").sum(axis=1)
    return t
