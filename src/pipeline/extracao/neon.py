"""Extração do Neon (Postgres na nuvem), a fonte oficial dos dados.

    planilhas -> ETL-GEVACZ (ou `python -m pipeline.extracao.neon carregar-ovitrampas`: monitoramento, cadastro)
    cadastro de EDL e shapefiles -> `python -m pipeline.extracao.neon carregar` (miravec_planilha_edl,
                                    miravec_planilha_edl_abas, miravec_shapefiles, miravec_cargas)
    tudo de uma vez (planilhas -> Neon) -> `python -m pipeline.extracao.neon carregar-tudo`
    APIs externas -> `python -m pipeline.extracao.externas --neon` (miravec_externas)

O Neon guarda o dado tipado, mas não limpo: as datas com o ano errado, os códigos com barra e as
linhas duplicadas continuam lá. A limpeza é a mesma das planilhas (tratamento.py).

A senha nunca fica no código: DATABASE_URL vem do ambiente ou de .env.local / .env.
"""
import hashlib
import json
import os
import re
import sys

import pandas as pd

from ..config import DIR_BRUTOS, DS_ROMANO, RAIZ
from ..util import como_data, log, normalizar_id_ovt
from .planilhas import Camada, celula

TABELAS_ETL = ("monitoramento", "cadastro")
TABELAS_CADASTROS = ("miravec_planilha_edl", "miravec_planilha_edl_abas", "miravec_shapefiles")


def url_do_banco():
    """DATABASE_URL_UNPOOLED (conexão direta, a indicada para um job em lote) ou DATABASE_URL."""
    def valor(nome):
        if os.environ.get(nome):
            return os.environ[nome]
        for arq in (RAIZ / ".env.local", RAIZ / ".env"):
            if arq.exists():
                for linha in arq.read_text(encoding="utf-8").splitlines():
                    m = re.match(rf"^\s*(?:export\s+)?{nome}\s*=\s*(.*)$", linha)
                    if m:
                        return m[1].strip().strip("\"'")
        return ""
    url = valor("DATABASE_URL_UNPOOLED") or valor("DATABASE_URL")
    # o ETL usa o prefixo do SQLAlchemy; o libpq só entende postgresql://
    return re.sub(r"^postgres(ql)?(\+[a-z0-9]+)?://", "postgresql://", url)


def url_sem_senha(url):
    return re.sub(r"://([^:/@]+):[^@]*@", r"://\1:****@", url)


def conectar(url=None):
    import psycopg
    url = url or url_do_banco()
    if not url:
        raise RuntimeError("DATABASE_URL não encontrada (nem no ambiente, nem em .env.local ou .env). "
                           "Use --fonte planilhas para rodar sem o banco.")
    try:
        return psycopg.connect(url, connect_timeout=20)
    except Exception as e:  # a mensagem do psycopg não traz a senha
        raise RuntimeError(f"Não foi possível conectar ao Neon ({url_sem_senha(url)}): {e}") from None


def existe(con, tabela):
    return con.execute("SELECT to_regclass(%s) IS NOT NULL", (tabela,)).fetchone()[0]


def consultar(con, sql):
    cur = con.execute(sql)
    return pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])


def hash_tabela(df):
    """SHA-256 de uma tabela extraída: entra na impressão digital da execução."""
    return hashlib.sha256(df.to_csv(index=False).encode()).hexdigest()


def _squish_upper(v):
    if pd.isna(v):
        return None
    return " ".join(str(v).split()).upper() or None


def _ds_romano(d):
    if pd.isna(d):
        return None
    indice = int(d) - 1
    return DS_ROMANO[indice] if 0 <= indice < len(DS_ROMANO) else None


def extrair(url=None):
    """Leituras, georreferenciamento, cadastro de EDL e shapefiles, tudo do banco."""
    url = url or url_do_banco()
    with conectar(url) as con:
        log("lendo do Neon: ", url_sem_senha(url))
        faltam = [t for t in TABELAS_ETL if not existe(con, t)]
        if faltam:
            raise RuntimeError(
                f"O banco não tem {', '.join(faltam)}. "
                "Rode `python -m pipeline.extracao.neon carregar-tudo` (com as planilhas) ou o ETL antes."
            )
        m = consultar(con, """
            SELECT arquivo, aba, linha, ano, ciclo, distrito, bairro, bairro_area, id_ovt,
                   numero_ovos, observacao, data_campo, data_leitura, data_digitacao, data_envio_ds
            FROM monitoramento""")
        colunas = {r[0] for r in con.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'cadastro'")}
        # se o ETL guardar o texto original da coordenada, ele é usado: o conversor daqui
        # recupera formatos que o cast do ETL perde
        extra = [c for c in ("latitude_texto", "longitude_texto") if c in colunas]
        cad = consultar(con, "SELECT id_ovt, latitude, longitude" +
                        "".join(", " + c for c in extra) + " FROM cadastro")
        mil = lambda n: f"{n:,}".replace(",", ".")
        log(f"Neon: {mil(len(m))} leituras em monitoramento, {mil(len(cad))} armadilhas em cadastro")
        cadastros = extrair_cadastros(con)
    if cadastros is None:
        raise RuntimeError("O Neon tem as leituras do ETL, mas não o cadastro de EDL e os shapefiles. "
                           "Rode uma vez: python -m pipeline.extracao.neon carregar")

    base = pd.DataFrame(dict(
        ano=pd.to_numeric(m.ano).astype("Int64"), ciclo=pd.to_numeric(m.ciclo).astype("Int64"),
        ds=[_ds_romano(d) for d in m.distrito],
        bairro=[_squish_upper(v) for v in m.bairro],
        bairro_area=[_squish_upper(v) for v in m.bairro_area],
        id_ovt_cru=[" ".join(str(v).split()) if pd.notna(v) else None for v in m.id_ovt],
        id_ovt=[normalizar_id_ovt(re.sub(r"[/-]", "", str(v))) if pd.notna(v) else None for v in m.id_ovt],
        n_ovos=pd.to_numeric(m.numero_ovos, errors="coerce").astype(float),
        obs=[_squish_upper(v) for v in m.observacao],
        dt_coleta=[como_data(v) for v in m.data_campo], dt_leitura=[como_data(v) for v in m.data_leitura],
        dt_dig=[como_data(v) for v in m.data_digitacao], dt_envio_ds=[como_data(v) for v in m.data_envio_ds],
        fonte=[f"neon:monitoramento [{a} | {b} | linha {c}]" for a, b, c in zip(m.arquivo, m.aba, m.linha)],
        aba=[_squish_upper(v) for v in m.aba],
    ))
    base = base[base.id_ovt.notna() & (base.id_ovt != "")]
    atual = base[base.ano >= 2026].drop(columns="aba")
    # 2024-2025: o ETL guarda também as células vazias de cada ciclo; fica só o que tem contagem,
    # observação ou data. O ETL deixa bairro vazio em 4 abas (5.986 leituras): vale o nome da aba,
    # como na leitura das planilhas.
    hist = base[(base.ano < 2026) & (base.n_ovos.notna() | base.obs.notna() | base.dt_coleta.notna())].copy()
    hist["bairro_area"] = hist.bairro_area.fillna(hist.aba)
    hist["bairro"] = hist.bairro.fillna(hist.bairro_area)
    hist = hist.drop(columns="aba")

    lat = cad["latitude_texto"] if "latitude_texto" in cad else cad.latitude.map(celula)
    lon = cad["longitude_texto"] if "longitude_texto" in cad else cad.longitude.map(celula)
    geo = pd.DataFrame(dict(id_ovt_cru=cad.id_ovt.astype(str), lat_texto=lat, lon_texto=lon))

    digital = [dict(arquivo="neon:monitoramento", tipo="dado (Neon)", bytes=int(m.memory_usage(deep=True).sum()),
                    sha256=hash_tabela(m)),
               dict(arquivo="neon:cadastro", tipo="dado (Neon)", bytes=int(cad.memory_usage(deep=True).sum()),
                    sha256=hash_tabela(cad))] + cadastros.pop("digital")
    return dict(leituras_2026=atual.reset_index(drop=True), leituras_hist=hist.reset_index(drop=True),
                geo=geo, **cadastros, digital=digital,
                origem=dict(fonte="neon", servidor=url_sem_senha(url),
                            extraido_em=pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
                            monitoramento=len(m), cadastro=len(cad), coordenada_texto=len(extra) == 2))


# --- Cadastros brutos (EDL e shapefiles) ----------------------------------------------------------

def abas_para_celulas(abas, arquivo=None):
    """Abas do cadastro em formato longo (uma linha por célula preenchida) e o tamanho de cada aba."""
    cel, dims = [], []
    for aba, linhas in abas.items():
        ncol = max((len(r) for r in linhas), default=0)
        for i, r in enumerate(linhas, 1):
            for j, v in enumerate(r, 1):
                if v is not None:
                    cel.append((aba, i, j, v))
        dims.append((aba, len(linhas), ncol, arquivo))
    return (pd.DataFrame(cel, columns=["aba", "linha", "coluna", "valor"]),
            pd.DataFrame(dims, columns=["aba", "n_linhas", "n_colunas", "arquivo"]))


def celulas_para_abas(cel, dims):
    abas = {}
    for d in dims.itertuples():
        m = [[None] * int(d.n_colunas) for _ in range(int(d.n_linhas))]
        for c in cel[cel.aba == d.aba].itertuples():
            m[int(c.linha) - 1][int(c.coluna) - 1] = c.valor
        abas[d.aba] = m
    return abas


def camadas_para_tabela(camadas, grupo):
    import shapely
    regs = []
    for cam in camadas:
        for k, (a, g) in enumerate(zip(cam.atributos, cam.geometrias)):
            regs.append((grupo, cam.arquivo, k, json.dumps(a, ensure_ascii=False, default=str),
                         shapely.to_wkt(g, rounding_precision=-1), cam.crs))
    return pd.DataFrame(regs, columns=["grupo", "arquivo", "ordem", "atributos", "wkt", "crs"])


def tabela_para_camadas(tab):
    import shapely
    camadas = []
    tab = tab.sort_values(["arquivo", "ordem"], key=lambda s: s.map(lambda v: str(v).encode())
                          if s.name == "arquivo" else s)
    for arq, t in tab.groupby("arquivo", sort=False):
        camadas.append(Camada(arquivo=arq, crs=t.crs.iloc[0],
                              atributos=[json.loads(a) for a in t.atributos],
                              geometrias=list(shapely.from_wkt(t.wkt.tolist()))))
    return camadas


def extrair_cadastros(con):
    """Cadastro de EDL e shapefiles gravados pelo carregador. None se ele ainda não rodou."""
    if not all(existe(con, t) for t in TABELAS_CADASTROS):
        return None
    cel = consultar(con, "SELECT aba, linha, coluna, valor FROM miravec_planilha_edl")
    dims = consultar(con, "SELECT aba, n_linhas, n_colunas, arquivo FROM miravec_planilha_edl_abas ORDER BY aba")
    shp = consultar(con, "SELECT grupo, arquivo, ordem, atributos, wkt, crs FROM miravec_shapefiles")
    log(f"Neon: cadastro de EDL ({len(dims)} abas, {len(cel)} células) e {len(shp)} feições de shapefile")
    return dict(
        edl_abas=celulas_para_abas(cel, dims),
        camadas_edl=tabela_para_camadas(shp[shp.grupo == "edl"]),
        camadas_bairros=tabela_para_camadas(shp[shp.grupo == "bairros"]),
        digital=[dict(arquivo="neon:miravec_planilha_edl", tipo="dado (Neon)", bytes=int(cel.memory_usage(deep=True).sum()),
                      sha256=hash_tabela(cel.sort_values(["aba", "linha", "coluna"]))),
                 dict(arquivo="neon:miravec_shapefiles", tipo="dado (Neon)", bytes=int(shp.memory_usage(deep=True).sum()),
                      sha256=hash_tabela(shp.sort_values(["grupo", "arquivo", "ordem"])))],
    )


def gravar_tabela(con, nome, df, substituir=True):
    """Grava um DataFrame no Postgres (todas as colunas como texto ou número), via COPY."""
    tipos = {c: ("bigint" if pd.api.types.is_integer_dtype(df[c]) else
                 "double precision" if pd.api.types.is_float_dtype(df[c]) else "text") for c in df}
    if substituir:
        con.execute(f'DROP TABLE IF EXISTS "{nome}"')
    con.execute(f'CREATE TABLE IF NOT EXISTS "{nome}" (' +
                ", ".join(f'"{c}" {t}' for c, t in tipos.items()) + ")")
    with con.cursor().copy(f'COPY "{nome}" ({", ".join(chr(34) + c + chr(34) for c in df)}) FROM STDIN') as cp:
        for r in df.itertuples(index=False):
            cp.write_row([None if pd.isna(v) else v for v in r])


def carregar_cadastros():
    """Leva para o Neon o que o ETL-GEVACZ não carrega: cadastro de EDL e shapefiles, BRUTOS."""
    from . import planilhas
    abas = planilhas.ler_abas_edl()
    cam_edl = planilhas.ler_camadas(r"^ESTA.*DISSEMINADORAS")
    cam_bairros = planilhas.ler_camadas(r"^BASE Distritos", r"^DS[IVX]+\.shp$")
    if not cam_edl or not cam_bairros:
        raise SystemExit("Faltam as pastas de shapefile em data/raw (ESTAÇÕES DISSEMINADORAS e BASE Distritos).")
    arq_edl = planilhas.localizar(r"TOTAL.*EDL.*POR.*DS.*\.xlsx$")
    cel, dims = abas_para_celulas(abas, arq_edl.name)
    shp = pd.concat([camadas_para_tabela(cam_edl, "edl"), camadas_para_tabela(cam_bairros, "bairros")])
    # ida e volta antes de gravar: o que for lido do banco tem de ser igual ao lido do arquivo
    volta = celulas_para_abas(cel, dims)
    assert all([r + [None] * (len(volta[a][0]) - len(r)) for r in abas[a]] == volta[a] for a in abas)

    arquivos = [arq_edl] + [p for pasta in (planilhas.localizar_pasta(r"^ESTA.*DISSEMINADORAS"),
                                            planilhas.localizar_pasta(r"^BASE Distritos"))
                            for p in sorted(pasta.rglob("*")) if p.is_file()]
    cargas = pd.DataFrame(dict(
        carregado_em=pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
        arquivo=[str(p.relative_to(DIR_BRUTOS)) for p in arquivos],
        sha256=[hashlib.sha256(p.read_bytes()).hexdigest() for p in arquivos],
        bytes=[p.stat().st_size for p in arquivos]))
    with conectar() as con:
        log("gravando no Neon: ", url_sem_senha(url_do_banco()))
        with con.transaction():
            gravar_tabela(con, "miravec_planilha_edl", cel)
            gravar_tabela(con, "miravec_planilha_edl_abas", dims)
            gravar_tabela(con, "miravec_shapefiles", shp)
            gravar_tabela(con, "miravec_cargas", cargas, substituir=False)
    print(f"\nGravado no Neon:\n  miravec_planilha_edl  {len(cel)} células de {len(dims)} abas\n"
          f"  miravec_shapefiles    {(shp.grupo == 'edl').sum()} pontos de EDL e {(shp.grupo == 'bairros').sum()} bairros\n"
          f"  miravec_cargas        {len(cargas)} arquivos com SHA-256\n\nAgora: python -m pipeline --fonte neon")


def _ds_para_numero(v):
    if pd.isna(v):
        return None
    s = re.sub(r"^(DS[\s-]*)", "", str(v).strip().upper())
    if s in DS_ROMANO:
        return DS_ROMANO.index(s) + 1
    if s.isdigit() and 1 <= int(s) <= len(DS_ROMANO):
        return int(s)
    return None


def _data_iso(v):
    if pd.isna(v):
        return None
    d = como_data(v)
    return d.strftime("%Y-%m-%d") if pd.notna(d) else None


def planilhas_para_monitoramento(leituras_2026: pd.DataFrame, leituras_hist: pd.DataFrame) -> pd.DataFrame:
    """Converte as leituras das planilhas para o esquema da tabela `monitoramento` no Neon."""
    colunas = [
        "arquivo", "aba", "linha", "ano", "ciclo", "distrito", "bairro", "bairro_area",
        "id_ovt", "numero_ovos", "observacao", "data_campo", "data_leitura", "data_digitacao", "data_envio_ds",
    ]
    partes = [df for df in (leituras_2026, leituras_hist) if df is not None and len(df)]
    if not partes:
        return pd.DataFrame(columns=colunas)
    junto = pd.concat(partes, ignore_index=True)

    fonte = junto.get("fonte", pd.Series([""] * len(junto)))
    aba = junto["bairro_area"].where(junto["bairro_area"].notna(), junto["bairro"])
    out = pd.DataFrame({
        "arquivo": fonte.map(lambda v: None if pd.isna(v) else str(v)),
        "aba": aba.map(lambda v: None if pd.isna(v) else str(v)),
        "linha": pd.Series(range(1, len(junto) + 1), dtype="Int64"),
        "ano": pd.to_numeric(junto["ano"], errors="coerce").astype("Int64"),
        "ciclo": pd.to_numeric(junto["ciclo"], errors="coerce").astype("Int64"),
        "distrito": pd.Series([_ds_para_numero(v) for v in junto["ds"]], dtype="Int64"),
        "bairro": junto["bairro"].map(lambda v: None if pd.isna(v) else str(v)),
        "bairro_area": junto["bairro_area"].map(lambda v: None if pd.isna(v) else str(v)),
        "id_ovt": junto["id_ovt_cru"].map(lambda v: None if pd.isna(v) else str(v)),
        "numero_ovos": pd.to_numeric(junto["n_ovos"], errors="coerce").astype("float64"),
        "observacao": junto["obs"].map(lambda v: None if pd.isna(v) else str(v)),
        "data_campo": [ _data_iso(v) for v in junto["dt_coleta"] ],
        "data_leitura": [ _data_iso(v) for v in junto["dt_leitura"] ],
        "data_digitacao": [ _data_iso(v) for v in junto["dt_dig"] ],
        "data_envio_ds": [ _data_iso(v) for v in junto["dt_envio_ds"] ],
    })
    return out


def planilhas_para_cadastro(geo: pd.DataFrame) -> pd.DataFrame:
    """Converte o georreferenciamento das planilhas para o esquema da tabela `cadastro` no Neon."""
    colunas = ["id_ovt", "latitude", "longitude", "latitude_texto", "longitude_texto"]
    if geo is None or geo.empty:
        return pd.DataFrame(columns=colunas)
    lat_txt = geo["lat_texto"].map(lambda v: None if pd.isna(v) else str(v))
    lon_txt = geo["lon_texto"].map(lambda v: None if pd.isna(v) else str(v))
    return pd.DataFrame({
        "id_ovt": geo["id_ovt_cru"].map(lambda v: None if pd.isna(v) else str(v)),
        "latitude": pd.to_numeric(lat_txt, errors="coerce").astype("float64"),
        "longitude": pd.to_numeric(lon_txt, errors="coerce").astype("float64"),
        "latitude_texto": lat_txt,
        "longitude_texto": lon_txt,
    })


def carregar_ovitrampas():
    """Grava no Neon as tabelas `monitoramento` e `cadastro` a partir das planilhas de data/raw/."""
    from . import planilhas

    leituras_2026 = planilhas.ler_leituras_2026()
    leituras_hist = planilhas.ler_leituras_historicas()
    geo = planilhas.ler_georreferencia()
    mon = planilhas_para_monitoramento(leituras_2026, leituras_hist)
    cad = planilhas_para_cadastro(geo)

    arquivos = [
        planilhas.localizar(r"PLANILHA.*GERAL.*OVT.*\.xlsx$"),
        planilhas.localizar(r"GEORREFERENCIAMENTO.*OVT.*\.xlsx$"),
        *sorted(
            p for p in DIR_BRUTOS.rglob("*.xls")
            if re.fullmatch(r"Planilha OVT DS-[IVX]+\.xls", p.name, re.I)
            and re.fullmatch(r"OVITRAMPAS \d{4}", p.parent.name)
        ),
    ]
    cargas = pd.DataFrame(dict(
        carregado_em=pd.Timestamp.now().strftime("%Y-%m-%d %H:%M:%S"),
        arquivo=[str(p.relative_to(DIR_BRUTOS)) for p in arquivos],
        sha256=[hashlib.sha256(p.read_bytes()).hexdigest() for p in arquivos],
        bytes=[p.stat().st_size for p in arquivos],
    ))
    with conectar() as con:
        log("gravando ovitrampas no Neon: ", url_sem_senha(url_do_banco()))
        with con.transaction():
            gravar_tabela(con, "monitoramento", mon)
            gravar_tabela(con, "cadastro", cad)
            gravar_tabela(con, "miravec_cargas", cargas, substituir=False)
    print(f"\nGravado no Neon:\n  monitoramento  {len(mon)} leituras\n"
          f"  cadastro       {len(cad)} armadilhas\n"
          f"  miravec_cargas {len(cargas)} arquivos com SHA-256")


def carregar_tudo():
    """Carrega ovitrampas (monitoramento + cadastro), cadastro de EDL e shapefiles no Neon."""
    carregar_ovitrampas()
    carregar_cadastros()


def testar():
    """Confere a ligação e o que o banco tem, sem mostrar a senha."""
    with conectar() as con:
        print("Conectado a", url_sem_senha(url_do_banco()))
        for t in TABELAS_ETL + TABELAS_CADASTROS + ("miravec_cargas", "miravec_externas"):
            n = con.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] if existe(con, t) else None
            print(f"  {t:28s} {'não existe' if n is None else f'{n:,} linhas'.replace(',', '.')}")
        if existe(con, "cadastro"):
            tem = con.execute("SELECT count(*) FROM information_schema.columns WHERE table_name = 'cadastro' "
                              "AND column_name IN ('latitude_texto', 'longitude_texto')").fetchone()[0] == 2
            print("  cadastro com latitude_texto e longitude_texto (coordenadas completas)" if tem else
                  "  cadastro SEM latitude_texto: use src/etl/transform.py (PySpark com latitude_texto/longitude_texto)")


if __name__ == "__main__":
    acao = sys.argv[1] if len(sys.argv) > 1 else "testar"
    acoes = {
        "carregar": carregar_cadastros,
        "carregar-ovitrampas": carregar_ovitrampas,
        "carregar-tudo": carregar_tudo,
        "testar": testar,
    }
    if acao not in acoes:
        raise SystemExit(f"Ação desconhecida: {acao}. Use: {', '.join(acoes)}")
    acoes[acao]()
