"""Qualidade do dado: diagnósticos, as 11 verificações e a auditoria valor a valor.

O pipeline não falha em silêncio nem passa adiante um número que parece sólido e não é.
Uma verificação que falha não interrompe a auditoria e os CSVs de diagnóstico, mas bloqueia
a publicação do banco do app e do manifesto (padrão Write-Audit-Publish).
"""
import numpy as np
import pandas as pd

from .config import LIM_LAT, LIM_LON


def diagnosticar_leituras(l):
    n = len(l)
    itens = {
        "linhas": n, "anos": l.ano.nunique(), "ciclos distintos": len(set(zip(l.ano, l.ciclo))),
        "distritos": l.ds.nunique(), "bairros": l.bairro.nunique(dropna=False), "armadilhas distintas": l.id_ovt.nunique(),
        "com contagem de ovos": int(l.n_ovos.notna().sum()), "com data de coleta": int(l.dt_coleta.notna().sum()),
        "com data de envio ao distrito": int(l.dt_envio_ds.notna().sum()), "sem contagem de ovos": int(l.n_ovos.isna().sum()),
    }
    t = pd.DataFrame(dict(item=list(itens), valor=[int(v) for v in itens.values()]))
    t["pct"] = (100 * t.valor / n).round(1)
    return t


def diagnosticar_juncao(l, geo):
    """Quanto a normalização da chave recupera: sem tirar o espaço de "REC 1001", perdem-se 370."""
    ids_l, ids_g = set(l.id_ovt), set(geo.id_ovt)
    cru_l = set(l.id_ovt_cru.dropna().str.strip())
    cru_g = set(geo.id_ovt_cru.dropna().astype(str).str.strip())
    sem, com = len(cru_l & cru_g), len(ids_l & ids_g)
    return pd.DataFrame(dict(item=["armadilhas nas leituras", "armadilhas no georreferenciamento",
                                   "casadas sem normalizar a chave", "casadas com a chave normalizada",
                                   "ganho da normalizacao", "leituras sem georreferencia"],
                             valor=[len(ids_l), len(ids_g), sem, com, com - sem, len(ids_l - ids_g)]))


def diagnosticar_espacial(geo, edl):
    a = edl[edl.status == "ativa"]
    itens = {
        "armadilhas georreferenciadas": geo.lat.notna().sum(), "armadilhas sem coordenada valida": geo.lat.isna().sum(),
        "locais com EDL ativa": len(a), "  com coordenada da planilha": (a.coord_fonte == "planilha").sum(),
        "  com coordenada do shapefile": (a.coord_fonte == "shapefile").sum(), "  sem coordenada": a.lat.isna().sum(),
        "  com data de instalacao": a.data_instalacao.notna().sum(), "locais com EDL retirada": (edl.status == "retirada").sum(),
        "EDLs ativas no cadastro": a.qt_edl.sum(), "EDLs visiveis no mapa": a.qt_edl[a.lat.notna()].sum(),
        "EDLs sem coordenada": a.qt_edl[a.lat.isna()].sum(),
    }
    return pd.DataFrame(dict(item=list(itens), valor=[int(v) for v in itens.values()]))


def verificar(l, geo, edl):
    hoje = pd.Timestamp.today().normalize()
    shp = edl[edl.coord_fonte == "shapefile"]
    ids_geo = set(geo.loc[geo.lat.notna() & geo.lon.notna(), "id_ovt"])
    regras = [
        ("toda leitura tem identificador de armadilha", (l.id_ovt.notna() & (l.id_ovt != "")).all()),
        ("nenhuma contagem de ovos negativa", (l.n_ovos.dropna() >= 0).all()),
        ("coordenadas das armadilhas dentro do Recife",
         (geo.lat.isna() | geo.lat.between(*LIM_LAT)).all()
         and (geo.lon.isna() | geo.lon.between(*LIM_LON)).all()),
        ("toda latitude e longitude e negativa", (geo.lat.dropna() < 0).all() and (geo.lon.dropna() < 0).all()),
        ("mais de 80% das leituras com coordenada", (len(l) > 0) and (l.id_ovt.isin(ids_geo).mean() > 0.80)),
        ("todos os oito distritos presentes nas leituras", l.ds.nunique() == 8),
        ("todos os oito distritos presentes no cadastro de EDL", edl.ds.nunique() == 8),
        ("cada ponto do shapefile usado por no maximo um local", not shp.duplicated(["lat", "lon"]).any()),
        ("nenhuma data de coleta no futuro", (l.dt_coleta.dropna() <= hoje).all()),
        ("uma leitura por armadilha, ano e ciclo", not l.duplicated(["ano", "ciclo", "id_ovt"]).any()),
        ("identificador de EDL unico", not edl.id_edl.duplicated().any()),
    ]
    return pd.DataFrame(dict(verificacao=[n for n, _ in regras],
                             resultado=["passou" if bool(ok) else "FALHOU" for _, ok in regras]))


def _data(s):
    return pd.to_datetime(s).dt.strftime("%Y-%m-%d")


def auditoria(l, geo, edl):
    """Uma linha para cada valor que o tratamento mudou: original, tratado e regra."""
    d = l[l.regra_data.isin(["ano corrigido pelo ciclo", "descartada: longe do ciclo"])]
    datas = pd.DataFrame(dict(fonte=d.fonte, ano=d.ano, ciclo=d.ciclo, id_ovt=d.id_ovt,
                              valor_original=_data(d.dt_coleta_original), valor_tratado=_data(d.dt_coleta),
                              regra=d.regra_data))

    ch = pd.concat([l[["id_ovt_cru", "id_ovt"]].drop_duplicates().assign(fonte="leituras"),
                    geo[["id_ovt_cru", "id_ovt"]].drop_duplicates().assign(fonte="georreferenciamento")])
    ch = ch[ch.id_ovt_cru.astype(str) != ch.id_ovt].drop_duplicates(["fonte", "id_ovt_cru"])
    chaves = pd.DataFrame(dict(fonte=ch.fonte, valor_original=ch.id_ovt_cru, valor_tratado=ch.id_ovt,
                               regra=np.where(ch.id_ovt_cru.astype(str).str.contains("/"), "barra removida (DS II)",
                                              "espacos removidos, maiusculas")))

    num = lambda s: pd.to_numeric(s, errors="coerce")
    igual = (geo.lat.notna() & (num(geo.lat_texto) - geo.lat).abs().lt(1e-9) &
             geo.lon.notna() & (num(geo.lon_texto) - geo.lon).abs().lt(1e-9))
    g = geo[~igual & ~(geo.lat_texto.isna() & geo.lon_texto.isna())]
    txt = lambda s: s.where(s.notna(), "NA").astype(str)
    coord = pd.DataFrame(dict(
        id_ovt=g.id_ovt, valor_original=txt(g.lat_texto) + " | " + txt(g.lon_texto),
        valor_tratado=[None if pd.isna(a) else f"{a:.6f}, {b:.6f}" for a, b in zip(g.lat, g.lon)],
        regra=np.where(g.lat.isna(), "descartada: fora do Recife ou ilegivel", "convertida para grau decimal")))

    e = edl[(edl.coord_fonte == "shapefile") | edl.data_instalacao.notna() | (edl.status == "retirada")]
    edl_a = pd.DataFrame(dict(id_edl=e.id_edl, ds=e.ds, nome=e.nome_pe, status=e.status, coordenada=e.coord_fonte,
                              nota_casamento=e.match_score.round(2), anotacao_original=e.anotacao_original,
                              data_instalacao=_data(e.data_instalacao), precisao_data=e.data_precisao))

    c = l[l.regra_ovos.notna()]
    contagens = pd.DataFrame(dict(fonte=c.fonte, ano=c.ano, ciclo=c.ciclo, id_ovt=c.id_ovt,
                                  valor_original=c.n_ovos_original.map(lambda v: f"{v:g}"), valor_tratado=None,
                                  regra=c.regra_ovos))

    rp = l.regra_datas_processo.fillna("")
    pl, pd_ = l[rp.str.contains("leitura")], l[rp.str.contains("digitacao")]
    processo = pd.concat([
        pd.DataFrame(dict(fonte=pl.fonte, ano=pl.ano, ciclo=pl.ciclo, id_ovt=pl.id_ovt, campo="dt_leitura",
                          valor_original=_data(pl.dt_leitura_original), valor_tratado=None,
                          regra="descartada: leitura antes da coleta")),
        pd.DataFrame(dict(fonte=pd_.fonte, ano=pd_.ano, ciclo=pd_.ciclo, id_ovt=pd_.id_ovt, campo="dt_dig",
                          valor_original=_data(pd_.dt_dig_original), valor_tratado=None,
                          regra="descartada: digitacao antes da coleta"))])
    return dict(datas_coleta=datas, contagens_ovos=contagens, chaves_ovt=chaves, coordenadas_ovt=coord,
                edl=edl_a, datas_processo=processo)
