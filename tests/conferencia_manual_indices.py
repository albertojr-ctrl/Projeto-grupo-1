"""Conferencia manual do IPO e do IDO (epico 3 do backlog).

Le as celulas direto das planilhas brutas, sem nenhuma funcao do pipeline,
lista os ovos de cada armadilha de uma amostra e faz a conta como se faz a
mao: IPO = positivas / examinadas x 100; IDO = ovos / positivas. Depois
compara com o que o pipeline (python -m pipeline) gravou em data/processed/leituras_tidy.csv.

    python tests/conferencia_manual_indices.py

Saida: data/processed/conferencia_manual_indices.csv (por recorte),
conferencia_manual_indices_resumo.csv (para a aba Qualidade da pagina) e o detalhe na tela.
"""
from pathlib import Path
import csv
import openpyxl
import xlrd

RAIZ = Path(__file__).resolve().parents[1]
BRUTOS = RAIZ / "data" / "raw"
TIDY = RAIZ / "data" / "processed" / "leituras_tidy.csv"

# Amostra: um bairro pequeno de cada fonte, um ciclo cada.
AMOSTRA_2026 = [("RECIFE ANTIGO", 1), ("SOLEDADE", 6), ("ALTO DO MANDÚ", 10), ("DERBY", 6)]
AMOSTRA_2024 = [("Planilha OVT DS-I.xls", "COELHOS", 10)]


def conta(ovos):
    """A conta feita a mao: so entra quem tem numero na coluna de ovos."""
    examinadas = [o for o in ovos if o is not None]
    positivas = [o for o in examinadas if o > 0]
    return {
        "examinadas": len(examinadas), "positivas": len(positivas), "ovos": sum(positivas),
        "ipo": round(100 * len(positivas) / len(examinadas), 2) if examinadas else None,
        "ido": round(sum(positivas) / len(positivas), 2) if positivas else None,
    }


def numero(v):
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


linhas = []

# 2026: planilha geral, colunas pelo nome do cabecalho.
arq = next(BRUTOS.glob("PLANILHA GERAL*.xlsx"))
ws = openpyxl.load_workbook(arq, read_only=True, data_only=True).worksheets[0]
it = ws.iter_rows(values_only=True)
cab = [str(c).split("\n")[0].strip() if c else "" for c in next(it)]
i_bairro, i_ciclo, i_id, i_ovos = (cab.index(c) for c in ("BAIRRO", "CICLOS", "ID_OVT", "N_OVOS"))
regs = [r for r in it if r[i_id]]
for bairro, ciclo in AMOSTRA_2026:
    sel = [(r[i_id], numero(r[i_ovos])) for r in regs
           if str(r[i_bairro]).strip().upper() == bairro and numero(r[i_ciclo]) == ciclo]
    linhas.append({"fonte": arq.name, "ano": 2026, "bairro": bairro, "ciclo": ciclo,
                   "armadilhas": sel, **conta([o for _, o in sel])})

# 2024: planilha antiga, aba do bairro, bloco "CICLO n" (DATA, OVOS, OBS).
for nome, aba, ciclo in AMOSTRA_2024:
    sh = xlrd.open_workbook(BRUTOS / "OVITRAMPAS 2024" / nome).sheet_by_name(aba)
    rows = [[sh.cell_value(i, j) for j in range(sh.ncols)] for i in range(sh.nrows)]
    h = next(i for i, r in enumerate(rows) if any(str(c).startswith("ID. OVT") for c in r))
    col_id = next(j for j, c in enumerate(rows[h]) if str(c).startswith("ID. OVT"))
    col_ciclo = next(j for j, c in enumerate(rows[h - 1]) if str(c).strip().upper() == f"CICLO {ciclo}")
    sel = [(str(r[col_id]).strip(), numero(r[col_ciclo + 1])) for r in rows[h + 1:]
           if str(r[col_id]).strip()[:3].isalpha() and any(ch.isdigit() for ch in str(r[col_id]))]
    linhas.append({"fonte": f"OVITRAMPAS 2024/{nome} [{aba}]", "ano": 2024, "bairro": aba, "ciclo": ciclo,
                   "armadilhas": sel, **conta([o for _, o in sel])})

# O que o pipeline calculou para os mesmos recortes.
tidy = list(csv.DictReader(open(TIDY, encoding="utf-8")))
saida = []
for l in linhas:
    ids = {i.replace(" ", "").upper() for i, _ in l["armadilhas"]}
    p = [numero(r["n_ovos"]) for r in tidy
         if int(float(r["ano"])) == l["ano"] and int(float(r["ciclo"])) == l["ciclo"] and r["id_ovt"] in ids]
    c = conta(p)
    print(f"\n{l['fonte']} · ciclo {l['ciclo']}")
    print("  ovos por armadilha:", ", ".join(f"{i}={'' if o is None else int(o)}" for i, o in l["armadilhas"]))
    print(f"  a mao:    {l['examinadas']} examinadas, {l['positivas']} positivas, {int(l['ovos'])} ovos -> IPO {l['ipo']}%  IDO {l['ido']}")
    print(f"  pipeline: {c['examinadas']} examinadas, {c['positivas']} positivas, {int(c['ovos'])} ovos -> IPO {c['ipo']}%  IDO {c['ido']}")
    igual = all(l[k] == c[k] for k in ("examinadas", "positivas", "ovos", "ipo", "ido"))
    print("  ->", "IGUAL" if igual else "DIFERENTE")
    saida.append({"fonte": l["fonte"], "ano": l["ano"], "bairro": l["bairro"], "ciclo": l["ciclo"],
                  **{f"{k}_mao": l[k] for k in ("examinadas", "positivas", "ovos", "ipo", "ido")},
                  **{f"{k}_pipeline": c[k] for k in ("examinadas", "positivas", "ovos", "ipo", "ido")},
                  "igual": igual})

with open(RAIZ / "data" / "processed" / "conferencia_manual_indices.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(saida[0])); w.writeheader(); w.writerows(saida)
with open(RAIZ / "data" / "processed" / "conferencia_manual_indices_resumo.csv", "w", newline="", encoding="utf-8") as f:
    import datetime
    f.write(f"iguais,metricas,data\n{sum(s['igual'] for s in saida)},{len(saida)},{datetime.date.today()}\n")
print(f"\n{sum(s['igual'] for s in saida)} de {len(saida)} recortes iguais.")
