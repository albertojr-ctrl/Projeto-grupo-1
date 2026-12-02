"""Extração das planilhas e shapefiles da GEVACZ em data/raw/ (modo sem banco).

Devolve o dado como veio, só com o necessário para ler certo. A limpeza é toda em
pipeline/tratamento.py e vale igual para esta fonte e para o Neon.

Cada célula vira texto do mesmo jeito para as duas fontes: data -> número de série do Excel,
número inteiro -> "12", espaços nas pontas removidos, célula vazia -> None.
"""
import datetime as dt
import re
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from ..config import DIR_BRUTOS
from ..util import como_data, log, normalizar_id_ovt

_ORIGEM_EXCEL = dt.datetime(1899, 12, 30)


@dataclass
class Camada:
    """Uma camada de shapefile: atributos, geometria (shapely) e projeção (WKT)."""
    arquivo: str
    crs: str
    atributos: list = field(default_factory=list)
    geometrias: list = field(default_factory=list)


# --- Localização dos arquivos ---------------------------------------------------------------

def localizar(padrao, pasta=DIR_BRUTOS):
    """Acha o arquivo pelo padrão do nome: os nomes originais têm acentos e espaços irregulares."""
    rx = re.compile(padrao, re.I)
    achados = sorted(p for p in Path(pasta).iterdir() if p.is_file() and rx.search(p.name))
    if not achados:
        raise SystemExit(f"Nenhum arquivo em {pasta} casa com '{padrao}'. Veja data/raw/README.md.")
    return achados[0]


def localizar_pasta(padrao, pasta=DIR_BRUTOS):
    rx = re.compile(padrao, re.I)
    achadas = sorted(p for p in Path(pasta).iterdir() if p.is_dir() and rx.search(p.name))
    return achadas[0] if achadas else None


# --- Células como texto -------------------------------------------------------------------------

def celula(v):
    """Valor de uma célula como texto, com a mesma regra para xlsx, xls e Neon."""
    if v is None:
        return None
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, dt.datetime):
        v = (v - _ORIGEM_EXCEL).total_seconds() / 86400
    elif isinstance(v, dt.date):
        v = (dt.datetime(v.year, v.month, v.day) - _ORIGEM_EXCEL).days
    if isinstance(v, (int, float)):
        if isinstance(v, float) and v != v:
            return None
        return str(int(v)) if float(v).is_integer() else repr(float(v))
    s = str(v).strip()
    return s or None


def _sem_linhas_vazias_nas_pontas(linhas):
    while linhas and all(c is None for c in linhas[0]):
        linhas.pop(0)
    while linhas and all(c is None for c in linhas[-1]):
        linhas.pop()
    return linhas


def ler_aba_xlsx(caminho, aba, como_texto=True):
    """Linhas de uma aba de .xlsx. Com como_texto, cada célula passa por celula()."""
    import openpyxl
    livro = openpyxl.load_workbook(caminho, read_only=True, data_only=True)
    try:
        conv = celula if como_texto else (lambda v: (v.strip() or None) if isinstance(v, str) else v)
        linhas = [[conv(v) for v in r] for r in livro[aba].iter_rows(values_only=True)]
    finally:
        livro.close()
    return _sem_linhas_vazias_nas_pontas(linhas)


def abas_xlsx(caminho):
    import openpyxl
    livro = openpyxl.load_workbook(caminho, read_only=True)
    nomes = list(livro.sheetnames)
    livro.close()
    return nomes


def achar_cabecalho(linhas, chaves, minimo, ate=25):
    """Primeira linha (entre as 25 de cima) que contém pelo menos `minimo` das palavras-chave."""
    for i, r in enumerate(linhas[:ate]):
        junta = " ".join(str(c).upper() for c in r if c is not None)
        if sum(k in junta for k in chaves) >= minimo:
            return i
    return None


# --- F1: leituras de 2026 -------------------------------------------------------------------

def ler_leituras_2026():
    """Planilha geral de digitação: a aba "CICLO 1" tem os 12 ciclos de 2026."""
    caminho = localizar(r"PLANILHA.*GERAL.*OVT.*\.xlsx$")
    log("lendo leituras de 2026: ", caminho.name)
    linhas = ler_aba_xlsx(caminho, abas_xlsx(caminho)[0], como_texto=False)
    cab = [str(c).strip() if c is not None else "" for c in linhas[0]]
    col = {n: cab.index(n) for n in ("Ano", "CICLOS", "DS", "BAIRRO", "BAIRRO_AREA", "ID_OVT",
                                     "N_OVOS", "DT_COLETA", "DT_LEITURA", "DT_DIG", "DT_ENVIO_DS")}
    # o cabeçalho da observação traz a legenda inteira junto: acha pelo prefixo
    c_obs = next((j for j, n in enumerate(cab) if n.startswith("OBS")), None)

    def num(v):
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None

    regs = []
    for r in linhas[1:]:
        g = lambda n: r[col[n]] if col[n] < len(r) else None
        obs = r[c_obs] if c_obs is not None and c_obs < len(r) else None
        obs = str(obs).strip().upper() if obs is not None else None
        regs.append(dict(
            ano=int(g("Ano")) if g("Ano") is not None else None,
            ciclo=int(g("CICLOS")) if g("CICLOS") is not None else None,
            ds=str(g("DS")).strip() if g("DS") is not None else None,
            bairro=str(g("BAIRRO")).strip() if g("BAIRRO") is not None else None,
            bairro_area=str(g("BAIRRO_AREA")).strip() if g("BAIRRO_AREA") is not None else None,
            id_ovt_cru=str(g("ID_OVT")) if g("ID_OVT") is not None else None,
            id_ovt=normalizar_id_ovt(g("ID_OVT")),
            n_ovos=num(g("N_OVOS")),
            obs=None if obs in (None, "", "NA") else obs,
            dt_coleta=como_data(g("DT_COLETA")), dt_leitura=como_data(g("DT_LEITURA")),
            dt_dig=como_data(g("DT_DIG")), dt_envio_ds=como_data(g("DT_ENVIO_DS")),
            fonte="PLANILHA GERAL OVT 2026",
        ))
    return pd.DataFrame(regs)


# --- F1b: leituras de 2024 e 2025 (planilhas antigas) ------------------------------------------

def ler_leituras_historicas():
    """Uma planilha .xls por distrito e ano, uma aba por bairro, os ciclos lado a lado.

             |        |    | CICLO 1 |            |     | CICLO 2 | ...
      BAIRRO | AGENTE | QT | ID. OVT | DATA | NUMERO OVOS | OBS | DATA | ...

    O cabeçalho é achado pelo conteúdo ("ID. OVT"); cada bloco de ciclo, pela linha de cima.
    Devolve uma linha por armadilha e ciclo, sem limpeza (ela fica em tratamento.py).
    """
    import xlrd
    arquivos = sorted(p for p in DIR_BRUTOS.rglob("*.xls")
                      if re.fullmatch(r"Planilha OVT DS-[IVX]+\.xls", p.name, re.I)
                      and re.fullmatch(r"OVITRAMPAS \d{4}", p.parent.name))
    if not arquivos:
        log("AVISO: nenhuma planilha de anos anteriores em data/raw/OVITRAMPAS <ano>/")
        return pd.DataFrame()
    linhas = []
    for arq in arquivos:
        ano = int(arq.parent.name.split()[-1])
        ds = re.search(r"DS-([IVX]+)", arq.name.upper())[1]
        livro = xlrd.open_workbook(arq)
        for folha in livro.sheets():
            m = [[celula(folha.cell_value(i, j)) if folha.cell_type(i, j) not in (0, 6) else None
                  for j in range(folha.ncols)] for i in range(folha.nrows)]
            m = [[" ".join(c.split()) if isinstance(c, str) else c for c in r] for r in m]
            linhas += _blocos_da_aba(_sem_linhas_vazias_nas_pontas(m), ano, ds,
                                     f"{arq.parent.name}/{arq.name} [{folha.name}]", folha.name)
    return pd.DataFrame(linhas)


def _blocos_da_aba(m, ano, ds, fonte, aba):
    if len(m) < 3:
        return []
    ncol = max((j + 1 for r in m for j, c in enumerate(r) if c is not None), default=0)
    m = [r[:ncol] + [None] * (ncol - len(r)) for r in m]
    eh_id = re.compile(r"^ID\.? ?OVT")
    hdr = next((i for i, r in enumerate(m) if any(c and eh_id.match(c) for c in r)), None)
    if hdr is None or hdr < 1:
        return []
    cab = [(c or "").upper() for c in m[hdr]]
    col_id = next(j for j, c in enumerate(cab) if eh_id.match(c))
    inicio = [j for j, c in enumerate(m[hdr - 1]) if c and re.search(r"CICLO\s*\d+", c.upper())]
    # cabeçalho incompleto num ciclo (Sítio dos Pintos, Brasília Teimosa): o bloco vale se a
    # primeira coluna diz DATA ou está em branco
    inicio = [j for j in inicio if j + 2 < ncol and (not cab[j] or "DATA" in cab[j])]
    ciclos = [int(re.search(r"\d+", m[hdr - 1][j])[0]) for j in inicio]
    corpo = []
    for r in m[hdr + 1:]:
        cru = r[col_id]
        limpo = " ".join(re.sub(r"[/-]", "", cru).split()) if cru else None
        if limpo and re.fullmatch(r"[A-Za-z]+\s*\d+", limpo):   # rodapé não tem código
            corpo.append((r, cru, limpo))
    if not inicio or not corpo:
        return []
    bairro = next((r[0] for r, _, _ in corpo if r[0]), " ".join(aba.split()))
    saida = []
    for j, ciclo in zip(inicio, ciclos):
        for r, cru, limpo in corpo:
            try:
                ovos = float(r[j + 1]) if r[j + 1] is not None else None
            except ValueError:
                ovos = None
            obs = r[j + 2].upper() if r[j + 2] else None
            d = como_data(r[j])
            if ovos is None and obs is None and pd.isna(d):
                continue
            saida.append(dict(
                ano=ano, ciclo=ciclo, ds=ds, bairro=bairro.upper(),
                bairro_area=" ".join(aba.split()).upper(), id_ovt_cru=cru,
                id_ovt=normalizar_id_ovt(limpo), n_ovos=ovos, obs=obs, dt_coleta=d,
                dt_leitura=pd.NaT, dt_dig=pd.NaT, dt_envio_ds=pd.NaT, fonte=fonte))
    return saida


# --- F2: georreferenciamento das ovitrampas ----------------------------------------------------

def ler_georreferencia():
    """Uma aba por distrito; o cabeçalho é achado pelo conteúdo. Coordenada ainda em texto."""
    caminho = localizar(r"GEORREFERENCIAMENTO.*OVT.*\.xlsx$")
    log("lendo georreferenciamento: ", caminho.name)
    regs = []
    for aba in abas_xlsx(caminho):
        linhas = ler_aba_xlsx(caminho, aba)
        h = achar_cabecalho(linhas, ("ID OVT", "LATITUDE", "LONGITUDE"), minimo=2)
        if h is None:
            continue
        cab = [(c or "").strip().upper() for c in linhas[h]]
        if not {"ID OVT", "LATITUDE", "LONGITUDE"} <= set(cab):
            continue
        i_id, i_lat, i_lon = cab.index("ID OVT"), cab.index("LATITUDE"), cab.index("LONGITUDE")
        for r in linhas[h + 1:]:
            r = r + [None] * (len(cab) - len(r))
            if r[i_id] is not None:
                regs.append(dict(id_ovt_cru=r[i_id], lat_texto=r[i_lat], lon_texto=r[i_lon]))
    return pd.DataFrame(regs)


# --- F3: cadastro de EDL e shapefiles ---------------------------------------------------------

def ler_abas_edl():
    """Abas "DS n - TOTAL" do cadastro de EDL, como listas de linhas de texto."""
    caminho = localizar(r"TOTAL.*EDL.*POR.*DS.*\.xlsx$")
    log("lendo cadastro de EDL: ", caminho.name)
    abas = {}
    for aba in abas_xlsx(caminho):
        if re.fullmatch(r"DS \d - TOTAL", aba.strip()):
            abas[aba.strip()] = ler_aba_xlsx(caminho, aba)
    return abas


def ler_camadas(padrao_pasta, padrao_arquivo=r"\.shp$"):
    """Camadas de uma pasta de shapefiles, com o caminho relativo como nome ("DS 1/x.shp")."""
    import shapefile
    from shapely.geometry import shape
    pasta = localizar_pasta(padrao_pasta)
    if pasta is None:
        return None
    camadas = []
    for arq in sorted(pasta.rglob("*.shp"), key=lambda p: str(p).encode()):
        if not re.search(padrao_arquivo, arq.name):
            continue
        cpg = arq.with_suffix(".cpg")
        cod = "utf-8"
        if cpg.exists() and "1252" in cpg.read_text(errors="ignore"):
            cod = "cp1252"
        with warnings.catch_warnings():   # o pyshp avisa quando o .cpg diz "ANSI 1252"
            warnings.simplefilter("ignore")
            leitor = shapefile.Reader(str(arq), encoding=cod, encodingErrors="replace")
        nomes = [f[0] for f in leitor.fields[1:]]
        prj = next((p for p in arq.parent.iterdir()
                    if p.is_file() and p.stem.lower() == arq.stem.lower() and p.suffix.lower() == ".prj"), None)
        if prj is None:
            leitor.close()
            raise FileNotFoundError(f"Arquivo de projeção (.prj) ausente para o shapefile: {arq}")
        cam = Camada(arquivo=str(arq.relative_to(pasta)), crs=prj.read_text(encoding="latin-1"))
        for forma, rec in zip(leitor.shapes(), leitor.records()):
            cam.atributos.append({n: _valor_atributo(v) for n, v in zip(nomes, rec)})
            cam.geometrias.append(shape(forma.__geo_interface__))
        leitor.close()
        camadas.append(cam)
    return camadas


def _valor_atributo(v):
    if isinstance(v, bytes):
        v = v.decode("latin-1", "replace")
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


def extrair():
    """Tudo o que o pipeline precisa, lido de data/raw/."""
    return dict(
        leituras_2026=ler_leituras_2026(),
        leituras_hist=ler_leituras_historicas(),
        geo=ler_georreferencia(),
        edl_abas=ler_abas_edl(),
        camadas_edl=ler_camadas(r"^ESTA.*DISSEMINADORAS"),
        camadas_bairros=ler_camadas(r"^BASE Distritos", r"^DS[IVX]+\.shp$"),
        origem=dict(fonte="planilhas", servidor=None,
                    extraido_em=pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S")),
    )
