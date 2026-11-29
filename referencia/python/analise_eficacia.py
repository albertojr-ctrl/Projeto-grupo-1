"""Referencia em Python da analise de eficacia (R/06_eficacia.R).

Reproduz as estimativas pontuais por coorte e o efeito geral. O intervalo
por bootstrap nao entra na comparacao: os sorteios do R e do Python nao
coincidem. Ver DECISOES-DE-LIMPEZA.md, item 22.

Rode depois de constroi_base.py e analise_cobertura.py.
"""
import re
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

from analise_cobertura import distancia_matriz

BASE = Path("data/processed_py")
RAIO_M = 500
ANTES, DEFASAGEM, DEPOIS = 42, 28, 42


def chave_bairro(x):
    """Igual a chave_bairro() do R: sem acento, sem pontuacao, sem subarea."""
    t = unicodedata.normalize("NFKD", "" if pd.isna(x) else str(x))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = " ".join(re.sub(r"[^A-Z0-9 ]", " ", t.encode("ascii", "replace").decode().upper()).split())
    return re.sub(r"( AREA)?( [0-9]+| I{1,3}| IV| V)$", "", t)


def grupos(arm, edl, raio_m=RAIO_M):
    edl = edl[(edl.status == "ativa") & edl.lat.notna() & (edl.qt_edl > 0)].reset_index(drop=True)
    todas = pd.read_csv(BASE / "pontos_edl.csv")
    ocultos = {chave_bairro(b) for b in todas[(todas.status == "ativa") & todas.lat.isna()
                                              & (todas.qt_edl > 0) & todas.bairro.notna()].bairro}
    arm = arm[arm.lat.notna()].copy()
    perto = distancia_matriz(arm.lat.values, arm.lon.values, edl.lat.values, edl.lon.values) <= raio_m
    datas = pd.to_datetime(edl.data_instalacao)
    sem_data = datas.isna().values
    arm["n_edl_raio"] = perto.sum(1)
    arm["tem_edl_sem_data"] = (perto & sem_data[None, :]).any(1)
    arm["primeira_instalacao"] = [datas[p].min() if p.any() and not sem_data[p].any() else pd.NaT
                                  for p in perto]
    oculta = arm.bairro.map(chave_bairro).isin(ocultos)
    arm["grupo"] = np.select(
        [(arm.n_edl_raio == 0) & ~oculta, (arm.n_edl_raio > 0) & ~arm.tem_edl_sem_data],
        ["controle", "tratada"], "fora")
    return arm


def efeitos(leit, g):
    leit = leit.merge(g[["id_ovt", "grupo", "primeira_instalacao"]], on="id_ovt")
    leit = leit[leit.grupo != "fora"]
    ini, fim = leit.DT_COLETA.min(), leit.DT_COLETA.max()
    coortes = sorted(d for d in g.loc[g.grupo == "tratada", "primeira_instalacao"].dropna().unique()
                     if d - pd.Timedelta(days=ANTES) >= ini
                     and d + pd.Timedelta(days=DEFASAGEM + DEPOIS - 1) <= fim)
    linhas = []
    for d in coortes:
        d = pd.Timestamp(d)
        x = leit[(leit.grupo == "controle") | (leit.primeira_instalacao == d)].copy()
        antes = x.DT_COLETA.between(d - pd.Timedelta(days=ANTES), d - pd.Timedelta(days=1))
        depois = x.DT_COLETA.between(d + pd.Timedelta(days=DEFASAGEM),
                                     d + pd.Timedelta(days=DEFASAGEM + DEPOIS - 1))
        x["janela"] = np.where(antes, "antes", np.where(depois, "depois", None))
        x = x[x.janela.notna()]
        ido = {}
        for (gr, jan), s in x.groupby(["grupo", "janela"]):
            pos = (s.n_ovos > 0).sum()
            ido[gr, jan] = s.n_ovos.sum() / pos
        if len(ido) < 4 or not all(np.isfinite(v) for v in ido.values()):
            continue  # sem positiva numa das quatro celulas: coorte sem efeito
        n_trat = x.loc[x.grupo == "tratada"].groupby("janela").id_ovt.nunique().max()
        efeito = (ido["tratada", "depois"] / ido["tratada", "antes"]) / \
                 (ido["controle", "depois"] / ido["controle", "antes"]) - 1
        linhas.append(dict(coorte=d.date(), armadilhas_tratadas=n_trat, efeito_ido=efeito))
    c = pd.DataFrame(linhas)
    geral = np.exp((c.armadilhas_tratadas * np.log1p(c.efeito_ido)).sum() / c.armadilhas_tratadas.sum()) - 1
    return c, geral


def main():
    leit = pd.read_csv(BASE / "leituras.csv", parse_dates=["DT_COLETA"], low_memory=False)
    leit = leit[leit.DT_COLETA.notna() & leit.n_ovos.notna()]  # examinada = tem contagem
    arm = pd.read_csv(BASE / "cobertura_armadilhas.csv")
    edl = pd.read_csv(BASE / "pontos_edl.csv")
    g = grupos(arm, edl)
    c, geral = efeitos(leit, g)
    g.to_csv(BASE / "eficacia_grupos.csv", index=False)
    c.to_csv(BASE / "eficacia_coortes.csv", index=False)
    pd.DataFrame([dict(efeito_ido=geral, n_coortes=len(c),
                       armadilhas_tratadas=int(c.armadilhas_tratadas.sum()),
                       armadilhas_controle=int((g.grupo == "controle").sum()))]).to_csv(
        BASE / "eficacia_resumo.csv", index=False)
    print(c.to_string(index=False))
    print(f"efeito geral no IDO: {100 * geral:+.1f}%")


if __name__ == "__main__":
    main()
