# gerar_mapa_imagem.py ------------------------------------------------------
# Desenha o mapa de cobertura como imagem, a partir das camadas GeoJSON que o
# R/05_mapa.R ja grava em data/processed/mapa/.
#
# Existe porque o visual de mapa do Power BI depende dos ladrilhos do Bing, e
# numa rede que os bloqueia ele desenha um retangulo azul vazio. A imagem nao
# depende de rede, e ainda desenha o circulo de alcance de cada EDL, que o
# visual nativo nao desenha.
#
#   python3 bi/gerar_mapa_imagem.py
#   -> data/processed/mapa/mapa_recife.png
#
# Para inserir no relatorio: Power BI Desktop > Inserir > Imagem.

import json
import math
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon as MplPolygon
from matplotlib.lines import Line2D

RAIZ = pathlib.Path(__file__).resolve().parent.parent
MAPA = RAIZ / "data" / "processed" / "mapa"
SAIDA = MAPA / "mapa_recife.png"

# Paleta do projeto (docs/acessibilidade.md): laranja para o IDO, azul so para EDL.
AZUL, CINZA, CINZA_ESC, TINTA = "#2A78D6", "#B9BDB5", "#8D968F", "#1B2420"
RAMPA = ["#EC9562", "#E0703A", "#C04C1B", "#8A3510"]   # 1o ao 4o quartil do IDO
PAPEL, TERRA = "#FFFFFF", "#F4F5F2"
RAIO_M = 500
GRAU_M = 111320.0


def ler(nome):
    return json.load(open(MAPA / nome, encoding="utf-8"))["features"]


def verdadeiro(v):
    return v is True or (isinstance(v, str) and v.strip().lower() in ("sim", "true", "verdadeiro"))


def quartis(valores):
    v = sorted(valores)
    def q(p):
        i = p * (len(v) - 1)
        b = int(math.floor(i))
        return v[b] if b + 1 >= len(v) else v[b] + (i - b) * (v[b + 1] - v[b])
    return q(0.25), q(0.50), q(0.75)


bairros, edls, ovts = ler("bairros.geojson"), ler("edl.geojson"), ler("ovt.geojson")

# projecao local: longitude encolhida por cos(lat) para o aspecto ficar correto
lats = [f["geometry"]["coordinates"][1] for f in ovts]
k = math.cos(math.radians(sum(lats) / len(lats)))
px = lambda lon: lon * k

fig, ax = plt.subplots(figsize=(9.5, 10.5), dpi=200)
fig.patch.set_facecolor(PAPEL)
ax.set_facecolor(PAPEL)

# 1. bairros
for f in bairros:
    g = f["geometry"]
    aneis = g["coordinates"] if g["type"] == "Polygon" else [a for p in g["coordinates"] for a in p]
    for anel in aneis:
        ax.add_patch(MplPolygon([(px(x), y) for x, y, *_ in anel], closed=True,
                                facecolor=TERRA, edgecolor=CINZA, linewidth=0.45, zorder=1))

# 2. alcance de 500 m de cada EDL -- o que o visual nativo nao desenha
r = RAIO_M / GRAU_M
for f in edls:
    if f["properties"].get("status") != "ativa":
        continue
    x, y = f["geometry"]["coordinates"][:2]
    ax.add_patch(Circle((px(x), y), r, facecolor=AZUL, alpha=0.13, edgecolor="none", zorder=2))

# 3. ovitrampas pela faixa do IDO
idos = [f["properties"]["ido"] for f in ovts
        if isinstance(f["properties"].get("ido"), (int, float))]
q1, q2, q3 = quartis(idos)
faixa = lambda v: 0 if v < q1 else 1 if v < q2 else 2 if v < q3 else 3
sem_leitura, por_faixa, prioritarias = [], {0: [], 1: [], 2: [], 3: []}, []
for f in ovts:
    p = f["properties"]
    x, y = f["geometry"]["coordinates"][:2]
    if not isinstance(p.get("ido"), (int, float)):
        sem_leitura.append((px(x), y))
        continue
    por_faixa[faixa(p["ido"])].append((px(x), y))
    if verdadeiro(p.get("prioridade")):
        prioritarias.append((px(x), y))

if sem_leitura:
    ax.scatter(*zip(*sem_leitura), s=5, c=CINZA, linewidths=0, zorder=3)
for i in range(4):
    if por_faixa[i]:
        ax.scatter(*zip(*por_faixa[i]), s=9 + 4 * i, c=RAMPA[i], linewidths=0, zorder=4 + i)
# prioridade: ponto quente sem EDL no alcance -- anel, nao so cor (acessibilidade)
if prioritarias:
    ax.scatter(*zip(*prioritarias), s=58, facecolors="none", edgecolors=TINTA,
               linewidths=0.9, zorder=9)

# 4. EDLs ativas, tamanho pela quantidade
exy, es = [], []
for f in edls:
    p = f["properties"]
    if p.get("status") != "ativa":
        continue
    x, y = f["geometry"]["coordinates"][:2]
    exy.append((px(x), y))
    es.append(14 + 7 * min(float(p.get("qt_edl") or 1), 6))
if exy:
    ax.scatter(*zip(*exy), s=es, c=AZUL, edgecolors=PAPEL, linewidths=0.5, zorder=10)

ax.set_aspect("equal")
ax.axis("off")
ax.autoscale_view()

legenda = [
    Line2D([], [], marker="o", color="none", markerfacecolor="none", markeredgecolor=TINTA,
           markersize=9, label="Ponto quente sem EDL no alcance (prioridade)"),
    Line2D([], [], marker="o", color="none", markerfacecolor=AZUL, markersize=9,
           label="EDL ativa (tamanho pela quantidade)"),
    Line2D([], [], marker="o", color="none", markerfacecolor=AZUL, alpha=0.3, markersize=15,
           label=f"Alcance de {RAIO_M} m de cada EDL"),
    Line2D([], [], marker="o", color="none", markerfacecolor=RAMPA[3], markersize=9,
           label=f"Ovitrampa, 4º quartil do IDO (≥ {q3:.0f} ovos)"),
    Line2D([], [], marker="o", color="none", markerfacecolor=RAMPA[0], markersize=7,
           label=f"Ovitrampa, 1º quartil (< {q1:.0f} ovos)"),
    Line2D([], [], marker="o", color="none", markerfacecolor=CINZA, markersize=6,
           label="Sem ovos ou sem leitura válida"),
]
ax.legend(handles=legenda, loc="upper left", frameon=True, facecolor=PAPEL,
          edgecolor=CINZA, fontsize=9, labelcolor=TINTA, borderpad=0.8)
ax.text(0.5, -0.012, "IDO = ovos ÷ armadilhas positivas, somados nas coletas dos últimos 90 dias. "
        "Alcance de 500 m: o meio da distância média entre estações praticada pela GEVACZ "
        "(458 a 769 m), a confirmar.",
        transform=ax.transAxes, ha="center", va="top", fontsize=8, color=CINZA_ESC, wrap=True)

fig.tight_layout()
fig.savefig(SAIDA, facecolor=PAPEL, bbox_inches="tight", pad_inches=0.15)
print(f"{SAIDA}")
print(f"  {len(bairros)} bairros, {len(exy)} EDLs ativas, {len(ovts)} ovitrampas, "
      f"{len(prioritarias)} prioritárias")
print(f"  quartis do IDO: {q1:.0f} / {q2:.0f} / {q3:.0f}")
