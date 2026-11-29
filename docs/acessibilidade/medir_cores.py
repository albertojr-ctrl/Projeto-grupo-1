"""Mede contraste (WCAG 2.2) e simula daltonismo nas cores do app.

    python docs/acessibilidade/medir_cores.py

Lê os tokens de cor direto de web/app_template.html (tema claro e escuro),
calcula a razão de contraste de cada par que aparece na tela e simula
deuteranopia, protanopia e tritanopia (matrizes de Machado, Oliveira e
Fernandes, 2009, severidade 1). Grava contraste.csv e daltonismo.csv nesta
pasta e uma imagem com as paletas simuladas.
"""
import csv, re
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

AQUI = Path(__file__).resolve().parent
TEMPLATE = AQUI.parents[1] / "web" / "app_template.html"
html = TEMPLATE.read_text(encoding="utf-8")

def tokens(bloco):
    return dict(re.findall(r"--([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})", bloco))

claro = tokens(html[html.index(":root {"):html.index("}", html.index(":root {"))])
escuro = {**claro, **tokens(html[html.index('[data-theme="dark"]'):html.index("}", html.index('[data-theme="dark"]'))])}

def lum(h):
    c = np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)]) / 255
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

def razao(a, b):
    l1, l2 = sorted([lum(a), lum(b)], reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)

# (frente, fundo, mínimo, o que é)
PARES = [
    ("ink", "panel", 4.5, "texto principal"), ("ink-2", "panel", 4.5, "texto secundário"),
    ("muted", "panel", 4.5, "legendas e notas"), ("muted", "bg", 4.5, "notas sobre o fundo"),
    ("warn-ink", "panel", 4.5, "número de alerta (pontos quentes)"), ("good-ink", "panel", 4.5, "texto de destaque azul"),
    ("edl", "land", 3.0, "ponto de EDL sobre o bairro"), ("edl", "water", 3.0, "ponto de EDL sobre a água"),
    ("q1", "land", 3.0, "ovitrampa, 1º quartil, sobre o bairro"), ("q2", "land", 3.0, "ovitrampa, 2º quartil"),
    ("q3", "land", 3.0, "ovitrampa, 3º quartil"), ("q4", "land", 3.0, "ovitrampa, ponto quente"),
    ("focus", "panel", 3.0, "contorno de foco do teclado"),
    ("ink-2", "land", 3.0, "contorno de toda ovitrampa, sobre o bairro"),
]
linhas = []
for nome, t in (("claro", claro), ("escuro", escuro)):
    for f, b, minimo, oque in PARES:
        if f in t and b in t:
            r = razao(t[f], t[b])
            linhas.append({"tema": nome, "elemento": oque, "frente": t[f], "fundo": t[b],
                           "razao": round(r, 2), "minimo": minimo, "atende": "sim" if r >= minimo else "NÃO"})
with open(AQUI / "contraste.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(linhas[0])); w.writeheader(); w.writerows(linhas)

# --- daltonismo ---
MACHADO = {
    "deuteranopia": np.array([[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]]),
    "protanopia": np.array([[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]]),
    "tritanopia": np.array([[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]]),
}
def lin(h): c = np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)]) / 255; return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
def srgb(c): c = np.clip(c, 0, 1); return np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)
def hexa(c): return "#" + "".join(f"{int(round(v * 255)):02x}" for v in c)
def simula(h, m): return hexa(srgb(MACHADO[m] @ lin(h)))
def lab(h):
    c = lin(h); M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    x, y, z = (M @ c) / np.array([0.95047, 1.0, 1.08883])
    f = lambda t: np.where(t > 216 / 24389, np.cbrt(t), (24389 / 27 * t + 16) / 116)
    return np.array([116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))])
def de(a, b): return float(np.linalg.norm(lab(a) - lab(b)))

PALETA = ["q1", "q2", "q3", "q4", "edl", "none"]
dalt = []
for tipo in ["normal", *MACHADO]:
    cores = {k: claro[k] if tipo == "normal" else simula(claro[k], tipo) for k in PALETA}
    rampa_ordenada = all(lab(cores[f"q{i}"])[0] > lab(cores[f"q{i+1}"])[0] for i in range(1, 4))
    menor_passo = min(de(cores[f"q{i}"], cores[f"q{i+1}"]) for i in range(1, 4))
    azul_x_laranja = min(de(cores["edl"], cores[f"q{i}"]) for i in range(1, 5))
    dalt.append({"visao": tipo, "rampa_clara_para_escura": "sim" if rampa_ordenada else "NÃO",
                 "menor_diferenca_entre_faixas_dE": round(menor_passo, 1),
                 "menor_diferenca_EDL_x_faixas_dE": round(azul_x_laranja, 1),
                 **{k: v for k, v in cores.items()}})
with open(AQUI / "daltonismo.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(dalt[0])); w.writeheader(); w.writerows(dalt)

fig, ax = plt.subplots(figsize=(7, 2.6))
for i, d in enumerate(dalt):
    for j, k in enumerate(PALETA):
        ax.add_patch(plt.Rectangle((j, -i), 0.92, 0.85, color=d[k]))
    ax.text(-0.15, -i + 0.42, d["visao"], ha="right", va="center", fontsize=9)
for j, k in enumerate(["1º quartil", "2º", "3º", "ponto quente", "EDL", "sem leitura"]):
    ax.text(j + 0.46, 1.05, k, ha="center", fontsize=8)
ax.set_xlim(-1.6, len(PALETA)); ax.set_ylim(-len(dalt) + 0.8, 1.4); ax.axis("off")
ax.set_title("Paleta do mapa em cada tipo de visão (simulação de Machado et al., 2009)", fontsize=10, loc="left")
fig.savefig(AQUI / "paleta_daltonismo.png", dpi=150, bbox_inches="tight")

print("Contraste:"); [print(f"  {l['tema']:6} {l['elemento']:42} {l['razao']:5}:1  mín {l['minimo']}  {l['atende']}") for l in linhas]
print("Daltonismo:"); [print(f"  {d['visao']:12} rampa ordenada: {d['rampa_clara_para_escura']}  menor ΔE entre faixas: {d['menor_diferenca_entre_faixas_dE']}  EDL x faixas: {d['menor_diferenca_EDL_x_faixas_dE']}") for d in dalt]
