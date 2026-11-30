"""Tabela comparativa das bases de EDL dos oito distritos, gerada do dado: cabeçalho, colunas,
formatos de coordenada e o que o pipeline recuperou.

    python docs/inventario_edl.py      (depois de python -m pipeline)

Saída: data/processed/inventario_edl_distritos.csv
"""
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline.config import DIR_SAIDA, DS_ROMANO  # noqa: E402
from pipeline.extracao.planilhas import ler_abas_edl  # noqa: E402

PADRAO = {"Nº", "QT.", "RESP. PELO PE", "TIPO PE.", "NOME FANTASIA/COMERCIAL", "LOGRADOURO", "BAIRRO",
          "COORDENADAS", "TAMANHO", "QUANT. DE EDL REAL"}


def formato(x):
    x = " ".join(str(x).split()) if x is not None else ""
    regras = [
        (lambda t: t == "", "vazio"),
        (lambda t: re.search(r"[º°'\"]", t), "grau, minuto e segundo"),
        (lambda t: re.search(r"(?i)m2|m²", t), "area no lugar da coordenada"),
        (lambda t: re.search(r"\d[eE][+-]?\d", t), "notacao cientifica (8.02E7)"),
        (lambda t: re.fullmatch(r"-?\d{1,2}\.\d{3,}", t), "decimal com ponto"),
        (lambda t: re.search(r"-?\d{1,2}\.\d{4,}\s*[,;/ ]\s*-?\d{2}\.\d{4,}", t), "decimal com ponto"),
        (lambda t: re.search(r"\d+\.\s+\d+|\d \d{5,}", t), "espaco no lugar do ponto"),
        (lambda t: re.search(r"-?\d{6,}", t), "sem separador decimal"),
        (lambda t: re.search(r"\d+,\d{4,}", t), "virgula decimal"),
    ]
    return next((nome for f, nome in regras if f(x)), "outro")


pontos = pd.read_csv(DIR_SAIDA / "pontos_edl.csv")
linhas = []
for i, (aba, m) in enumerate(sorted(ler_abas_edl().items())):
    sobe = lambda r: [" ".join(str(c).split()).upper() if c is not None else "" for c in r]
    h = next(k for k, r in enumerate(m) if any("RESP. PELO PE" in c for c in sobe(r)))
    tot = next((k for k, r in enumerate(m) if any(c.startswith("TOTAL") for c in sobe(r))), None)
    cab = [" ".join(str(c).split()) for c in m[h] if c is not None]
    col = next(j for j, c in enumerate(sobe(m[h])) if "COORD" in c)
    corpo = [r for r in m[h + 1:(tot if tot is not None else len(m))] if sum(c is not None for c in r) > 2]
    fmt = Counter(formato(r[col] if col < len(r) else None) for r in corpo)
    p = pontos[(pontos.ds == DS_ROMANO[i]) & (pontos.status == "ativa")]
    abaixo = 0 if tot is None else sum(sum(c is not None for c in r) > 2 for r in m[tot + 1:])
    linhas.append(dict(
        distrito=DS_ROMANO[i], aba=aba, linha_cabecalho=h + 1, colunas=len(cab),
        colunas_proprias="; ".join(c for c in cab if c not in PADRAO), linhas_ate_total=len(corpo),
        linhas_abaixo_do_total=abaixo,
        formatos_coordenada="; ".join(f"{k} ({v})" for k, v in sorted(fmt.items())),
        locais_ativos=len(p), coord_planilha=int((p.coord_fonte == "planilha").sum()),
        coord_shapefile=int((p.coord_fonte == "shapefile").sum()), sem_coordenada=int(p.coord_fonte.isna().sum()),
        com_data_instalacao=int(p.data_instalacao.notna().sum())))
inv = pd.DataFrame(linhas)
inv.to_csv(DIR_SAIDA / "inventario_edl_distritos.csv", index=False)
print(inv.to_string(index=False))
