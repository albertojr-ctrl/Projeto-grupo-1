"""Índices da vigilância entomológica e tempo do processo.

    IPO = armadilhas positivas / armadilhas examinadas × 100   (quantas têm ovo)
    IDO = total de ovos / armadilhas positivas                  (quanto ovo, onde tem)

A série no tempo usa a data real de coleta, não o número do ciclo: os ciclos se sobrepõem
(o ciclo 1 de 2026 tem coletas de 26/01 a 25/03), e agrupar por ciclo dá um gráfico enganoso.
"""
import numpy as np
import pandas as pd

from ..config import LATENCIA_MAX_D


def calcular_indices(l, por=None):
    """Examinadas, positivas, ovos, IPO e IDO para qualquer agrupamento (sem `por`: tudo junto)."""
    if not por:
        ex, po, ov = int(l.examinada.sum()), int(l.positiva.sum()), float(l.n_ovos.sum())
        return dict(examinadas=ex, positivas=po, ovos=ov,
                    ipo=100 * po / ex if ex else np.nan, ido=ov / po if po else np.nan)
    g = l.groupby(por, dropna=False, sort=True).agg(
        examinadas=("examinada", "sum"), positivas=("positiva", "sum"), ovos=("n_ovos", "sum")).reset_index()
    g["examinadas"] = g.examinadas.astype(int)
    g["positivas"] = g.positivas.astype(int)
    g["ipo"] = np.where(g.examinadas > 0, 100 * g.positivas / g.examinadas.where(g.examinadas > 0), np.nan)
    g["ido"] = np.where(g.positivas > 0, g.ovos / g.positivas.where(g.positivas > 0), np.nan)
    return g


def serie_mensal(l):
    t = l[l.dt_coleta.notna()].assign(mes=lambda d: d.dt_coleta.dt.to_period("M").dt.to_timestamp())
    return calcular_indices(t, ["mes"]).sort_values("mes").reset_index(drop=True)


ETAPAS = {"coleta_leitura": ("dt_coleta", "dt_leitura", "coleta -> leitura no laboratorio"),
          "leitura_dig": ("dt_leitura", "dt_dig", "leitura -> digitacao"),
          "coleta_dig": ("dt_coleta", "dt_dig", "coleta -> digitacao"),
          "coleta_envio": ("dt_coleta", "dt_envio_ds", "coleta -> envio ao distrito")}


def resumir_latencia(l):
    """Dias entre as etapas do fluxo; negativo ou acima de 400 dias é data errada e fica de fora."""
    linhas = []
    for de, ate, rotulo in ETAPAS.values():
        d = (l[ate] - l[de]).dt.days
        d = d[(d >= 0) & (d < LATENCIA_MAX_D)]
        linhas.append(dict(etapa=rotulo, n=len(d), mediana=d.median(), media=round(d.mean(), 1),
                           p90=d.quantile(0.9), maximo=d.max()))
    return pd.DataFrame(linhas)
