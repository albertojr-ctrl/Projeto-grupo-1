"""Onde há muito ovo e nenhuma EDL por perto?

    ponto quente = armadilha no quartil mais alto do IDO nos últimos 90 dias de coleta
    prioridade   = ponto quente fora do raio de toda EDL e sem EDL oculta no bairro

Também: o ranking de bairros "onde instalar primeiro", a persistência dos pontos quentes de
um ano para o outro, a grade do mapa de calor e as camadas GeoJSON da página do mapa.
"""
import json

import numpy as np
import pandas as pd

from ..config import (DIR_MAPA, DIR_SAIDA, DS_ROMANO, EPSG_UTM, JANELA_MAPA_DIAS, MIN_ARMADILHAS_CELULA,
                      QUANTIL_QUENTE, RAIO_PADRAO_M, TAMANHO_CELULA_M, TEMPLATE_MAPA,
                      TOLERANCIA_LIMITE_M)
from ..util import reprojetar_geometria
from .indices import calcular_indices


def armadilhas_no_periodo(tidy, cobertura, raio_m=RAIO_PADRAO_M, excluir=(), fim=None):
    """Índices de cada armadilha na janela, com cobertura, ponto quente e prioridade."""
    fim = fim if fim is not None else tidy.dt_coleta.max()
    ini = fim - pd.Timedelta(days=JANELA_MAPA_DIAS - 1)
    j = tidy[tidy.dt_coleta.notna() & (tidy.dt_coleta >= ini) & (tidy.dt_coleta <= fim)]
    por = calcular_indices(j, ["id_ovt"])
    arm = cobertura[~cobertura.id_ovt.isin(set(excluir))].merge(por, on="id_ovt", how="inner")
    corte = float(np.nanquantile(arm.ido, QUANTIL_QUENTE)) if arm.ido.notna().any() else float("nan")
    arm["quente"] = arm.ido.notna() & (arm.ido >= corte)
    arm["prioridade"] = arm.quente & (arm.dist_edl_m > raio_m) & ~arm.edl_oculta_no_bairro
    arm.attrs.update(janela=(ini, fim), corte=corte)
    return arm


def prioridade_bairros(arm, raio_m=RAIO_PADRAO_M):
    """Bairros em ordem de pontos quentes descobertos; empate, maior IDO."""
    g = arm.groupby("bairro", sort=True).agg(
        ds=("ds", "first"), armadilhas=("id_ovt", "size"),
        cobertas=("dist_edl_m", lambda d: int((d <= raio_m).sum())),
        pontos_quentes_descobertos=("prioridade", "sum"), ovos=("ovos", "sum"),
        positivas=("positivas", "sum"), edl_oculta_no_bairro=("edl_oculta_no_bairro", "any")).reset_index()
    g["edl_oculta_no_bairro"] = g.edl_oculta_no_bairro.astype(bool)
    g["pontos_quentes_descobertos"] = g.pontos_quentes_descobertos.astype(int)
    g["ido"] = (g.ovos / g.positivas.where(g.positivas > 0)).round(1)
    g["pct_coberta"] = (100 * g.cobertas / g.armadilhas).round(0)
    g = g.sort_values(["pontos_quentes_descobertos", "ido"], ascending=False, kind="stable",
                      na_position="last").reset_index(drop=True)
    g.insert(0, "posicao", range(1, len(g) + 1))
    return g


def persistencia(tidy, cobertura, excluir=(), raio_m=RAIO_PADRAO_M):
    """O ponto quente de hoje já era quente um ano antes? Se sim, o ranking aponta lugar estrutural."""
    fim = tidy.dt_coleta.max()
    agora = armadilhas_no_periodo(tidy, cobertura, raio_m, excluir, fim)
    antes = armadilhas_no_periodo(tidy, cobertura, raio_m, excluir, fim - pd.Timedelta(days=365))
    par = agora[["id_ovt", "bairro", "ido", "quente"]].merge(
        antes[["id_ovt", "ido", "quente"]].rename(columns={"ido": "ido_antes", "quente": "quente_antes"}),
        on="id_ovt")
    par = par[par.ido.notna() & par.ido_antes.notna()]
    top_agora = list(prioridade_bairros(agora, raio_m).bairro[:10])
    top_antes = set(prioridade_bairros(antes, raio_m).bairro[:10])
    repetidos = [b for b in top_agora if b in top_antes]
    fmt = lambda j: f"{j[0]:%Y-%m-%d} a {j[1]:%Y-%m-%d}"
    quentes_agora = int(par.quente.sum())
    pct_ja_eram = round(100 * par.quente_antes[par.quente].mean()) if quentes_agora else np.nan
    corr = round(par.ido.corr(par.ido_antes, method="spearman"), 2) if len(par) >= 2 else np.nan
    return pd.DataFrame([dict(
        janela_atual=fmt(agora.attrs["janela"]), janela_ano_anterior=fmt(antes.attrs["janela"]),
        armadilhas_nas_duas=len(par), quentes_agora=quentes_agora,
        quentes_agora_que_ja_eram=int((par.quente & par.quente_antes).sum()),
        pct_ja_eram_quentes=pct_ja_eram,
        pct_esperado_ao_acaso=25,  # um quartil
        correlacao_spearman_ido=corr,
        bairros_top10_nos_dois_anos=len(repetidos), bairros_top10_repetidos="; ".join(repetidos))])


# --- Geometria -------------------------------------------------------------------------------------

def _para_utm():
    from pyproj import Transformer
    return Transformer.from_crs("EPSG:4326", f"EPSG:{EPSG_UTM}", always_xy=True)


def fora_do_recife(cobertura, bairros):
    """Armadilhas a mais de 100 m do limite do município (há pontos no mar, ao sul)."""
    import shapely
    t = _para_utm().transform
    limite = shapely.unary_union([shapely.make_valid(reprojetar_geometria(b["geometry"], t)) for b in bairros])
    x, y = _para_utm().transform(cobertura.lon.to_numpy(), cobertura.lat.to_numpy())
    dist = shapely.distance(shapely.points(x, y), limite)
    return cobertura[dist > TOLERANCIA_LIMITE_M][["id_ovt", "ds", "bairro", "lat", "lon"]].reset_index(drop=True)


def grade_calor(arm, tamanho_m=TAMANHO_CELULA_M):
    """Mapa de calor em grade quadrada de 500 m (UTM): IDO das armadilhas de cada célula.

    Cada célula traz o número de armadilhas; com menos de 3 ela não é pintada como quente, porque
    uma armadilha sozinha não descreve uma área. Grade fixa: as células não mudam de um período
    para o outro, então dá para comparar meses.
    """
    from pyproj import Transformer
    x, y = _para_utm().transform(arm.lon.to_numpy(), arm.lat.to_numpy())
    a = arm.assign(cx=(np.floor(x / tamanho_m)).astype(int), cy=(np.floor(y / tamanho_m)).astype(int))
    g = a.groupby(["cx", "cy"]).agg(armadilhas=("id_ovt", "size"), ovos=("ovos", "sum"),
                                    positivas=("positivas", "sum"), examinadas=("examinadas", "sum"),
                                    quentes=("quente", "sum"), prioridade=("prioridade", "sum"),
                                    ds=("ds", lambda v: v.mode().iloc[0]),          # o mais frequente: serve
                                    bairro=("bairro", lambda v: v.mode().iloc[0]),  # para o recorte do app
                                    ).reset_index()
    g["ido"] = (g.ovos / g.positivas.where(g.positivas > 0)).round(1)
    g["ipo"] = (100 * g.positivas / g.examinadas.where(g.examinadas > 0)).round(1)
    g["valida"] = g.armadilhas >= MIN_ARMADILHAS_CELULA
    para_grau = Transformer.from_crs(f"EPSG:{EPSG_UTM}", "EPSG:4326", always_xy=True)
    lon0, lat0 = para_grau.transform((g.cx * tamanho_m).to_numpy(), (g.cy * tamanho_m).to_numpy())
    lon1, lat1 = para_grau.transform(((g.cx + 1) * tamanho_m).to_numpy(), ((g.cy + 1) * tamanho_m).to_numpy())
    g["lat_min"], g["lon_min"], g["lat_max"], g["lon_max"] = (np.round(lat0, 6), np.round(lon0, 6),
                                                              np.round(lat1, 6), np.round(lon1, 6))
    g.insert(0, "celula", [f"{a}_{b}" for a, b in zip(g.cx, g.cy)])
    return g.drop(columns=["cx", "cy"])


# --- Saídas: GeoJSON e página do mapa --------------------------------------------------------

def _arredondar(coords, casas):
    if isinstance(coords, (list, tuple)) and coords and isinstance(coords[0], (int, float)):
        return [round(c, casas) for c in coords]
    return [_arredondar(c, casas) for c in coords]


def _valor_json(v):
    if v is None or v is pd.NaT or (isinstance(v, (float, np.floating)) and not np.isfinite(v)):
        return None
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return None if np.isnan(v) else float(v)
    if isinstance(v, np.bool_):
        return bool(v)
    return v


def geojson_pontos(df, casas=6):
    feats = [dict(type="Feature", properties={k: _valor_json(v) for k, v in r.items()},
                  geometry=dict(type="Point", coordinates=[round(r["lon"], casas), round(r["lat"], casas)]))
             for r in df.to_dict("records")]
    return dict(type="FeatureCollection", features=feats)


def geojson_bairros(bairros, casas=5):
    from shapely.geometry import mapping
    feats = []
    for b in bairros:
        geo = mapping(b["geometry"])
        feats.append(dict(type="Feature", properties=dict(bairro=b["bairro"], ds=b["ds"]),
                          geometry=dict(type=geo["type"], coordinates=_arredondar(geo["coordinates"], casas))))
    return dict(type="FeatureCollection", name="bairros", features=feats)


def _js(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")


def gravar_arquivos_mapa(m):
    """Grava no disco os CSVs, GeoJSONs e HTML gerados por gerar_mapa."""
    DIR_SAIDA.mkdir(parents=True, exist_ok=True)
    DIR_MAPA.mkdir(parents=True, exist_ok=True)
    m["fora"].to_csv(DIR_SAIDA / "pendencias_ovt_fora_do_recife.csv", index=False)
    for nome, obj in m["arquivos_geojson"].items():
        (DIR_MAPA / f"{nome}.geojson").write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
    m["ranking"].to_csv(DIR_MAPA / "prioridade_bairros.csv", index=False)
    m["pagina"].write_text(m["html_mapa"], encoding="utf-8")


def gerar_mapa(tidy, cobertura, edl, bairros, raio_m=RAIO_PADRAO_M, gravar=True):
    """Calcula e opcionalmente grava as camadas e a página do mapa."""
    ativa = edl[edl.status == "ativa"]
    com_coord = ativa[ativa.lat.notna()]
    fora = fora_do_recife(cobertura, bairros)
    arm = armadilhas_no_periodo(tidy, cobertura, raio_m, excluir=fora.id_ovt)
    ini, fim = arm.attrs["janela"]

    g_bairros = geojson_bairros(bairros)
    arquivos_geojson = {"bairros": g_bairros, "edl": geojson_pontos(com_coord), "ovt": geojson_pontos(arm)}
    ranking = prioridade_bairros(arm, raio_m)

    na_janela = tidy.dt_coleta.notna() & (tidy.dt_coleta >= ini) & (tidy.dt_coleta <= fim)
    meta = dict(
        raio_m=raio_m, janela=[f"{ini:%Y-%m-%d}", f"{fim:%Y-%m-%d}"],
        corte_ido_quente=round(arm.attrs["corte"], 1), ovitrampas=len(arm),
        ovt_sem_coord=int(tidy.id_ovt[tidy.lat.isna() & na_janela].nunique()),
        ovt_fora_do_recife=len(fora), edl_locais=len(com_coord), edl_sem_coord=int(ativa.lat.isna().sum()),
        pct_ovt_coberta=round(100 * (arm.dist_edl_m <= raio_m).mean(), 1),
        pontos_prioridade=int(arm.prioridade.sum()))
    r1 = lambda v: None if pd.isna(v) else round(float(v), 1)
    linhas_ovt = [[r.lat, r.lon, r.id_ovt, DS_ROMANO.index(r.ds) + 1, r.bairro, r1(r.ido), r1(r.ipo),
                   int(r.examinadas), int(r.positivas), float(r.ovos), bool(r.edl_oculta_no_bairro)]
                  for r in arm.itertuples()]
    linhas_edl = [[r.lat, r.lon, r.id_edl, DS_ROMANO.index(r.ds) + 1] +
                  [_valor_json(v) for v in (r.categoria, r.nome_pe, r.logradouro, r.bairro)] +
                  [float(r.qt_edl), _valor_json(r.data_instalacao), _valor_json(r.data_precisao)]
                  for r in com_coord.itertuples()]
    corpo = (f'"meta":{_js(meta)},"bairros":{_js(g_bairros)},"ovt":{_js(linhas_ovt)},"edl":{_js(linhas_edl)}')
    modelo = TEMPLATE_MAPA.read_text(encoding="utf-8")
    pagina = DIR_MAPA / "mapa_cobertura.html"
    html_mapa = modelo.replace("/*DATA*/null", "{" + corpo + "}", 1)
    resultado = dict(
        meta=meta, ranking=ranking, armadilhas=arm, fora=fora, json=corpo,
        pagina=pagina, arquivos_geojson=arquivos_geojson, html_mapa=html_mapa,
    )
    if gravar:
        gravar_arquivos_mapa(resultado)
    return resultado
