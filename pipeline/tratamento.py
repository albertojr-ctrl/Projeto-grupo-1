"""Tratamento: do dado bruto ao dado limpo, uma regra por função.

Cada regra guarda o valor original numa coluna `*_original` e o que fez numa coluna `regra_*`,
para a auditoria (qualidade.py) mostrar valor a valor o que mudou. O número de cada regra em
DECISOES-DE-LIMPEZA.md está no comentário dela.
"""
import re

import numpy as np
import pandas as pd

from .config import (CODIGOS_OBS, DIA_CICLO_1, DIAS_POR_CICLO, DS_ROMANO, GRAU_LAT, GRAU_LON,
                     LIMITE_OVOS, LIMITE_OVOS_CONFERIR, OBS_SEM_LEITURA, TOLERANCIA_CICLO_D)
from .util import (ler_coordenada, ler_data_instalacao, ler_par_flex, no_recife, normalizar_id_ovt,
                   palavras, sul_oeste, texto)

COLUNAS_LEITURA = ["ano", "ciclo", "ds", "bairro", "bairro_area", "id_ovt_cru", "id_ovt", "n_ovos",
                   "obs", "dt_coleta", "dt_leitura", "dt_dig", "dt_envio_ds", "fonte"]


# --- Leituras de 2024 e 2025 ------------------------------------------------------------------

def limpar_obs_historica(h):
    """OBS só pode ter os códigos da legenda (F, E, R, D, REC); número, data e pontuação viram vazio."""
    cod = h.obs.map(lambda o: re.sub(r"[^A-Z]", "", o) if isinstance(o, str) else "")
    h["obs"] = cod.where(cod.isin(CODIGOS_OBS), None)
    return h


def corrigir_ano_coleta(h):
    """Corrige o ano digitado errado na data de coleta (DECISOES item 25).

    Nos últimos ciclos de 2024 e 2025 o ano foi digitado adiantado (coletas de dezembro de 2024
    gravadas como dezembro de 2025, e as de 2025 no futuro). A regra:
      1. a data esperada do ciclo é 15/jan do ano + 15,2 dias por ciclo;
      2. entre o ano digitado e os vizinhos, fica o que deixa a data mais perto da esperada;
      3. se nem assim ela fica a até 60 dias da esperada, é descartada.
    Dia e mês nunca mudam.
    """
    esperada = pd.to_datetime(dict(year=h.ano.astype(int), month=DIA_CICLO_1[0], day=DIA_CICLO_1[1])) + \
        pd.to_timedelta(((h.ciclo.astype(int) - 1) * DIAS_POR_CICLO).round(), unit="D")
    orig = pd.to_datetime(h.dt_coleta)
    mes = orig.dt.month
    dia = orig.dt.day.where(~((mes == 2) & (orig.dt.day == 29)), 28)
    cand = []
    for k in (-1, 0, 1):
        c = pd.to_datetime(dict(year=h.ano.astype(int) + k, month=mes.fillna(1).astype(int),
                                day=dia.fillna(1).astype(int)), errors="coerce").where(orig.notna())
        cand.append(c)
    dist = np.column_stack([(c - esperada).abs().dt.days.fillna(np.inf).to_numpy() for c in cand])
    melhor = dist.argmin(axis=1)                       # empate: o primeiro, como no R
    d_corr = dist[np.arange(len(h)), melhor]
    corrigida = pd.Series(np.select([melhor == 0, melhor == 1], [cand[0], cand[1]], cand[2]),
                          index=h.index).astype("datetime64[ns]")
    d_orig = (orig - esperada).abs().dt.days
    regra = np.select([orig.isna(), d_orig <= TOLERANCIA_CICLO_D, d_corr <= TOLERANCIA_CICLO_D],
                      ["sem data", "original", "ano corrigido pelo ciclo"], "descartada: longe do ciclo")
    h["dt_coleta_original"] = orig
    h["regra_data"] = regra
    h["dt_coleta"] = orig.where(regra == "original", corrigida.where(regra == "ano corrigido pelo ciclo"))
    return h


def remover_duplicadas(h):
    """A mesma armadilha no mesmo ciclo em duas abas (14 casos): fica a que tem contagem."""
    n0 = len(h)
    h = (h.sort_values("n_ovos", key=lambda s: s.isna(), kind="stable")
          .drop_duplicates(["ano", "ciclo", "id_ovt"], keep="first")
          .sort_values(["ano", "ds", "ciclo", "id_ovt"], kind="stable"))
    return h.reset_index(drop=True), n0 - len(h)


# --- Todas as leituras ---------------------------------------------------------------------------

def limpar_contagens(l):
    """Contagem que é data do Excel (45533 ovos) ou o número do código (EM4012 com 4.012 ovos)."""
    num_id = pd.to_numeric(l.id_ovt.str.extract(r"(\d+)$")[0], errors="coerce")
    l["n_ovos_original"] = l.n_ovos
    regra = np.select([l.n_ovos.isna(), l.n_ovos > LIMITE_OVOS, num_id.notna() & (l.n_ovos == num_id)],
                      [None, "descartada: acima de 10.000 (data do Excel?)",
                       "descartada: igual ao codigo da armadilha"], None)
    l["regra_ovos"] = regra
    l.loc[l.regra_ovos.notna(), "n_ovos"] = np.nan
    return l


def validar_datas_processo(l):
    """Leitura ou digitação ANTES da coleta é impossível: a data sai (o original fica)."""
    leitura_antes = l.dt_leitura.notna() & l.dt_coleta.notna() & (l.dt_leitura < l.dt_coleta)
    dig_antes = l.dt_dig.notna() & l.dt_coleta.notna() & (l.dt_dig < l.dt_coleta)
    l["dt_leitura_original"] = l.dt_leitura
    l["dt_dig_original"] = l.dt_dig
    l.loc[leitura_antes, "dt_leitura"] = pd.NaT
    l.loc[dig_antes, "dt_dig"] = pd.NaT
    l["regra_datas_processo"] = np.select(
        [leitura_antes & dig_antes, leitura_antes, dig_antes],
        ["descartadas: leitura e digitacao antes da coleta", "descartada: leitura antes da coleta",
         "descartada: digitacao antes da coleta"], None)
    return l


def classificar_leituras(l):
    """Examinada = tem contagem; positiva = contagem > 0; F/E/R/D = sem leitura."""
    l["sem_leitura"] = l.obs.isin(OBS_SEM_LEITURA)
    l["examinada"] = l.n_ovos.notna()
    l["positiva"] = l.examinada & (l.n_ovos > 0)
    return l


def preparar_leituras(atual, hist):
    """Junta 2026 com 2024-2025 e aplica as regras na ordem. Devolve (leituras, resumo)."""
    datas = ["dt_coleta", "dt_leitura", "dt_dig", "dt_envio_ds"]
    atual = atual[COLUNAS_LEITURA].copy()
    for c in datas:
        atual[c] = pd.to_datetime(atual[c])
    atual["dt_coleta_original"] = atual.dt_coleta
    atual["regra_data"] = np.where(atual.dt_coleta.isna(), "sem data", "original")
    duplicadas, barra = 0, 0
    if len(hist):
        hist = hist[COLUNAS_LEITURA].copy()
        for c in datas:
            hist[c] = pd.to_datetime(hist[c])
        hist, duplicadas = remover_duplicadas(corrigir_ano_coleta(limpar_obs_historica(hist)))
        barra = int(hist.id_ovt_cru.str.contains("/", na=False).sum())
        l = pd.concat([atual, hist], ignore_index=True)
    else:
        l = atual
    l["ano"] = l.ano.astype(int)
    l["ciclo"] = l.ciclo.astype(int)
    l["n_ovos"] = l.n_ovos.astype(float)
    l = classificar_leituras(validar_datas_processo(limpar_contagens(l)))
    resumo = dict(
        por_ano={str(k): int(v) for k, v in l.ano.value_counts().sort_index().items()},
        datas_corrigidas=int((l.regra_data == "ano corrigido pelo ciclo").sum()),
        datas_descartadas=int((l.regra_data == "descartada: longe do ciclo").sum()),
        duplicadas=int(duplicadas), ds2_barra=barra,
        contagens_descartadas=int(l.regra_ovos.notna().sum()))
    return l, resumo


def pendencias_leituras(l):
    """O que a GEVACZ precisa conferir na origem. Nada aqui é alterado: é a lista do que revisar."""
    def sel(cond, motivo):
        t = l.loc[cond.fillna(False), ["fonte", "ano", "ciclo", "ds", "id_ovt", "n_ovos", "obs",
                                       "dt_coleta", "dt_leitura_original", "dt_dig_original",
                                       "dt_envio_ds"]]
        return t.rename(columns={"dt_leitura_original": "dt_leitura", "dt_dig_original": "dt_dig"}) \
                .assign(motivo=motivo)
    p = pd.concat([
        sel(l.obs.isin(["E", "F", "R", "D"]) & l.n_ovos.notna(),
            "situacao diz fechada/extraviada/recusada, mas ha contagem de ovos"),
        sel(l.regra_datas_processo.notna(), "data do processo antes da coleta (descartada)"),
        sel(l.dt_dig.notna() & l.dt_leitura.notna() & (l.dt_dig < l.dt_leitura),
            "digitacao antes da leitura no laboratorio"),
        sel(l.dt_envio_ds.notna() & l.dt_coleta.notna() & (l.dt_envio_ds < l.dt_coleta),
            "envio ao distrito antes da coleta"),
        sel(l.n_ovos.notna() & (l.n_ovos > LIMITE_OVOS_CONFERIR),
            f"contagem acima de {LIMITE_OVOS_CONFERIR} ovos: conferir a digitacao"),
        sel(l.regra_ovos.notna(), "contagem descartada pelo pipeline"),
    ])
    return p.sort_values(["motivo", "ano", "ciclo", "id_ovt"], kind="stable").reset_index(drop=True)


# --- Georreferenciamento --------------------------------------------------------------------------

def preparar_geo(geo):
    """Coordenada de cada ovitrampa em grau decimal; fora do Recife vira vazio."""
    g = geo.copy()
    g["id_ovt"] = g.id_ovt_cru.map(normalizar_id_ovt)
    g["lat"] = [sul_oeste(ler_coordenada(v, GRAU_LAT)) for v in g.lat_texto]
    g["lon"] = [sul_oeste(ler_coordenada(v, GRAU_LON)) for v in g.lon_texto]
    g = g[g.id_ovt.notna() & (g.id_ovt != "")].drop_duplicates("id_ovt").reset_index(drop=True)
    fora = ~np.array([no_recife(a, b) for a, b in zip(g.lat, g.lon)], dtype=bool)
    g.loc[fora, ["lat", "lon"]] = np.nan
    g["lat"] = g.lat.astype(float)
    g["lon"] = g.lon.astype(float)
    return g[["id_ovt_cru", "id_ovt", "lat", "lon", "lat_texto", "lon_texto"]]


def juntar_coordenadas(leituras, geo):
    return leituras.merge(geo[["id_ovt", "lat", "lon"]], on="id_ovt", how="left")


# --- Cadastro de EDL ------------------------------------------------------------------------------

def preparar_edl(abas, camadas_edl):
    """Um local de EDL por linha, a partir das abas "DS n - TOTAL" (DECISOES item 14).

    Cada aba tem seções ("EDL - PONTOS ESTRATÉGICOS", ...), uma linha TOTAL e, abaixo dela, as
    estações já retiradas. O peso do local é QUANT. DE EDL REAL. A linha entra se tiver quantidade
    e nome ou logradouro (não depende da coluna Nº, que falta em seções inteiras).
    """
    linhas = []
    for num in range(1, 9):
        bruto = abas.get(f"DS {num} - TOTAL")
        if bruto is None:
            continue
        h = next((i for i, r in enumerate(bruto[:25]) if sum(
            k in " ".join(texto(c).upper() for c in r) for k in ("TIPO PE", "LOGRADOURO", "BAIRRO", "COORDENADA")) >= 3), None)
        if h is None:
            continue
        cab = [texto(c).upper() for c in bruto[h]]
        col = lambda k: next(i for i, c in enumerate(cab) if k in c)
        c_tipo, c_nome, c_logr = col("TIPO PE"), col("FANTASIA"), col("LOGRADOURO")
        c_bairro, c_coord, c_real = col("BAIRRO"), col("COORDENADA"), col("EDL REAL")
        categoria, depois_total, n = None, False, 0
        for v in bruto[h + 1:]:
            v = list(v) + [None] * (len(cab) - len(v))
            if v[0] is not None and v[0].upper().startswith("EDL"):
                categoria = v[0].split("-", 1)[1].strip().title() if "-" in v[0] else ""
                continue
            if any(texto(x).strip().upper() == "TOTAL" for x in v):
                depois_total = True       # abaixo do TOTAL ficam as estações retiradas
                continue
            qt = pd.to_numeric(v[c_real], errors="coerce")
            if pd.isna(qt) or (v[c_nome] is None and v[c_logr] is None):
                continue
            n += 1
            lat, lon = ler_par_flex(v[c_coord], v[c_coord + 1] if c_coord + 1 < len(v) else None)
            if not no_recife(lat, lon):
                lat = lon = None
            anot = v[c_real + 1:]
            data, prec = ler_data_instalacao(anot)
            linhas.append(dict(
                id_edl=f"DS{num}-{n:03d}", ds=DS_ROMANO[num - 1], categoria=categoria,
                tipo_pe=texto(v[c_tipo]).strip().upper() or None, nome_pe=texto(v[c_nome]).strip() or None,
                logradouro=texto(v[c_logr]).strip() or None, bairro=texto(v[c_bairro]).strip().upper() or None,
                qt_edl=float(qt), lat=lat, lon=lon, data_instalacao=data, data_precisao=prec,
                status="retirada" if depois_total else "ativa",
                anotacao_original=" | ".join(a for a in anot if a is not None),
                coord_fonte="planilha" if lat is not None else None, match_score=np.nan))
    edl = pd.DataFrame(linhas)
    edl["data_instalacao"] = pd.to_datetime(edl.data_instalacao)
    edl["lat"] = edl.lat.astype(float)
    edl["lon"] = edl.lon.astype(float)
    # data no futuro é erro de digitação: fica, marcada, para a GEVACZ corrigir
    edl.loc[edl.data_instalacao > pd.Timestamp.today().normalize(), "data_precisao"] = "suspeita (data futura)"
    return completar_coord_shapefile(edl, pontos_shapefile(camadas_edl))


def pontos_shapefile(camadas):
    """Pontos dos shapefiles de EDL em grau decimal, com as palavras que identificam cada um."""
    from pyproj import CRS, Transformer
    pts = []
    for cam in camadas or []:
        para_grau = Transformer.from_crs(CRS.from_wkt(cam.crs), "EPSG:4326", always_xy=True)
        campos = list(cam.atributos[0]) if cam.atributos else []
        descr = [c for c in campos if c.upper() not in ("ID", "AREA", "PE_OU_PA")]
        de_nome = [c for c in campos if re.match(r"^(NOME|PONTO)", c.upper())] or \
                  [c for c in campos if re.match(r"^(TIPO|ENDERE)", c.upper())]
        juntar = lambda a, cols: " ".join(t for t in (texto(a.get(c)).strip() for c in cols) if t)
        pasta, nome = cam.arquivo.replace("\\", "/").rsplit("/", 1)
        pasta = pasta.rsplit("/", 1)[-1]
        for k, (a, g) in enumerate(zip(cam.atributos, cam.geometrias)):
            x, y = (g.x, g.y) if g.geom_type == "Point" else g.geoms[0].coords[0][:2]
            lon, lat = para_grau.transform(x, y)
            pts.append(dict(ds=DS_ROMANO[int(re.search(r"\d", pasta)[0]) - 1], ordem=f"{pasta}/{nome}#{k:04d}",
                            lat=round(lat, 6), lon=round(lon, 6),
                            pal=palavras(juntar(a, descr)), pal_nome=palavras(juntar(a, de_nome))))
    return pd.DataFrame(pts)


def completar_coord_shapefile(edl, shp, nota_minima=0.6):
    """Coordenada que falta no cadastro vem do shapefile do mesmo distrito (DECISOES item 16).

    Duas passadas, cada ponto do shapefile usado no máximo uma vez:
      1. nota = fração das palavras do nome e do logradouro presentes no ponto; exige nota >= 0,6,
         duas palavras em comum e, se o local tem nome, uma palavra do nome no nome do ponto.
         Atribui da maior nota para a menor.
      2. no que sobrou: todas as palavras do nome (2 ou mais) no nome de um único ponto livre.
    """
    if shp.empty:
        return edl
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
            if nota >= nota_minima and comum >= 2 and (not do_nome or do_nome & shp.at[j, "pal_nome"]):
                pares.append((-nota, edl.at[i, "id_edl"], shp.at[j, "ordem"], i, j))
    usado_i, usado_j = set(), set()
    for menos_nota, _, _, i, j in sorted(pares):
        if i in usado_i or j in usado_j:
            continue
        usado_i.add(i)
        usado_j.add(j)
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


def pendencias_edl(edl):
    p = edl[(edl.status == "ativa") & (edl.lat.isna() | edl.data_instalacao.isna())]
    return pd.DataFrame(dict(
        id_edl=p.id_edl, ds=p.ds, nome_pe=p.nome_pe, logradouro=p.logradouro, bairro=p.bairro, qt_edl=p.qt_edl,
        falta=np.where(p.lat.isna(), "coordenada; ", "") + np.where(p.data_instalacao.isna(), "data de instalacao", "")))


# --- Bairros (polígonos) ---------------------------------------------------------------------

def preparar_bairros(camadas):
    """Polígonos dos bairros em grau decimal, um shapefile por distrito (DSI ... DSVIII)."""
    from pyproj import CRS, Transformer
    from shapely.ops import transform
    regs = []
    for cam in camadas or []:
        nome = cam.arquivo.replace("\\", "/").rsplit("/", 1)[-1]
        m = re.fullmatch(r"DS([IVX]+)\.shp", nome)
        if not m:
            continue
        para_grau = Transformer.from_crs(CRS.from_wkt(cam.crs), "EPSG:4326", always_xy=True).transform
        for a, g in zip(cam.atributos, cam.geometrias):
            regs.append(dict(bairro=texto(a.get("EBAIRRNOME")).strip().upper(),
                             ds=DS_ROMANO.index(m[1]) + 1, geometry=transform(para_grau, g)))
    return regs
