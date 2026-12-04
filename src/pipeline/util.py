"""Funções pequenas usadas por várias etapas: chaves, coordenadas, datas, texto, distância."""
import datetime as dt
import re
import sys
import time
import unicodedata

import numpy as np
import pandas as pd

from .config import DATA_MAXIMA, DATA_MINIMA, GRAU_LAT, GRAU_LON, LIM_LAT, LIM_LON

_INICIO = time.time()


def log(*partes):
    """Mensagem de etapa, com a hora."""
    print(time.strftime("[%H:%M:%S] ") + "".join(str(p) for p in partes), flush=True)


def bloco(titulo, tabela):
    """Imprime uma tabela com título, para o log da execução."""
    print("\n" + "-" * 62 + "\n" + titulo + "\n" + "-" * 62)
    if isinstance(tabela, dict):
        tabela = pd.DataFrame({"item": list(tabela), "valor": list(tabela.values())})
    with pd.option_context("display.width", 160, "display.max_columns", 30, "display.max_rows", 60):
        print(tabela.to_string(index=False))
    sys.stdout.flush()


# --- Chaves ---------------------------------------------------------------------------------

def normalizar_id_ovt(valor):
    """REC 1001 e REC1001 são a mesma armadilha: sem espaço e em maiúsculas.

    Sem isso a junção com o georreferenciamento perde 370 armadilhas em silêncio.
    """
    if valor is None or (isinstance(valor, float) and np.isnan(valor)):
        return None
    return re.sub(r"\s+", "", str(valor)).upper()


def normalizar_texto(v):
    """Maiúsculas, sem acento, sem pontuação, espaços simples."""
    t = "" if v is None or (isinstance(v, float) and np.isnan(v)) else str(v)
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c)).upper()
    return " ".join(re.sub(r"[^A-Z0-9 ]", " ", t).split())


def chave_bairro(v):
    """O cadastro de EDL grava a subárea ("CAMPO GRANDE - AREA 1", "IBURA 03"); a leitura, o bairro."""
    return re.sub(r"( AREA)?( [0-9]+| I{1,3}| IV| V)$", "", normalizar_texto(v))


GENERICAS = set("R RUA AV S N SN DE DO DA DOS DAS E NAN US USF UPINHA PSF ESC M NAO TEM".split())


def palavras(v):
    """Palavras que identificam um local (sem tipo de logradouro, preposição ou sigla)."""
    return {p for p in normalizar_texto(v).split() if len(p) > 1 and p not in GENERICAS}


def texto(v):
    """Célula como texto, '' para vazio."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return ""
    return str(v)


def vazio(v):
    return v is None or (isinstance(v, float) and np.isnan(v)) or (isinstance(v, str) and v == "")


# --- Coordenadas ---------------------------------------------------------------------------------

_DMS = re.compile(r"(\d{1,3})\s*[º°]\s*(\d{1,2})\s*'\s*([\d.]+)")
_GRAU_DEC = re.compile(r"^-?(\d{1,2})\s*[º°]\s*(\d{4,})\s*[\"']?\s*[NSWOL]?$")


def ler_coordenada(valor, alvo):
    """Converte os sete formatos encontrados nas planilhas para grau decimal.

    1 decimal (-8.059653) · 2 inteiro sem separador (-8067246) · 3 grau/minuto/segundo
    (8°4'52.59"S) · 4 espaço como separador (8 0803258) · 5 espaço depois do ponto
    (8. 0194858) · 6 par numa célula (em ler_par_flex) · 7 grau + decimais (-34°9206846).
    No formato 2 a escala varia de linha para linha: a vírgula entra onde o número bate
    com a magnitude esperada (8 para latitude, 34 para longitude).
    """
    if vazio(valor):
        return None
    t = str(valor).strip()
    if not t or t.lower() in ("nan", "na"):
        return None
    m = _DMS.search(t)
    if m:
        return int(m[1]) + int(m[2]) / 60 + float(m[3]) / 3600
    m = _GRAU_DEC.match(t)
    if m:
        return float(f"{m[1]}.{m[2]}")
    try:
        num = float(re.sub(r"\s+", "", t).replace(",", "."))
    except ValueError:
        return None
    if not np.isfinite(num):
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


def sul_oeste(v):
    """O Recife inteiro está no quadrante sul-oeste; o sinal gravado não é confiável."""
    return None if v is None else -abs(v)


def no_recife(lat, lon):
    return (lat is not None and lon is not None and not np.isnan(lat) and not np.isnan(lon)
            and LIM_LAT[0] <= lat <= LIM_LAT[1] and LIM_LON[0] <= lon <= LIM_LON[1])


def ler_par(a, b):
    t = texto(a).strip()
    if re.search(r"-?\d+\.\d+\s*,\s*-?\d+\.\d+", t):      # formato 6: "lat, lon" numa célula
        a, b = re.split(r"\s*,\s*", t, maxsplit=1)
    return sul_oeste(ler_coordenada(a, GRAU_LAT)), sul_oeste(ler_coordenada(b, GRAU_LON))


def ler_par_flex(a, b):
    """Par de coordenadas sem confiar na ordem das colunas (no DS 5 há colunas trocadas)."""
    def plausivel(p):
        return None not in p and 7 < abs(p[0]) < 9 and 34 < abs(p[1]) < 36
    for p in (ler_par(a, b), ler_par(b, a)):
        if plausivel(p):
            return p
    return None, None


def distancia_m(lat1, lon1, lat2, lon2):
    """Haversine em metros; vetorizada (numpy)."""
    rad = np.pi / 180
    dlat = (np.asarray(lat2) - lat1) * rad
    dlon = (np.asarray(lon2) - lon1) * rad
    h = np.sin(dlat / 2) ** 2 + np.cos(lat1 * rad) * np.cos(np.asarray(lat2) * rad) * np.sin(dlon / 2) ** 2
    return 2 * 6371000 * np.arcsin(np.minimum(1, np.sqrt(h)))


def matriz_distancias(lat_a, lon_a, lat_b, lon_b):
    """Distância de cada ponto de A a cada ponto de B (linhas = A)."""
    la = np.asarray(lat_a, float)[:, None]
    lo = np.asarray(lon_a, float)[:, None]
    return distancia_m(la, lo, np.asarray(lat_b, float)[None, :], np.asarray(lon_b, float)[None, :])


# --- Datas ---------------------------------------------------------------------------------------

_MIN, _MAX = pd.Timestamp(DATA_MINIMA), pd.Timestamp(DATA_MAXIMA)
_ORIGEM_EXCEL = pd.Timestamp("1899-12-30")
_FORMATOS = [  # mesma ordem de tentativa nas duas fontes
    (re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})"), (0, 1, 2)),
    (re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})"), (2, 1, 0)),
    (re.compile(r"^(\d{4})/(\d{1,2})/(\d{1,2})"), (0, 1, 2)),
    (re.compile(r"^(\d{1,2})-(\d{1,2})-(\d{4})"), (2, 1, 0)),
]


def como_data(v):
    """Data, venha a célula como data, serial do Excel (número ou texto) ou texto.

    Fora de 2015-2035 é erro de digitação ("14/06/20260") e vira vazio.
    """
    d = pd.NaT
    if vazio(v):
        return d
    if isinstance(v, (pd.Timestamp, dt.datetime, dt.date)):
        d = pd.Timestamp(v).normalize()
    elif isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, bool):
        d = _ORIGEM_EXCEL + pd.Timedelta(days=int(v))
    else:
        t = str(v).strip()
        if re.fullmatch(r"\d{5}", t):
            d = _ORIGEM_EXCEL + pd.Timedelta(days=int(t))
        else:
            for rx, (a, m, dd) in _FORMATOS:
                g = rx.match(t)
                if g:
                    try:
                        d = pd.Timestamp(int(g[a + 1]), int(g[m + 1]), int(g[dd + 1]))
                        break
                    except ValueError:
                        continue
    if pd.notna(d) and not (_MIN <= d <= _MAX):
        d = pd.NaT
    return d


MESES = ("JANEIRO FEVEREIRO MARCO ABRIL MAIO JUNHO JULHO AGOSTO SETEMBRO "
         "OUTUBRO NOVEMBRO DEZEMBRO").split()


def ler_data_instalacao(celulas):
    """Data de instalação nas anotações livres do cadastro de EDL.

    Aparece como serial do Excel, "Instalada em 16/05/2026" ou só o mês ("INSTALAÇÃO ABRIL
    2026"). Uma anotação de retirada não é data de instalação. Devolve (data, precisão).
    """
    for v in celulas:
        v = texto(v).strip()
        if not v:
            continue
        if re.fullmatch(r"\d{5}(\.0+)?", v):
            return (_ORIGEM_EXCEL + pd.Timedelta(days=int(float(v)))), "dia"
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", v)
        if m:
            return pd.Timestamp(int(m[1]), int(m[2]), int(m[3])), "dia"
        m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", v)
        if m:
            return pd.Timestamp(int(m[3]), int(m[2]), int(m[1])), "dia"
        t = normalizar_texto(v)
        m = re.search(r"(" + "|".join(MESES) + r") (?:DE )?(\d{4})", t)
        if m and "RETIRAD" not in t:
            return pd.Timestamp(int(m[2]), MESES.index(m[1]) + 1, 1), "mes"
    return pd.NaT, None


def pct(x, casas=1):
    """Proporção como texto com sinal: -0.132 -> "-13,2%"."""
    if x is None or pd.isna(x):
        return "NA"
    return f"{100 * x:+.{casas}f}%".replace(".", ",")


def reprojetar_geometria(geom, transformar_xy):
    """Reprojeta geometria Shapely com função vetorizada (substitui shapely.ops.transform)."""
    if geom is None:
        return None
    import shapely

    return shapely.transform(
        geom, lambda c: np.column_stack(transformar_xy(c[:, 0], c[:, 1])) if len(c) else c
    )
