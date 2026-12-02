"""Fontes externas, públicas, que dão contexto ao dado das ovitrampas.

| fonte                | o que traz                                         | licença / condição            |
|----------------------|----------------------------------------------------|-------------------------------|
| InfoDengue           | casos de dengue, chikungunya e zika por semana     | dados abertos (Fiocruz/FGV)   |
| Open-Meteo           | chuva e temperatura diárias (histórico e previsão) | CC BY 4.0, uso não comercial  |
| IBGE, Censo 2022     | população residente por bairro                     | dados públicos                |
| INMET, estação A301  | chuva e temperatura medidas no Recife (confere o Open-Meteo) | dados públicos; API pode pedir token |

Duas etapas separadas, para o resultado ser reproduzível:

    python -m pipeline.extracao.externas [--inicio 2024-01-01] [--neon]
        baixa as respostas BRUTAS e guarda em data/raw/externas/<fonte>/ (com SHA-256 em
        manifesto.csv) e, com --neon, também na tabela miravec_externas do Neon.

    python -m pipeline
        lê as respostas guardadas (do Neon, com --fonte neon; senão, da pasta), nunca da API.

Os leitores (ler_*) só recebem bytes: os testes usam respostas de exemplo, sem rede.
"""
import argparse
import datetime as dt
import hashlib
import io
import json
import os
import re
import sys
import urllib.request
import zipfile

import numpy as np
import pandas as pd

from ..config import CENTRO_RECIFE, DIR_EXTERNAS, ESTACAO_INMET, GEOCODIGO_RECIFE
from ..util import log, normalizar_texto

DOENCAS = ("dengue", "chikungunya", "zika")
URL_INFODENGUE = "https://info.dengue.mat.br/api/alertcity"
URL_OPENMETEO_HIST = "https://archive-api.open-meteo.com/v1/archive"
URL_OPENMETEO_PREV = "https://api.open-meteo.com/v1/forecast"
URL_IBGE_PASTA = ("https://ftp.ibge.gov.br/Censos/Censo_Demografico_2022/Agregados_por_Setores_Censitarios/"
                  "Agregados_por_Bairro_csv/")
URL_INMET = "https://apitempo.inmet.gov.br"
VARIAVEIS_DIA = "precipitation_sum,temperature_2m_mean,temperature_2m_max,temperature_2m_min"
LICENCAS = {
    "infodengue": "InfoDengue (Fiocruz/FGV), dados abertos; citar info.dengue.mat.br",
    "openmeteo": "Open-Meteo, CC BY 4.0 (dados ERA5/Copernicus); uso não comercial sem chave",
    "ibge": "IBGE, Censo Demográfico 2022, Agregados por bairro (dados públicos)",
    "inmet": "INMET, estação automática A301 Recife (dados públicos)",
}


# --- Download --------------------------------------------------------------------------------

def _get(url, timeout=90):
    req = urllib.request.Request(url, headers={"User-Agent": "MIRAVEC/1.0 (CESAR School, GEVACZ Recife)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _sem_token(url):
    return re.sub(r"/token/(.*)/[^/]+$", r"/token/\1/****", url)


def urls(inicio, fim):
    """Lista (fonte, arquivo, url) do que baixar entre as datas."""
    a0, a1 = inicio.year, fim.year
    lista = [("infodengue", f"infodengue_{d}.json",
              f"{URL_INFODENGUE}?geocode={GEOCODIGO_RECIFE}&disease={d}&format=json"
              f"&ew_start=1&ew_end=53&ey_start={a0}&ey_end={a1}") for d in DOENCAS]
    lat, lon = CENTRO_RECIFE
    fim_arquivo = min(fim, dt.date.today() - dt.timedelta(days=6))   # o histórico tem ~5 dias de atraso
    if inicio <= fim_arquivo:
        lista.append(("openmeteo", "openmeteo_historico.json",
                      f"{URL_OPENMETEO_HIST}?latitude={lat}&longitude={lon}&start_date={inicio}&end_date={fim_arquivo}"
                      f"&daily={VARIAVEIS_DIA}&timezone=America%2FRecife"))
    lista.append(("openmeteo", "openmeteo_previsao.json",
                  f"{URL_OPENMETEO_PREV}?latitude={lat}&longitude={lon}&daily={VARIAVEIS_DIA}"
                  f"&forecast_days=16&timezone=America%2FRecife"))
    token = os.environ.get("INMET_TOKEN", "")
    for ano in range(a0, a1 + 1):
        i, f = max(inicio, dt.date(ano, 1, 1)), min(fim, dt.date(ano, 12, 31))
        base = f"{URL_INMET}/token/estacao/{i}/{f}/{ESTACAO_INMET}/{token}" if token else \
            f"{URL_INMET}/estacao/{i}/{f}/{ESTACAO_INMET}"
        lista.append(("inmet", f"inmet_{ESTACAO_INMET}_{ano}.json", base))
    return lista


def url_ibge():
    """O nome do arquivo do IBGE tem a data da versão: pega o mais novo da pasta."""
    html = _get(URL_IBGE_PASTA).decode("latin-1")
    nomes = sorted(set(re.findall(r'href="(Agregados_por_bairros_basico_BR[^"]*\.zip)"', html)))
    if not nomes:
        raise RuntimeError("arquivo 'basico' não encontrado na pasta do IBGE")
    return URL_IBGE_PASTA + nomes[-1]


def baixar(inicio, fim, fontes=None, para_neon=False):
    """Baixa, guarda o bruto com SHA-256 e (opcional) grava no Neon. Uma falha não para as outras."""
    alvos = urls(inicio, fim)
    if not fontes or "ibge" in fontes:
        try:
            alvos.append(("ibge", "ibge_bairros_basico.zip", url_ibge()))
        except Exception as e:
            log(f"AVISO ibge: {e}")
    if fontes:
        alvos = [a for a in alvos if a[0] in fontes]
    regs = []
    for fonte, arquivo, url in alvos:
        try:
            conteudo = _get(url)
        except Exception as e:
            log(f"AVISO {fonte}: não baixou {arquivo} ({type(e).__name__}: {e})")
            continue
        destino = DIR_EXTERNAS / fonte / arquivo
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(conteudo)
        regs.append(dict(fonte=fonte, arquivo=f"{fonte}/{arquivo}", url=_sem_token(url),
                         baixado_em=pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
                         sha256=hashlib.sha256(conteudo).hexdigest(), bytes=len(conteudo), licenca=LICENCAS[fonte]))
        log(f"{fonte}: {arquivo} ({len(conteudo):,} bytes)".replace(",", "."))
    if not regs:
        raise SystemExit("Nenhuma fonte externa respondeu. Confira a internet e rode de novo.")
    novo = pd.DataFrame(regs)
    man = DIR_EXTERNAS / "manifesto.csv"
    if man.exists():
        antigo = pd.read_csv(man)
        novo = pd.concat([antigo[~antigo.arquivo.isin(novo.arquivo)], novo], ignore_index=True)
    novo.sort_values("arquivo").to_csv(man, index=False)
    if para_neon:
        gravar_neon(pd.DataFrame(regs))
    return pd.DataFrame(regs)


def gravar_neon(regs):
    from . import neon
    with neon.conectar() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS miravec_externas (
                         fonte text, arquivo text PRIMARY KEY, url text, baixado_em text, sha256 text,
                         bytes bigint, licenca text, conteudo bytea)""")
        with con.transaction():
            for r in regs.itertuples():
                con.execute("""INSERT INTO miravec_externas VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                               ON CONFLICT (arquivo) DO UPDATE SET url=EXCLUDED.url, baixado_em=EXCLUDED.baixado_em,
                               sha256=EXCLUDED.sha256, bytes=EXCLUDED.bytes, licenca=EXCLUDED.licenca,
                               conteudo=EXCLUDED.conteudo""",
                            (r.fonte, r.arquivo, r.url, r.baixado_em, r.sha256, r.bytes, r.licenca,
                             (DIR_EXTERNAS / r.arquivo).read_bytes()))
    log(f"Neon: {len(regs)} respostas gravadas em miravec_externas")


# --- Leitura do que foi guardado ---------------------------------------------------------------

def _guardados(fonte_dados):
    """(manifesto, {arquivo: bytes}) do Neon (com --fonte neon e a tabela existindo) ou da pasta."""
    if fonte_dados == "neon":
        from . import neon
        try:
            with neon.conectar() as con:
                if neon.existe(con, "miravec_externas"):
                    t = neon.consultar(con, "SELECT fonte, arquivo, url, baixado_em, sha256, bytes, licenca, conteudo "
                                            "FROM miravec_externas ORDER BY arquivo")
                    conteudo = {a: bytes(c) for a, c in zip(t.arquivo, t.conteudo)}
                    return t.drop(columns="conteudo"), conteudo, "neon:miravec_externas"
        except Exception as e:
            log(f"AVISO fontes externas: Neon indisponível ({e}); usando data/raw/externas")
    man = DIR_EXTERNAS / "manifesto.csv"
    arquivos = {str(p.relative_to(DIR_EXTERNAS)).replace("\\", "/"): p.read_bytes()
                for p in sorted(DIR_EXTERNAS.rglob("*")) if p.is_file() and p.name != "manifesto.csv"} \
        if DIR_EXTERNAS.exists() else {}
    m = pd.read_csv(man) if man.exists() else pd.DataFrame(columns=["fonte", "arquivo", "url", "baixado_em",
                                                                    "sha256", "bytes", "licenca"])
    # arquivo posto à mão (ex.: CSV anual do INMET baixado do portal) entra sem estar no manifesto
    for a, c in arquivos.items():
        if a not in set(m.arquivo):
            f = a.split("/")[0]
            m = pd.concat([m, pd.DataFrame([dict(fonte=f, arquivo=a, url="arquivo posto em data/raw/externas",
                                                  baixado_em=None, sha256=hashlib.sha256(c).hexdigest(),
                                                  bytes=len(c), licenca=LICENCAS.get(f))])], ignore_index=True)
    m = m[m.arquivo.isin(arquivos)]
    return m, arquivos, str(DIR_EXTERNAS)


def carregar(fonte_dados):
    """Tudo o que foi guardado, já lido em tabelas. Fonte ausente: a tabela fica vazia."""
    man, arquivos, onde = _guardados(fonte_dados)
    if not arquivos:
        log("AVISO fontes externas: nada guardado ainda. Rode: python -m pipeline.extracao.externas")
        return dict(fontes=man, digital=[])
    log(f"fontes externas de {onde}: {len(arquivos)} arquivo(s)")
    casos, clima, pop = [], [], pd.DataFrame()
    for a, c in arquivos.items():
        nome = a.split("/")[-1].lower()
        try:
            if nome.startswith("infodengue_"):
                casos.append(ler_infodengue(c, nome.removeprefix("infodengue_").split(".")[0]))
            elif nome == "openmeteo_historico.json":
                clima.append(ler_openmeteo(c, "historico"))
            elif nome == "openmeteo_previsao.json":
                clima.append(ler_openmeteo(c, "previsao"))
            elif nome.startswith("inmet") and nome.endswith(".json"):
                clima.append(ler_inmet_json(c))
            elif nome.startswith("inmet") and nome.endswith(".csv"):
                clima.append(ler_inmet_csv(c))
            elif nome.startswith("ibge") and nome.endswith(".zip"):
                pop = ler_ibge_bairros(c)
        except Exception as e:
            log(f"AVISO fontes externas: {a} não pôde ser lido ({type(e).__name__}: {e})")
    clima = pd.concat(clima, ignore_index=True) if clima else pd.DataFrame()
    if len(clima):
        # o mesmo dia pode vir de dois arquivos (previsão de hoje e histórico): fica o histórico
        clima = (clima.assign(_o=clima.tipo.map({"medido": 0, "historico": 1, "previsao": 2}))
                 .sort_values(["fonte", "data", "_o"]).drop_duplicates(["fonte", "data"]).drop(columns="_o")
                 .reset_index(drop=True))
    digital = [dict(arquivo=f"externa:{r.arquivo}", tipo="dado externo", bytes=int(r.bytes), sha256=r.sha256)
               for r in man.itertuples()]
    return dict(casos=pd.concat(casos, ignore_index=True) if casos else pd.DataFrame(), clima=clima,
                populacao=pop, fontes=man.reset_index(drop=True), digital=digital)


# --- Leitores (bytes -> tabela) ----------------------------------------------------------------

def _num(v):
    return pd.to_numeric(v, errors="coerce")


def ler_infodengue(conteudo, doenca):
    """Uma linha por semana epidemiológica. O JSON traz data_iniSE em milissegundos ou texto."""
    colunas = ["semana", "se", "doenca", "casos", "casos_est", "incidencia_100k", "nivel", "rt"]
    texto = conteudo.decode("utf-8").strip()
    if not texto:
        return pd.DataFrame(columns=colunas)
    t = pd.DataFrame(json.loads(texto)) if texto.startswith(("[", "{")) else pd.read_csv(io.StringIO(texto))
    if t.empty:
        return pd.DataFrame(columns=colunas)
    if isinstance(t, pd.DataFrame) and "data_iniSE" not in t and len(t.columns) == 1:
        t = pd.DataFrame(t.iloc[:, 0].tolist())
    d = t["data_iniSE"]
    semana = pd.to_datetime(d, unit="ms") if pd.api.types.is_numeric_dtype(d) else pd.to_datetime(d)
    col = lambda *n: next((t[c] for c in n if c in t), pd.Series(np.nan, index=t.index))
    out = pd.DataFrame(dict(semana=semana.dt.normalize(), se=_num(col("SE")).astype("Int64"), doenca=doenca,
                            casos=_num(col("casos")), casos_est=_num(col("casos_est")),
                            incidencia_100k=_num(col("p_inc100k")), nivel=_num(col("nivel")).astype("Int64"),
                            rt=_num(col("Rt"))))
    return out.sort_values("semana").drop_duplicates("semana", keep="last").reset_index(drop=True)


def ler_openmeteo(conteudo, tipo):
    j = json.loads(conteudo)
    d = j["daily"]
    tmax, tmin = _num(pd.Series(d.get("temperature_2m_max"))), _num(pd.Series(d.get("temperature_2m_min")))
    tmed = _num(pd.Series(d["temperature_2m_mean"])) if "temperature_2m_mean" in d else (tmax + tmin) / 2
    return pd.DataFrame(dict(data=pd.to_datetime(d["time"]), fonte="open-meteo", tipo=tipo,
                             chuva_mm=_num(pd.Series(d.get("precipitation_sum"))), temp_media=tmed,
                             temp_max=tmax, temp_min=tmin))


def _diario_inmet(h):
    """Horário (UTC) -> diário. Dia com menos de 20 horas de chuva medida fica sem total."""
    g = h.groupby("data")
    out = pd.DataFrame(dict(
        chuva_mm=g.chuva.sum(min_count=1).where(g.chuva.count() >= 20),
        temp_media=g.temp.mean(), temp_max=g.tmax.max(), temp_min=g.tmin.min())).reset_index()
    return out.assign(fonte=f"inmet {ESTACAO_INMET}", tipo="medido")[
        ["data", "fonte", "tipo", "chuva_mm", "temp_media", "temp_max", "temp_min"]]


def ler_inmet_json(conteudo):
    t = pd.DataFrame(json.loads(conteudo))
    if t.empty:
        return pd.DataFrame()
    h = pd.DataFrame(dict(data=pd.to_datetime(t.DT_MEDICAO), chuva=_num(t.get("CHUVA")),
                          temp=_num(t.get("TEM_INS")), tmax=_num(t.get("TEM_MAX")), tmin=_num(t.get("TEM_MIN"))))
    return _diario_inmet(h)


def ler_inmet_csv(conteudo):
    """CSV anual do portal do INMET (8 linhas de cabeçalho, ';', vírgula decimal, -9999 = falta)."""
    txt = conteudo.decode("latin-1")
    linhas = txt.splitlines()
    i = next(k for k, l in enumerate(linhas[:20])
             if normalizar_texto(l.split(";")[0]).startswith("DATA") and "HORA" in normalizar_texto(l))
    t = pd.read_csv(io.StringIO("\n".join(linhas[i:])), sep=";", decimal=",", na_values=["-9999", ""],
                    dtype=str)
    nomes = {c: normalizar_texto(c) for c in t.columns}
    achar = lambda *k: next(c for c, n in nomes.items() if all(x in n for x in k))
    c_data = next(c for c, n in nomes.items() if n.startswith("DATA"))
    num = lambda c: _num(t[c].str.replace(",", ".", regex=False))
    h = pd.DataFrame(dict(data=pd.to_datetime(t[c_data].str.replace("/", "-"), format="%Y-%m-%d"),
                          chuva=num(achar("PRECIPITA")), temp=num(achar("BULBO SECO")),
                          tmax=num(achar("MAXIMA NA HORA")), tmin=num(achar("MINIMA NA HORA"))))
    h.loc[h.chuva < 0, "chuva"] = np.nan
    return _diario_inmet(h)


def ler_ibge_bairros(conteudo):
    """População residente (V0001) por bairro do Recife, do arquivo 'basico' do Censo 2022."""
    with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
        nome = next(n for n in z.namelist() if n.lower().endswith((".csv", ".txt")))
        bruto = z.read(nome)
    for cod in ("utf-8-sig", "latin-1"):
        try:
            txt = bruto.decode(cod)
            break
        except UnicodeDecodeError:
            continue
    sep = ";" if txt[:2000].count(";") > txt[:2000].count(",") else ","
    t = pd.read_csv(io.StringIO(txt), sep=sep, dtype=str)
    col = {c.upper(): c for c in t.columns}
    mun = t[col["CD_MUN"]].astype(str).str.strip().str[:7]
    t = t[mun == str(GEOCODIGO_RECIFE)]
    area = col.get("AREA_KM2")
    return pd.DataFrame(dict(
        cd_bairro=t[col["CD_BAIRRO"]].astype(str).str.strip(),
        bairro=t[col["NM_BAIRRO"]].map(normalizar_texto),
        populacao=_num(t[col["V0001"]].str.replace(".", "", regex=False)).astype("Int64"),
        area_km2=_num(t[area].str.replace(",", ".", regex=False)) if area else np.nan,
    )).reset_index(drop=True)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python -m pipeline.extracao.externas",
                                description="Baixa as fontes externas e guarda as respostas brutas.")
    p.add_argument("--inicio", default="2024-01-01")
    p.add_argument("--fim", default=str(dt.date.today()))
    p.add_argument("--fontes", nargs="*", choices=["infodengue", "openmeteo", "ibge", "inmet"])
    p.add_argument("--neon", action="store_true", help="grava também no Neon (miravec_externas)")
    a = p.parse_args(argv)
    baixar(dt.date.fromisoformat(a.inicio), dt.date.fromisoformat(a.fim), a.fontes, a.neon)
    print("\nPronto. Agora: python -m pipeline --forcar")


if __name__ == "__main__":
    sys.exit(main())
