"""Monta a base unificada do MIRAVEC a partir dos tres arquivos do MVP.

Saidas em dados_tratados/:
  leituras.csv  - uma linha por armadilha por ciclo, com coordenada
  pontos_edl.csv - uma linha por ponto estrategico, com peso em EDLs
"""
import re
import unicodedata
import warnings
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore")

# Caminhos relativos a raiz do repositorio, como no pipeline em R.
RAIZ = Path(__file__).resolve().parents[2]
ORIGEM = RAIZ / "data" / "raw"
if not ORIGEM.exists() and (RAIZ / "dados" / "brutos").exists():
    ORIGEM = RAIZ / "dados" / "brutos"  # pasta de antes de 20/11/2026
SAIDA = RAIZ / "data" / "processed_py"


def localizar(padrao):
    """Acha o arquivo pelo padrao do nome, como faz o pipeline em R."""
    achados = sorted(ORIGEM.glob(padrao))
    if not achados:
        raise SystemExit(
            f"Nenhum arquivo em {ORIGEM} casa com '{padrao}'.\n"
            "Veja data/raw/README.md."
        )
    return achados[0]


F_LEITURAS = localizar("*PLANILHA*GERAL*OVT*.xlsx")
F_GEO = localizar("*eorreferenciamento*OVT*.xlsx")
F_EDL = localizar("*TOTAL*EDL*POR*DS*.xlsx")
LIM_LAT = (-8.30, -7.90)
LIM_LON = (-35.05, -34.80)
GRAU_LAT, GRAU_LON = 8, 34

DMS = re.compile(
    r"(\d{1,3})\s*[º°]\s*(\d{1,2})\s*'\s*([\d.]+)\s*(?:''|\")?\s*([NSEWLO])?"
)
GRAU_DEC = re.compile(r"^-?(\d{1,2})\s*[º°]\s*(\d{4,})\s*[\"']?\s*[NSWOL]?$")
ROMANO = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII"}


def chave_ovt(valor):
    """Normaliza o identificador da armadilha. REC 1001 e REC1001 sao o mesmo."""
    return re.sub(r"\s+", "", str(valor)).upper().strip()


def normaliza_coord(valor, alvo):
    """Converte qualquer um dos cinco formatos encontrados para grau decimal."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return None
    txt = str(valor).strip()
    if not txt or txt.lower() == "nan":
        return None

    achou = DMS.search(txt)
    if achou:
        grau, minuto, segundo, _ = achou.groups()
        return int(grau) + int(minuto) / 60 + float(segundo) / 3600

    # Grau seguido das casas decimais, sem minuto ("-34°9206846"), no DS 5.
    grau_dec = GRAU_DEC.match(txt)
    if grau_dec:
        return float(f"{grau_dec[1]}.{grau_dec[2]}")

    # O espaco aparece como separador decimal ("8 0803258") e tambem depois
    # do ponto ("8. 0194858"). Remover todo espaco resolve os dois casos.
    try:
        num = float(re.sub(r"\s+", "", txt).replace(",", "."))
    except ValueError:
        return None

    if abs(abs(num) - alvo) < 1:
        return num

    digitos = str(abs(int(num)))
    for corte in (1, 2, 3):
        if corte >= len(digitos):
            break
        cand = float(f"{digitos[:corte]}.{digitos[corte:]}")
        if abs(cand - alvo) < 1:
            return cand
    return None


def sul_oeste(valor):
    """Recife esta inteiro no quadrante sul-oeste; o sinal gravado nao e confiavel."""
    return None if valor is None else -abs(valor)


def no_recife(lat, lon):
    return (
        lat is not None
        and lon is not None
        and LIM_LAT[0] <= lat <= LIM_LAT[1]
        and LIM_LON[0] <= lon <= LIM_LON[1]
    )


def carrega_leituras():
    tab = pd.read_excel(F_LEITURAS, sheet_name="CICLO 1")
    col_obs = next(c for c in tab.columns if str(c).startswith("OBS"))
    tab = tab.rename(columns={col_obs: "OBS"})
    tab["id_ovt"] = tab.ID_OVT.map(chave_ovt)
    tab["n_ovos"] = pd.to_numeric(tab.N_OVOS, errors="coerce")
    tab["obs"] = tab.OBS.astype(str).str.strip().str.upper().replace("NAN", None)
    for col in ("DT_COLETA", "DT_LEITURA", "DT_DIG", "DT_ENVIO_DS"):
        tab[col] = pd.to_datetime(tab[col], errors="coerce")
    tab["dias_coleta_dig"] = (tab.DT_DIG - tab.DT_COLETA).dt.days
    return tab[
        [
            "Ano", "CICLOS", "DS", "BAIRRO", "BAIRRO_AREA", "id_ovt",
            "n_ovos", "obs", "DT_COLETA", "DT_LEITURA", "DT_DIG",
            "DT_ENVIO_DS", "dias_coleta_dig",
        ]
    ].rename(columns={"Ano": "ano", "CICLOS": "ciclo", "DS": "ds",
                      "BAIRRO": "bairro", "BAIRRO_AREA": "bairro_area"})


# --- 2024 e 2025: planilhas antigas, uma por distrito e uma aba por bairro ---
# Mesmas regras de ler_leituras_historicas() em R/01_ingestao.R, escritas de
# novo, sem copiar codigo, para a conferencia valer.
DIA_CICLO_1 = (1, 15)
DIAS_POR_CICLO = 15.2
TOLERANCIA_CICLO_D = 60
CODIGOS_OBS = {"F", "E", "R", "D", "REC"}
DATA_MIN, DATA_MAX = pd.Timestamp("2015-01-01"), pd.Timestamp("2035-12-31")
FORMATOS_DATA = [  # mesma ordem do como_data() do R
    (re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})"), (0, 1, 2)),
    (re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})"), (2, 1, 0)),
    (re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})"), (0, 1, 2)),
    (re.compile(r"^(\d{1,2})-(\d{1,2})-(\d{4})"), (2, 1, 0)),
]


def celula_texto(v):
    """Valor da celula como texto, como o readxl com col_types='text'."""
    if v is None or v == "":
        return None
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() else repr(v)
    s = " ".join(str(v).split())
    return s or None


def data_de_texto(s):
    if s is None:
        return pd.NaT
    d = pd.NaT
    if re.fullmatch(r"\d{5}", s):
        d = pd.Timestamp("1899-12-30") + pd.Timedelta(days=int(s))
    else:
        for rx, (a, m, dd) in FORMATOS_DATA:
            g = rx.match(s)
            if g:
                try:
                    d = pd.Timestamp(int(g.group(a + 1)), int(g.group(m + 1)), int(g.group(dd + 1)))
                    break
                except ValueError:
                    continue
    if pd.notna(d) and not (DATA_MIN <= d <= DATA_MAX):
        d = pd.NaT
    return d


def corrige_ano(ano, ciclo, d):
    """Devolve (data, regra). Dia e mes nunca mudam; so o ano."""
    if pd.isna(d):
        return pd.NaT, "sem data"
    esperada = pd.Timestamp(ano, *DIA_CICLO_1) + pd.Timedelta(days=round((ciclo - 1) * DIAS_POR_CICLO))
    if abs((d - esperada).days) <= TOLERANCIA_CICLO_D:
        return d, "original"
    melhor, dist = None, None
    for a in (ano - 1, ano, ano + 1):
        dia = 28 if (d.month, d.day) == (2, 29) else d.day
        c = pd.Timestamp(a, d.month, dia)
        x = abs((c - esperada).days)
        if dist is None or x < dist:
            melhor, dist = c, x
    if dist <= TOLERANCIA_CICLO_D:
        return melhor, "ano corrigido pelo ciclo"
    return pd.NaT, "descartada: longe do ciclo"


def carrega_leituras_historicas():
    import xlrd
    arquivos = sorted(p for p in ORIGEM.rglob("Planilha OVT DS-*.xls")
                      if re.fullmatch(r"OVITRAMPAS \d{4}", p.parent.name))
    linhas = []
    for arq in arquivos:
        ano = int(arq.parent.name.split()[-1])
        ds = re.search(r"DS-([IVX]+)", arq.name.upper()).group(1)
        livro = xlrd.open_workbook(arq)
        for folha in livro.sheets():
            m = [[celula_texto(folha.cell_value(i, j)) for j in range(folha.ncols)]
                 for i in range(folha.nrows)]
            # o readxl ignora linhas vazias no comeco e no fim da aba
            while m and all(c is None for c in m[0]):
                m.pop(0)
            while m and all(c is None for c in m[-1]):
                m.pop()
            if len(m) < 3:
                continue
            ncol = max((j + 1 for r in m for j, c in enumerate(r) if c is not None), default=0)
            m = [r[:ncol] + [None] * (ncol - len(r)) for r in m]
            hdr = next((i for i, r in enumerate(m)
                        if any(c and re.match(r"ID\.? ?OVT", c) for c in r)), None)
            if hdr is None or hdr < 1:
                continue
            cab = [(c or "").upper() for c in m[hdr]]
            col_id = next(j for j, c in enumerate(m[hdr]) if c and re.match(r"ID\.? ?OVT", c))
            inicio = [j for j, c in enumerate(m[hdr - 1])
                      if c and re.search(r"CICLO\s*\d+", c.upper())]
            # cabecalho incompleto num ciclo (Sitio dos Pintos, Brasilia Teimosa):
            # vale se a primeira coluna do bloco diz DATA ou esta em branco
            inicio = [j for j in inicio if j + 2 < ncol and (not cab[j] or "DATA" in cab[j])]
            if not inicio:
                continue
            ciclos = [int(re.search(r"\d+", m[hdr - 1][j]).group()) for j in inicio]
            corpo = []
            for r in m[hdr + 1:]:
                r = list(r)
                if r[col_id]:
                    r[col_id] = re.sub(r"[/-]", "", r[col_id])
                    r[col_id] = " ".join(r[col_id].split()) or None
                if r[col_id] and re.fullmatch(r"[A-Za-z]+\s*\d+", r[col_id]):
                    corpo.append(r)
            if not corpo:
                continue
            bairro = next((r[0] for r in corpo if r[0]), folha.name.strip())
            bairro = " ".join(bairro.split()).upper()
            area = " ".join(folha.name.split()).upper()
            for j, ciclo in zip(inicio, ciclos):
                for r in corpo:
                    obs = r[j + 2].upper() if r[j + 2] else None
                    try:
                        ovos = float(r[j + 1]) if r[j + 1] is not None else None
                    except ValueError:
                        ovos = None
                    d = data_de_texto(r[j])
                    if ovos is None and obs is None and pd.isna(d):
                        continue
                    cod = re.sub(r"[^A-Z]", "", obs) if obs else ""
                    dt, regra = corrige_ano(ano, ciclo, d)
                    linhas.append(dict(
                        ano=ano, ciclo=ciclo, ds=ds, bairro=bairro, bairro_area=area,
                        id_ovt=chave_ovt(r[col_id]), n_ovos=ovos,
                        obs=cod if cod in CODIGOS_OBS else None,
                        DT_COLETA=dt, regra_data=regra))
    tab = pd.DataFrame(linhas)
    if tab.empty:
        return tab
    antes = len(tab)
    tab = (tab.sort_values("n_ovos", key=lambda s: s.isna(), kind="stable")
              .drop_duplicates(["ano", "ciclo", "id_ovt"], keep="first"))
    print(f"leituras 2024-2025  {len(tab):6d}  (duplicadas removidas: {antes - len(tab)})")
    for c in ("DT_LEITURA", "DT_DIG", "DT_ENVIO_DS"):
        tab[c] = pd.NaT
    tab["dias_coleta_dig"] = float("nan")
    return tab


def carrega_geo():
    xls = pd.ExcelFile(F_GEO)
    blocos = []
    for aba in xls.sheet_names:
        bruto = pd.read_excel(F_GEO, sheet_name=aba, header=None)
        linha_hdr = next(
            (
                i
                for i in range(min(12, len(bruto)))
                if "ID OVT" in " ".join(str(v).upper() for v in bruto.iloc[i])
                and "LATITUDE" in " ".join(str(v).upper() for v in bruto.iloc[i])
            ),
            None,
        )
        if linha_hdr is None:
            continue
        tab = pd.read_excel(F_GEO, sheet_name=aba, header=linha_hdr)
        tab.columns = [str(c).strip().upper() for c in tab.columns]
        tab = tab[tab["ID OVT"].notna()]
        tab["id_ovt"] = tab["ID OVT"].map(chave_ovt)
        # As abas usam os mesmos formatos sujos do cadastro de EDL.
        tab["lat"] = tab.LATITUDE.map(
            lambda v: sul_oeste(normaliza_coord(v, GRAU_LAT))
        )
        tab["lon"] = tab.LONGITUDE.map(
            lambda v: sul_oeste(normaliza_coord(v, GRAU_LON))
        )
        blocos.append(tab[["id_ovt", "lat", "lon"]])
    geo = pd.concat(blocos, ignore_index=True).drop_duplicates("id_ovt")
    geo.loc[~geo.apply(lambda r: no_recife(r.lat, r.lon), axis=1), ["lat", "lon"]] = None
    return geo


GENERICAS = set(
    "R RUA AV S N SN DE DO DA DOS DAS E NAN US USF UPINHA PSF ESC M NAO TEM".split()
)
MESES = ("JANEIRO FEVEREIRO MARCO ABRIL MAIO JUNHO JULHO AGOSTO SETEMBRO "
         "OUTUBRO NOVEMBRO DEZEMBRO").split()


def texto(v):
    """Celula como texto; vazio para ausente."""
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)


def normaliza_texto(v):
    """Maiusculas, sem acento, sem pontuacao (igual a normalizar_texto do R)."""
    t = unicodedata.normalize("NFKD", texto(v))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.encode("ascii", "replace").decode().upper()
    return " ".join(re.sub(r"[^A-Z0-9 ]", " ", t).split())


def palavras(v):
    return {p for p in normaliza_texto(v).split() if len(p) > 1 and p not in GENERICAS}


def par_flex(a, b):
    """Par de coordenadas sem confiar na ordem das colunas (ler_par_coord_flex)."""
    def par(x, y):
        t = texto(x).strip()
        if "," in t and re.search(r"-?\d+\.\d+\s*,\s*-?\d+\.\d+", t):
            x, y = re.split(r"\s*,\s*", t, maxsplit=1)
        return sul_oeste(normaliza_coord(x, GRAU_LAT)), sul_oeste(normaliza_coord(y, GRAU_LON))
    def plausivel(p):
        return None not in p and 7 < abs(p[0]) < 9 and 34 < abs(p[1]) < 36
    for p in (par(a, b), par(b, a)):
        if plausivel(p):
            return p
    return None, None


def data_instalacao(celulas):
    """Data de instalacao nas anotacoes livres (ler_data_instalacao do R)."""
    for v in celulas:
        v = texto(v).strip()
        if not v:
            continue
        if re.fullmatch(r"\d{5}(\.0+)?", v):
            return (pd.Timestamp("1899-12-30") + pd.Timedelta(days=int(float(v)))).date(), "dia"
        # Celula de data: o pandas a entrega como "2026-01-26 00:00:00"; o
        # readxl, como serial do Excel. As duas formas sao aceitas nas duas
        # implementacoes.
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", v)
        if m:
            return pd.Timestamp(int(m[1]), int(m[2]), int(m[3])).date(), "dia"
        m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", v)
        if m:
            return pd.Timestamp(int(m[3]), int(m[2]), int(m[1])).date(), "dia"
        t = normaliza_texto(v)
        m = re.search(r"(" + "|".join(MESES) + r") (?:DE )?(\d{4})", t)
        if m and "RETIRAD" not in t:
            return pd.Timestamp(int(m[2]), MESES.index(m[1]) + 1, 1).date(), "mes"
    return None, None


def carrega_edl():
    """Cadastro de EDL, um local por linha. Mesma regra de ler_pontos_edl() do R."""
    xls = pd.ExcelFile(F_EDL)
    linhas = []
    for num in range(1, 9):
        aba = next((s for s in xls.sheet_names if s.strip() == f"DS {num} - TOTAL"), None)
        if aba is None:
            continue
        # dtype=str: como col_types = "text" no R
        bruto = pd.read_excel(F_EDL, sheet_name=aba, header=None, dtype=str)
        hdr_i = next(i for i in range(25) if sum(
            k in " ".join(texto(v).upper() for v in bruto.iloc[i])
            for k in ("TIPO PE", "LOGRADOURO", "BAIRRO", "COORDENADA")) >= 3)
        hdr = [texto(v).upper() for v in bruto.iloc[hdr_i]]
        col = lambda k: next(i for i, h in enumerate(hdr) if k in h)
        c_tipo, c_nome, c_logr = col("TIPO PE"), col("FANTASIA"), col("LOGRADOURO")
        c_bairro, c_coord, c_real = col("BAIRRO"), col("COORDENADA"), col("EDL REAL")
        categoria, depois_total, n = None, False, 0
        for _, r in bruto.iloc[hdr_i + 1:].iterrows():
            v = [None if pd.isna(x) else x for x in r.tolist()]
            if v[0] is not None and v[0].upper().startswith("EDL"):
                categoria = v[0].split("-", 1)[1].strip().title() if "-" in v[0] else ""
                continue
            if any(texto(x).strip().upper() == "TOTAL" for x in v):
                depois_total = True
                continue
            qt = pd.to_numeric(v[c_real], errors="coerce")
            if pd.isna(qt) or (v[c_nome] is None and v[c_logr] is None):
                continue
            n += 1
            lat, lon = par_flex(v[c_coord], v[c_coord + 1] if c_coord + 1 < len(v) else None)
            if not no_recife(lat, lon):
                lat = lon = None
            anot = v[c_real + 1:]
            data, prec = data_instalacao(anot)
            linhas.append(dict(
                id_edl=f"DS{num}-{n:03d}", ds=ROMANO[num], categoria=categoria,
                tipo_pe=texto(v[c_tipo]).strip().upper() or None,
                nome_pe=texto(v[c_nome]).strip() or None,
                logradouro=texto(v[c_logr]).strip() or None,
                bairro=texto(v[c_bairro]).strip().upper() or None,
                qt_edl=float(qt), lat=lat, lon=lon, data_instalacao=data, data_precisao=prec,
                status="retirada" if depois_total else "ativa",
                coord_fonte="planilha" if lat is not None else None, match_score=None,
            ))
    edl = pd.DataFrame(linhas)
    futura = pd.to_datetime(edl.data_instalacao) > pd.Timestamp.today().normalize()
    edl.loc[futura, "data_precisao"] = "suspeita (data futura)"
    return completa_coord_shapefile(edl)


def le_shapefile_edl():
    """Pontos dos shapefiles de EDL em graus decimais (ler_shapefile_edl do R)."""
    import shapefile
    from pyproj import CRS, Transformer

    pasta = ORIGEM / "ESTAÇÕES DISSEMINADORAS shapefile"
    pts = []
    for arq in sorted(pasta.rglob("*.shp")):
        crs = CRS.from_wkt(arq.with_suffix(".prj").read_text(encoding="latin-1"))
        para_grau = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
        camada = shapefile.Reader(str(arq), encoding="utf-8", encodingErrors="replace")
        campos = [f[0] for f in camada.fields[1:]]
        descr = [c for c in campos if c.upper() not in ("ID", "AREA", "PE_OU_PA")]
        de_nome = [c for c in campos if re.match(r"^(NOME|PONTO)", c.upper())] or \
                  [c for c in campos if re.match(r"^(TIPO|ENDERE)", c.upper())]
        juntar = lambda rec, cols: " ".join(t for t in (texto(rec[c]).strip() for c in cols) if t)
        for k, (forma, rec) in enumerate(zip(camada.shapes(), camada.records())):
            lon, lat = para_grau.transform(*forma.points[0])
            rec = dict(zip(campos, rec))
            pts.append(dict(
                ds=ROMANO[int(re.search(r"\d", arq.parent.name)[0])],
                ordem=f"{arq.parent.name}/{arq.name}#{k:04d}",
                lat=round(lat, 6), lon=round(lon, 6),
                pal=palavras(juntar(rec, descr)), pal_nome=palavras(juntar(rec, de_nome)),
            ))
    return pd.DataFrame(pts)


def completa_coord_shapefile(edl, nota_minima=0.6):
    """Mesmas duas passadas de completar_coord_shapefile() do R."""
    shp = le_shapefile_edl()
    alvo = edl.index[edl.lat.isna() & (edl.status == "ativa")]
    pares = []
    for i in alvo:
        chave = palavras(f"{texto(edl.at[i, 'nome_pe'])} {texto(edl.at[i, 'logradouro'])}")
        do_nome = palavras(edl.at[i, "nome_pe"])
        if not chave:
            continue
        for j in shp.index[shp.ds == edl.at[i, "ds"]]:
            comum = len(chave & shp.at[j, "pal"])
            nota = comum / len(chave)
            nome_ok = not do_nome or bool(do_nome & shp.at[j, "pal_nome"])
            if nota >= nota_minima and comum >= 2 and nome_ok:
                pares.append((-nota, edl.at[i, "id_edl"], shp.at[j, "ordem"], i, j))
    usado_i, usado_j = set(), set()
    for menos_nota, _, _, i, j in sorted(pares):
        if i in usado_i or j in usado_j:
            continue
        usado_i.add(i); usado_j.add(j)
        edl.loc[i, ["lat", "lon", "coord_fonte", "match_score"]] = [
            shp.at[j, "lat"], shp.at[j, "lon"], "shapefile", round(-menos_nota, 2)]
    for i in alvo:
        if i in usado_i:
            continue
        nome = palavras(edl.at[i, "nome_pe"])
        if len(nome) < 2:
            continue
        cabe = [j for j in shp.index[shp.ds == edl.at[i, "ds"]]
                if j not in usado_j and nome <= shp.at[j, "pal_nome"]]
        if len(cabe) == 1:
            usado_j.add(cabe[0])
            edl.loc[i, ["lat", "lon", "coord_fonte", "match_score"]] = [
                shp.at[cabe[0], "lat"], shp.at[cabe[0], "lon"], "shapefile", 1.0]
    return edl


def main():
    SAIDA.mkdir(parents=True, exist_ok=True)

    leituras = carrega_leituras()
    leituras["regra_data"] = leituras.DT_COLETA.notna().map({True: "original", False: "sem data"})
    leituras = pd.concat([leituras, carrega_leituras_historicas()], ignore_index=True)
    # contagem que e data do Excel (> 10.000) ou o numero do codigo da armadilha
    num_id = pd.to_numeric(leituras.id_ovt.astype(str).str.extract(r"(\d+)$")[0], errors="coerce")
    erro = (leituras.n_ovos > 10000) | (leituras.n_ovos == num_id)
    print(f"contagens descartadas {int(erro.sum()):5d}")
    leituras.loc[erro, "n_ovos"] = float("nan")
    geo = carrega_geo()
    edl = carrega_edl()

    antes = len(leituras)
    leituras = leituras.merge(geo, on="id_ovt", how="left")
    casadas = leituras.lat.notna().sum()

    print(f"leituras            {antes:6d}")
    print(f"  com coordenada    {casadas:6d}  ({100*casadas/antes:.1f}%)")
    print(f"armadilhas unicas   {leituras.id_ovt.nunique():6d}")
    print(f"  georreferenciadas {geo.lat.notna().sum():6d}")
    print()
    ativa = edl[edl.status == "ativa"]
    print(f"locais com EDL ativa {len(ativa):5d}  (retirados: {(edl.status == 'retirada').sum()})")
    print(f"  com coordenada    {ativa.lat.notna().sum():6d}  (pelo shapefile: {(ativa.coord_fonte == 'shapefile').sum()})")
    print(f"EDLs ativas         {int(ativa.qt_edl.sum()):6d}")
    print(f"  georreferenciadas {int(ativa.loc[ativa.lat.notna(),'qt_edl'].sum()):6d}")

    leituras.to_csv(SAIDA / "leituras.csv", index=False)
    edl.to_csv(SAIDA / "pontos_edl.csv", index=False)


if __name__ == "__main__":
    main()
