"""Confere se ler do Neon dá o mesmo resultado que ler as planilhas de origem.

As duas leituras passam pela mesma limpeza (pipeline/tratamento.py); o que sobrar de diferença
vem do caminho planilha -> ETL-GEVACZ -> Neon.

    python tests/comparar_neon_planilhas.py

Precisa da DATABASE_URL (.env.local) e das planilhas em data/raw/. Grava
data/processed/conferencia_neon_planilhas.csv (resumo, mostrado na aba Qualidade da página),
neon_diferencas_leituras.csv e neon_coordenadas_perdidas.csv.
"""
import datetime as dt
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from pipeline import tratamento  # noqa: E402
from pipeline.config import DIR_SAIDA  # noqa: E402
from pipeline.extracao import neon, planilhas  # noqa: E402

COLS = ["ano", "ciclo", "id_ovt", "n_ovos", "obs", "dt_coleta", "dt_dig", "bairro"]
CHAVE = ["ano", "ciclo", "id_ovt"]


def juntar(b):
    l, _ = tratamento.preparar_leituras(b["leituras_2026"], b["leituras_hist"])
    return l[COLS]


n_bruto = neon.extrair()
p_bruto = planilhas.extrair()
n, p = juntar(n_bruto), juntar(p_bruto)
ambos = p.merge(n, on=CHAVE, suffixes=("_planilha", "_neon"))
so_p = p.merge(n[CHAVE], on=CHAVE, how="left", indicator=True).query("_merge == 'left_only'")
so_n = n.merge(p[CHAVE], on=CHAVE, how="left", indicator=True).query("_merge == 'left_only'")


def diferente(c):
    a, b = ambos[f"{c}_planilha"], ambos[f"{c}_neon"]
    return ~((a == b) | (a.isna() & b.isna()))


dif = {c: diferente(c) for c in ("n_ovos", "dt_coleta", "bairro", "dt_dig")}
gp, gn = tratamento.preparar_geo(p_bruto["geo"]), tratamento.preparar_geo(n_bruto["geo"])
g = gp[["id_ovt", "lat", "lon"]].merge(gn[["id_ovt", "lat", "lon"]], on="id_ovt", how="outer", suffixes=("_p", "_n"))
coord_dif = int((((g.lat_p - g.lat_n).abs() > 1e-5) | ((g.lon_p - g.lon_n).abs() > 1e-5)).sum())

res = pd.DataFrame([
    *[(f"leituras de {a}", int((p.ano == a).sum()), int((n.ano == a).sum())) for a in sorted(set(p.ano) | set(n.ano))],
    ("leituras so numa das fontes", len(so_p), len(so_n)),
    *[(f"leituras com {nome} diferente", int(dif[c].sum()), int(dif[c].sum()))
      for c, nome in (("n_ovos", "contagem"), ("dt_coleta", "data"), ("bairro", "bairro"), ("dt_dig", "digitacao"))],
    ("armadilhas com coordenada valida", int(gp.lat.notna().sum()), int(gn.lat.notna().sum())),
    ("coordenadas diferentes (> 1 m)", coord_dif, coord_dif),
], columns=["item", "planilhas", "neon"])
print("-" * 72 + "\nPlanilhas da GEVACZ x banco Neon (ETL-GEVACZ)\n" + "-" * 72)
print(res.to_string(index=False))

DIR_SAIDA.mkdir(parents=True, exist_ok=True)
perdidas = g[g.lat_p.notna() & g.lat_n.isna()]
perdidas.to_csv(DIR_SAIDA / "neon_coordenadas_perdidas.csv", index=False)
qualquer = pd.concat(dif.values(), axis=1).any(axis=1)
pd.concat([so_p.drop(columns="_merge").assign(onde="so nas planilhas"),
           so_n.drop(columns="_merge").assign(onde="so no Neon")] +
          [ambos[dif[c]].assign(onde=f"{c} diferente") for c in dif]).to_csv(
    DIR_SAIDA / "neon_diferencas_leituras.csv", index=False)
print(f"\n{len(perdidas)} armadilhas têm coordenada na planilha e não no Neon (neon_coordenadas_perdidas.csv).")
if not n_bruto["origem"]["coordenada_texto"]:
    print("O cadastro do Neon não tem latitude_texto/longitude_texto: o ETL converte a coordenada para\n"
          "número e perde os formatos que não são decimais simples.")
pd.DataFrame([dict(data=str(dt.date.today()), leituras=len(n), leituras_iguais=int((~qualquer).sum()),
                   coord_planilha=int(gp.lat.notna().sum()), coord_neon=int(gn.lat.notna().sum()))]).to_csv(
    DIR_SAIDA / "conferencia_neon_planilhas.csv", index=False)
