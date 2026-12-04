"""Regras de tratamento e de cálculo do pipeline, uma por teste, com dado pequeno e conhecido."""
import numpy as np
import pandas as pd
import pytest

from pipeline import qualidade, tratamento
from pipeline.analise import cobertura, eficacia, indices, mapa
from pipeline.config import GRAU_LAT, GRAU_LON
from pipeline.extracao.neon import abas_para_celulas, camadas_para_tabela, celulas_para_abas, tabela_para_camadas
from pipeline.extracao.planilhas import Camada, celula
from pipeline.util import (chave_bairro, como_data, distancia_m, ler_coordenada, ler_data_instalacao,
                           ler_par_flex, normalizar_id_ovt, sul_oeste)

T = pd.Timestamp
_lista = lambda s: [None if pd.isna(x) else x for x in s]


# --- Chaves e coordenadas -------------------------------------------------------------------

def test_chave_da_armadilha_ignora_espaco_e_caixa():
    assert {normalizar_id_ovt(v) for v in ("REC 1001", "rec1001", " REC  1001 ")} == {"REC1001"}


@pytest.mark.parametrize("texto, alvo, esperado", [
    ("-8.059653", GRAU_LAT, 8.059653),        # decimal correto (o sinal entra depois)
    ("-8067246", GRAU_LAT, 8.067246),         # inteiro sem separador
    ("80137209", GRAU_LAT, 8.0137209),        # escala de 8 dígitos
    ("8 0803258", GRAU_LAT, 8.0803258),       # espaço no lugar do ponto
    ("8. 0194858", GRAU_LAT, 8.0194858),      # espaço depois do ponto
    ("-34.8722001", GRAU_LON, 34.8722001),
    ("-34°9206846", GRAU_LON, 34.9206846),    # grau seguido das casas decimais (DS 5)
])
def test_as_grafias_de_coordenada_viram_grau_decimal(texto, alvo, esperado):
    assert abs(ler_coordenada(texto, alvo)) == pytest.approx(esperado)


def test_grau_minuto_segundo():
    assert ler_coordenada("8º4'52.59\"S", GRAU_LAT) == pytest.approx(8 + 4 / 60 + 52.59 / 3600)


def test_coordenada_vazia_e_ilegivel():
    assert ler_coordenada("", GRAU_LAT) is None
    assert ler_coordenada(None, GRAU_LAT) is None
    assert ler_coordenada("sem coordenada", GRAU_LAT) is None


def test_recife_fica_no_quadrante_sul_oeste():
    assert sul_oeste(8.05) == -8.05 and sul_oeste(-34.9) == -34.9


def test_latitude_e_longitude_trocadas_sao_desfeitas_pelo_valor():
    assert ler_par_flex("-34.8722001", "-8.0518288") == (-8.0518288, -34.8722001)
    assert ler_par_flex("-8.0518288, -34.8722001", None) == (-8.0518288, -34.8722001)   # par numa célula


def test_haversine():
    assert distancia_m(0, 0, 1, 0) == pytest.approx(2 * np.pi * 6371000 / 360)
    assert distancia_m(-8, -35, -8, -35) == 0
    assert distancia_m(-8.06, -34.87, -8.13, -34.90) == pytest.approx(distancia_m(-8.13, -34.90, -8.06, -34.87))


def test_chave_de_bairro_tira_subarea():
    assert chave_bairro("CAMPO GRANDE – ÁREA 1") == chave_bairro("Campo Grande") == "CAMPO GRANDE"
    assert chave_bairro("IBURA 03") == "IBURA"
    assert chave_bairro("Várzea") == "VARZEA"


# --- Datas ---------------------------------------------------------------------------------

def test_datas_chegam_como_serial_texto_iso_ou_dia_mes_ano():
    for v in ("46088", "2026-03-07", "07/03/2026", 46088):
        assert como_data(v) == T("2026-03-07")


def test_datas_implausiveis_sao_descartadas():
    assert pd.isna(como_data("01/01/1900"))
    assert pd.isna(como_data("texto qualquer"))


def test_celula_vira_texto_igual_nas_fontes():
    import datetime as dt
    assert celula(dt.datetime(2026, 3, 7)) == "46088"
    assert celula(12.0) == "12" and celula("  x ") == "x" and celula("   ") is None


def test_data_de_instalacao_em_anotacao_livre():
    assert ler_data_instalacao(["Instalada em 16/05/2026"]) == (T("2026-05-16"), "dia")
    assert ler_data_instalacao(["ABRIL 2026"]) == (T("2026-04-01"), "mes")
    assert pd.isna(ler_data_instalacao(["RETIRADA EM MARCO DE 2026"])[0])


def _hist(ano, ciclo, data):
    return pd.DataFrame(dict(ano=[ano], ciclo=[ciclo], dt_coleta=[pd.to_datetime(data)]))


def test_ano_adiantado_e_corrigido_pela_ordem_do_ciclo():
    h = tratamento.corrigir_ano_coleta(_hist(2024, 22, "2025-12-03"))
    assert h.dt_coleta[0] == T("2024-12-03")
    assert h.regra_data[0] == "ano corrigido pelo ciclo"
    assert h.dt_coleta_original[0] == T("2025-12-03")


def test_ultimo_ciclo_pode_cair_em_janeiro_do_ano_seguinte():
    h = tratamento.corrigir_ano_coleta(_hist(2025, 24, "2026-01-08"))
    assert h.dt_coleta[0] == T("2026-01-08") and h.regra_data[0] == "original"


def test_data_longe_do_ciclo_e_descartada_nunca_inventada():
    h = tratamento.corrigir_ano_coleta(_hist(2024, 2, "2024-08-10"))
    assert pd.isna(h.dt_coleta[0]) and h.regra_data[0] == "descartada: longe do ciclo"


def test_29_de_fevereiro_nao_quebra_a_troca_de_ano():
    assert tratamento.corrigir_ano_coleta(_hist(2025, 4, "2024-02-29")).dt_coleta[0] == T("2025-02-28")


def test_leitura_sem_data_continua_sem_data():
    h = tratamento.corrigir_ano_coleta(_hist(2024, 5, None))
    assert pd.isna(h.dt_coleta[0]) and h.regra_data[0] == "sem data"


def test_leitura_e_digitacao_antes_da_coleta_viram_vazias():
    l = pd.DataFrame(dict(
        dt_coleta=pd.to_datetime(["2026-02-26", "2026-07-13", "2026-03-01", None]),
        dt_leitura=pd.to_datetime(["2026-02-04", "2026-07-25", "2026-03-05", "2026-03-05"]),
        dt_dig=pd.to_datetime(["2026-03-11", "2026-07-08", "2026-03-10", "2026-03-10"])))
    v = tratamento.validar_datas_processo(l.copy())
    assert v.dt_leitura.isna().tolist() == [True, False, False, False]
    assert v.dt_dig.isna().tolist() == [False, True, False, False]
    assert v.dt_leitura_original.equals(l.dt_leitura)
    assert _lista(v.regra_datas_processo) == [
        "descartada: leitura antes da coleta", "descartada: digitacao antes da coleta", None, None]


# --- Leituras e índices -----------------------------------------------------------------------

def test_obs_das_planilhas_antigas_so_guarda_codigos_da_legenda():
    h = tratamento.limpar_obs_historica(pd.DataFrame(dict(obs=["F", ".REC", "45461", "E", None, "+"])))
    assert _lista(h.obs) == ["F", "REC", None, "E", None, None]


def test_duplicada_mantem_a_leitura_com_contagem():
    h = pd.DataFrame(dict(ano=2024, ciclo=1, ds="I", id_ovt=["A1", "A1", "B2"], n_ovos=[np.nan, 30, 5]))
    r, n = tratamento.remover_duplicadas(h)
    assert len(r) == 2 and n == 1 and r.n_ovos[r.id_ovt == "A1"].item() == 30


def test_contagem_que_e_data_do_excel_ou_codigo_vira_vazia():
    l = tratamento.limpar_contagens(pd.DataFrame(dict(id_ovt=["VAR4122", "EM4012", "REC1001", "REC1002"],
                                                      n_ovos=[45533.0, 4012, 4012, np.nan])))
    assert l.n_ovos.isna().tolist() == [True, True, False, True]
    assert l.regra_ovos.notna().sum() == 2


def test_ipo_e_ido_seguem_a_definicao_da_gevacz():
    l = tratamento.classificar_leituras(pd.DataFrame(dict(n_ovos=[0, 10, 30, np.nan], obs=[None, None, None, "F"])))
    i = indices.calcular_indices(l)
    assert i["ipo"] == pytest.approx(100 * 2 / 3)    # positivas / examinadas
    assert i["ido"] == pytest.approx(40 / 2)         # ovos / positivas (sem fator ×100)


# --- Cobertura, mapa e eficácia ----------------------------------------------------------------

def _edl(**k):
    base = dict(id_edl=["E1"], status=["ativa"], lat=[-8.05], lon=[-34.90], qt_edl=[2.0], bairro=["TORRE"],
                data_instalacao=[T("2026-01-10")])
    base.update(k)
    return pd.DataFrame(base)


def test_cobertura_tem_tres_estados():
    arm = pd.DataFrame(dict(id_ovt=["A", "B", "C"], ds="IV", bairro=["TORRE", "IBURA", "CORDEIRO"],
                            lat=[-8.0501, -8.10, -8.10], lon=[-34.9001, -34.95, -34.95]))
    edl = pd.concat([_edl(), _edl(id_edl=["E2"], lat=[np.nan], lon=[np.nan], bairro=["IBURA 03"])])
    c = cobertura.calcular_cobertura(arm, edl)
    assert c.cobertura.tolist() == ["coberta", "desconhecida", "descoberta"]
    assert c.edls_no_raio.tolist() == [2, 0, 0]


def test_ponto_quente_e_o_quartil_mais_alto_e_prioridade_exige_estar_descoberto():
    t = pd.DataFrame(dict(id_ovt=list("ABCD"), dt_coleta=T("2026-07-01"), n_ovos=[10.0, 20, 30, 400]))
    t = tratamento.classificar_leituras(t.assign(obs=None))
    cob = pd.DataFrame(dict(id_ovt=list("ABCD"), ds="I", bairro="X", dist_edl_m=[100, 100, 100, 900.0],
                            edl_oculta_no_bairro=False, lat=-8.05, lon=-34.9))
    a = mapa.armadilhas_no_periodo(t, cob)
    assert a.quente.tolist() == [False, False, False, True]
    assert a.prioridade.tolist() == [False, False, False, True]


def test_ranking_ordena_por_pontos_quentes_e_depois_ido():
    arm = pd.DataFrame(dict(bairro=["A", "B", "C"], ds="I", id_ovt=["1", "2", "3"], dist_edl_m=[900.0] * 3,
                            prioridade=[True, True, False], ovos=[100.0, 300, 900], positivas=[1, 1, 1],
                            edl_oculta_no_bairro=False))
    assert mapa.prioridade_bairros(arm).bairro.tolist() == ["B", "A", "C"]


def test_efeito_geral_e_media_no_log_pesada_pelas_tratadas():
    assert eficacia.efeito_geral([0.2, -1 / 6], [10, 10]) == pytest.approx(0, abs=1e-12)
    assert eficacia.efeito_geral([-0.5, 0], [30, 10]) < -0.3


def test_grupos_da_eficacia():
    cob = pd.DataFrame(dict(id_ovt=["T", "C", "F"], ds="I", bairro="X", lat=[-8.05, -8.20, -8.0505],
                            lon=[-34.90, -34.98, -34.9005], edl_oculta_no_bairro=False))
    edl = pd.concat([_edl(), _edl(id_edl=["E2"], lat=[-8.0506], lon=[-34.9006], data_instalacao=[pd.NaT])])
    g = eficacia.grupos(cob.iloc[:2], _edl())
    assert g.grupo.tolist() == ["tratada", "controle"]
    assert g.primeira_instalacao[0] == T("2026-01-10")
    assert eficacia.grupos(cob.iloc[2:], edl).grupo.tolist() == ["fora"]   # EDL sem data no raio


def test_eficacia_usa_painel_balanceado_por_coorte():
    d = T("2026-03-15")
    g = pd.DataFrame(dict(
        id_ovt=["T1", "T2", "C1"],
        grupo=["tratada", "tratada", "controle"],
        primeira_instalacao=[d, d, pd.NaT],
    ))
    tidy = pd.DataFrame(dict(
        id_ovt=["T1", "T1", "T2", "C1", "C1"],
        dt_coleta=[T("2026-02-01"), T("2026-05-23"), T("2026-05-23"), T("2026-02-01"), T("2026-05-23")],
        n_ovos=[20.0, 10.0, 50.0, 20.0, 20.0],
        positiva=[True, True, True, True, True],
        examinada=[True, True, True, True, True],
    ))
    s = eficacia.somas_por_coorte(tidy, g)
    assert set(s.id_ovt) == {"T1", "C1"}


def test_eficacia_sensibilidade_mantem_controle_fixo():
    cob = pd.DataFrame(dict(
        id_ovt=["T250", "M300", "C600"],
        ds="I",
        bairro="X",
        lat=[-8.051, -8.0527, -8.06],
        lon=[-34.90, -34.90, -34.90],
        edl_oculta_no_bairro=False,
    ))
    g = eficacia.grupos(cob, _edl(), raio_m=250, raio_controle_m=500)
    assert g.set_index("id_ovt")["grupo"].to_dict() == {
        "T250": "tratada",
        "M300": "fora",
        "C600": "controle",
    }


def _dados_qualidade(ids_l, geo, ds_list=None):
    n = len(ids_l)
    l = pd.DataFrame(dict(
        id_ovt=ids_l,
        n_ovos=[10.0] * n,
        ds=ds_list or ["I"] * n,
        dt_coleta=[T("2026-03-01")] * n,
        ano=[2026] * n,
        ciclo=list(range(1, n + 1)),
    ))
    edl = pd.DataFrame(dict(
        id_edl=["E1"],
        ds=["I"],
        coord_fonte=["planilha"],
        lat=[-8.05],
        lon=[-34.90],
    ))
    return l, geo, edl


def test_verificar_pega_longitude_fora_do_recife():
    geo = pd.DataFrame(dict(id_ovt=["A1"], lat=[-8.05], lon=[-36.50]))
    l, geo, edl = _dados_qualidade(["A1"], geo)
    res = qualidade.verificar(l, geo, edl).set_index("verificacao")["resultado"]
    assert res["coordenadas das armadilhas dentro do Recife"] == "FALHOU"


def test_verificar_mede_80_por_cento_sobre_leituras():
    # 5 de 6 armadilhas têm coordenada (83% do cadastro), mas a sem coordenada concentra 5 de 10 leituras (50%)
    geo = pd.DataFrame(dict(
        id_ovt=["A1", "A2", "A3", "A4", "A5", "SEM"],
        lat=[-8.05, -8.05, -8.05, -8.05, -8.05, np.nan],
        lon=[-34.90, -34.90, -34.90, -34.90, -34.90, np.nan],
    ))
    l, geo, edl = _dados_qualidade(["A1", "A2", "A3", "A4", "A5"] + ["SEM"] * 5, geo)
    res = qualidade.verificar(l, geo, edl).set_index("verificacao")["resultado"]
    assert res["mais de 80% das leituras com coordenada"] == "FALHOU"


# --- Neon: ida e volta dos cadastros brutos -----------------------------------------------------

def test_aba_do_cadastro_volta_do_banco_igual():
    abas = {"DS 1 - TOTAL": [[None, "LOGRADOURO", "x"], ["TIPO PE", "Rua A", None], ["PE", None, "2"]]}
    cel, dims = abas_para_celulas(abas, "cadastro.xlsx")
    assert len(cel) == 6
    assert celulas_para_abas(cel, dims) == abas


def test_shapefile_volta_do_banco_com_o_mesmo_ponto():
    from shapely.geometry import Point
    crs = 'PROJCS["SIRGAS 2000 / UTM zone 25S",GEOGCS["SIRGAS 2000",DATUM["Sistema_de_Referencia_Geocentrico_para_las_AmericaS_2000",SPHEROID["GRS 1980",6378137,298.257222101]],PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],PARAMETER["latitude_of_origin",0],PARAMETER["central_meridian",-33],PARAMETER["scale_factor",0.9996],PARAMETER["false_easting",500000],PARAMETER["false_northing",10000000],UNIT["metre",1]]'
    cam = Camada("DS 1/edl.shp", crs, [dict(NOME="UBS A", QTD=2), dict(NOME=None, QTD=5)],
                 [Point(290123.456789, 9105432.123456), Point(291000.5, 9106000.25)])
    volta = tabela_para_camadas(camadas_para_tabela([cam], "edl"))[0]
    assert volta.atributos == cam.atributos and volta.crs == crs
    assert [(g.x, g.y) for g in volta.geometrias] == [(g.x, g.y) for g in cam.geometrias]


def test_neon_extrair_ignora_id_nulo_e_distrito_fora_da_faixa(monkeypatch):
    from unittest.mock import MagicMock
    from pipeline.extracao import neon

    col_m = ["arquivo", "aba", "linha", "ano", "ciclo", "distrito", "bairro", "bairro_area", "id_ovt",
             "numero_ovos", "observacao", "data_campo", "data_leitura", "data_digitacao", "data_envio_ds"]
    df_m = pd.DataFrame([
        ("g.xlsx", "C1", 2, 2026, 1, 6, "Boa Viagem", "BV", "BVG 1", 50, None, "2026-02-01", None, None, None),
        ("g.xlsx", "C1", 3, 2026, 1, 9, "Boa Viagem", "BV", "BVG 2", 30, None, "2026-02-01", None, None, None),
        ("g.xlsx", "C1", 4, 2026, 1, 6, "Boa Viagem", "BV", None, None, None, None, None, None, None),
    ], columns=col_m)
    df_cad = pd.DataFrame([("BVG 1", -8.12, -34.90, "-8.12", "-34.90")],
                          columns=["id_ovt", "latitude", "longitude", "latitude_texto", "longitude_texto"])
    con = MagicMock()
    con.__enter__.return_value = con
    con.execute.return_value = [(c,) for c in df_cad.columns]
    monkeypatch.setattr(neon, "conectar", lambda url=None: con)
    monkeypatch.setattr(neon, "existe", lambda c, t: True)
    monkeypatch.setattr(neon, "consultar", lambda c, sql: df_m if "monitoramento" in sql else df_cad)
    monkeypatch.setattr(neon, "extrair_cadastros",
                        lambda c: dict(edl_abas={}, camadas_edl=[], camadas_bairros=[], digital=[]))

    res = neon.extrair("postgresql://u:s@host/db")
    assert list(res["leituras_2026"].id_ovt) == ["BVG1", "BVG2"]
    assert res["leituras_2026"].ds.iloc[0] == "VI" and pd.isna(res["leituras_2026"].ds.iloc[1])


def test_neon_gravar_tabela_converte_pd_na_para_none():
    from unittest.mock import MagicMock
    from pipeline.extracao import neon

    gravadas = []

    class _CopyFake:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def write_row(self, linha): gravadas.append(linha)

    con = MagicMock()
    con.cursor.return_value.copy.return_value = _CopyFake()
    df = pd.DataFrame({"n": pd.Series([1, pd.NA], dtype="Int64"),
                       "txt": pd.Series(["ok", pd.NA], dtype="string")})
    neon.gravar_tabela(con, "teste", df)
    assert gravadas == [[1, "ok"], [None, None]]


def test_persistencia_sem_ano_anterior_nao_falha():
    tidy = pd.DataFrame(dict(
        id_ovt=["A1", "A2"], ds=["VI", "VI"], bairro=["BOA VIAGEM", "BOA VIAGEM"],
        dt_coleta=pd.to_datetime(["2026-05-01", "2026-05-01"]),
        examinada=[True, True], positiva=[True, True], n_ovos=[100.0, 200.0],
    ))
    cob = pd.DataFrame(dict(
        id_ovt=["A1", "A2"], ds=["VI", "VI"], bairro=["BOA VIAGEM", "BOA VIAGEM"],
        dist_edl_m=[100.0, 900.0], edl_oculta_no_bairro=[False, False],
    ))
    p = mapa.persistencia(tidy, cob).iloc[0]
    assert p.armadilhas_nas_duas == 0 and pd.isna(p.pct_ja_eram_quentes) and pd.isna(p.correlacao_spearman_ido)


def test_efeito_por_coorte_vazio_preserva_tipo_data():
    vazio = pd.DataFrame(columns=["coorte", "id_ovt", "grupo", "janela", "ovos", "positivas", "examinadas"])
    coortes = eficacia.efeito_por_coorte(vazio)
    assert coortes.empty and list(coortes.coorte.dt.strftime("%Y-%m-%d")) == []


def test_ler_camadas_avisa_prj_ausente_e_aceita_maiuscula(tmp_path, monkeypatch):
    import shapefile
    from pipeline.extracao import planilhas

    pasta = tmp_path / "ESTAÇÕES DISSEMINADORAS shapefile" / "DS 1"
    pasta.mkdir(parents=True)
    arq = pasta / "edl.shp"
    w = shapefile.Writer(str(arq), shapeType=shapefile.POINT)
    w.field("NOME", "C")
    w.point(-34.9, -8.1)
    w.record("UBS")
    w.close()

    orig_lp = planilhas.localizar_pasta
    monkeypatch.setattr(planilhas, "localizar_pasta", lambda pat, pasta=tmp_path: orig_lp(pat, pasta))
    with pytest.raises(FileNotFoundError, match=r"\.prj"):
        planilhas.ler_camadas(r"^ESTA.*DISSEMINADORAS")

    (pasta / "edl.PRJ").write_text('GEOGCS["WGS 84"]', encoding="latin-1")
    camadas = planilhas.ler_camadas(r"^ESTA.*DISSEMINADORAS")
    assert len(camadas) == 1 and camadas[0].crs == 'GEOGCS["WGS 84"]'


def test_reprojecao_bairros_e_fora_do_recife_sem_deprecation():
    import warnings
    from shapely.geometry import Polygon

    crs_utm = (
        'PROJCS["SIRGAS 2000 / UTM zone 25S",GEOGCS["SIRGAS 2000",'
        'DATUM["Sistema_de_Referencia_Geocentrico_para_las_AmericaS_2000",'
        'SPHEROID["GRS 1980",6378137,298.257222101]],PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433]],'
        'PROJECTION["Transverse_Mercator"],PARAMETER["latitude_of_origin",0],'
        'PARAMETER["central_meridian",-33],PARAMETER["scale_factor",0.9996],PARAMETER["false_easting",500000],'
        'PARAMETER["false_northing",10000000],UNIT["metre",1]]'
    )
    poli = Polygon([(289000, 9101000), (291000, 9101000), (291000, 9103000), (289000, 9103000)])
    cam = Camada("DSVI.shp", crs_utm, [{"EBAIRRNOME": "BOA VIAGEM"}], [poli])

    with warnings.catch_warnings(record=True) as avisos:
        warnings.simplefilter("always", DeprecationWarning)
        bairros = tratamento.preparar_bairros([cam])
        lon_c, lat_c = bairros[0]["geometry"].centroid.x, bairros[0]["geometry"].centroid.y
        cob = pd.DataFrame({
            "id_ovt": ["BVG1", "MAR1"],
            "ds": ["VI", "VI"],
            "bairro": ["BOA VIAGEM", "BOA VIAGEM"],
            "lat": [lat_c, lat_c],
            "lon": [lon_c, lon_c + 0.1],
        })
        fora = mapa.fora_do_recife(cob, bairros)

    assert not [w for w in avisos if "shapely.ops.transform" in str(w.message)]
    assert list(fora["id_ovt"]) == ["MAR1"]


def test_planilhas_para_monitoramento_e_cadastro_roundtrip_neon(monkeypatch):
    from unittest.mock import MagicMock
    from pipeline.extracao import neon

    l26 = pd.DataFrame([dict(
        ano=2026, ciclo=1, ds="VI", bairro="BOA VIAGEM", bairro_area="BOA VIAGEM",
        id_ovt_cru="BVG 1", id_ovt="BVG1", n_ovos=42.0, obs=None,
        dt_coleta=T("2026-02-01"), dt_leitura=T("2026-02-05"), dt_dig=T("2026-02-10"),
        dt_envio_ds=pd.NaT, fonte="PLANILHA GERAL OVT 2026",
    )])
    lhist = pd.DataFrame([dict(
        ano=2024, ciclo=1, ds="II", bairro="CAMPO GRANDE", bairro_area="CAMPO GRANDE",
        id_ovt_cru="CGR / 02", id_ovt="CGR02", n_ovos=None, obs="F",
        dt_coleta=T("2024-01-15"), dt_leitura=pd.NaT, dt_dig=pd.NaT,
        dt_envio_ds=pd.NaT, fonte="OVITRAMPAS 2024/Planilha OVT DS-II.xls [CAMPO GRANDE]",
    )])
    geo = pd.DataFrame([dict(id_ovt_cru="CGR / 02", lat_texto="-8067246", lon_texto="-34.90")])

    mon = neon.planilhas_para_monitoramento(l26, lhist)
    cad = neon.planilhas_para_cadastro(geo)
    assert list(mon["distrito"]) == [6, 2]
    assert list(cad["latitude_texto"]) == ["-8067246"]

    con = MagicMock()
    con.__enter__.return_value = con
    con.execute.return_value = [(c,) for c in cad.columns]
    monkeypatch.setattr(neon, "conectar", lambda url=None: con)
    monkeypatch.setattr(neon, "existe", lambda c, t: True)
    monkeypatch.setattr(neon, "consultar", lambda c, sql: mon if "monitoramento" in sql else cad)
    monkeypatch.setattr(neon, "extrair_cadastros",
                        lambda c: dict(edl_abas={}, camadas_edl=[], camadas_bairros=[], digital=[]))

    res = neon.extrair("postgresql://u:s@host/db")
    assert res["leituras_2026"].ds.iloc[0] == "VI"
    assert res["leituras_2026"].dt_coleta.iloc[0] == T("2026-02-01")
    assert res["leituras_hist"].id_ovt.iloc[0] == "CGR02"
    assert res["geo"].lat_texto.iloc[0] == "-8067246"


def test_wap_bloqueado_preserva_todos_os_arquivos(tmp_path, monkeypatch):
    from shapely.geometry import Polygon
    from pipeline import __main__ as cli, carga, saidas

    dir_saida = tmp_path / "data" / "processed"
    dir_mapa = dir_saida / "mapa"
    dir_aud = dir_saida / "auditoria"
    dir_logs = tmp_path / "logs"
    arq_banco = dir_saida / "miravec.sqlite"
    arq_man = dir_saida / "manifesto_fontes.csv"

    for p in (dir_saida, dir_mapa, dir_aud, dir_logs):
        p.mkdir(parents=True, exist_ok=True)

    sentinelas = {
        arq_banco: "BANCO_ANTIGO",
        arq_man: "arquivo,sha256\nx,1\n",
        dir_saida / "leituras_tidy.csv": "SENTINELA_CSV",
        dir_saida / "catalogo.csv": "SENTINELA_CAT",
        dir_saida / "miravec_app.html": "<html>ANTIGO</html>",
        dir_mapa / "bairros.geojson": '{"sentinel":true}',
        dir_mapa / "mapa_cobertura.html": "<html>MAPA_ANTIGO</html>",
        dir_aud / "datas_coleta.csv": "SENTINELA_AUD",
    }
    for arq, texto in sentinelas.items():
        arq.write_text(texto, encoding="utf-8")

    for mod in (cli, carga, mapa, saidas):
        if hasattr(mod, "DIR_SAIDA"):
            monkeypatch.setattr(mod, "DIR_SAIDA", dir_saida)
        if hasattr(mod, "ARQ_BANCO"):
            monkeypatch.setattr(mod, "ARQ_BANCO", arq_banco)
        if hasattr(mod, "ARQ_MANIFESTO"):
            monkeypatch.setattr(mod, "ARQ_MANIFESTO", arq_man)
        if hasattr(mod, "DIR_MAPA"):
            monkeypatch.setattr(mod, "DIR_MAPA", dir_mapa)
        if hasattr(mod, "DIR_AUDITORIA"):
            monkeypatch.setattr(mod, "DIR_AUDITORIA", dir_aud)
        if hasattr(mod, "DIR_LOGS"):
            monkeypatch.setattr(mod, "DIR_LOGS", dir_logs)

    crs_utm = (
        'PROJCS["SIRGAS 2000 / UTM zone 25S",GEOGCS["SIRGAS 2000",'
        'DATUM["Sistema_de_Referencia_Geocentrico_para_las_AmericaS_2000",'
        'SPHEROID["GRS 1980",6378137,298.257222101]],PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433]],'
        'PROJECTION["Transverse_Mercator"],PARAMETER["latitude_of_origin",0],'
        'PARAMETER["central_meridian",-33],PARAMETER["scale_factor",0.9996],PARAMETER["false_easting",500000],'
        'PARAMETER["false_northing",10000000],UNIT["metre",1]]'
    )
    cam_bairros = Camada(
        "DSVI.shp", crs_utm, [{"EBAIRRNOME": "BOA VIAGEM"}],
        [Polygon([(289000, 9101000), (291000, 9101000), (291000, 9103000), (289000, 9103000)])],
    )
    bruto = {
        "leituras_2026": pd.DataFrame([
            dict(ano=2026, ciclo=1, ds="VI", bairro="BOA VIAGEM", bairro_area="BOA VIAGEM",
                 id_ovt_cru="BVG1", id_ovt="BVG1", n_ovos=10.0, obs=None,
                 dt_coleta=T("2026-05-01"), dt_leitura=T("2026-05-02"), dt_dig=T("2026-05-03"),
                 dt_envio_ds=T("2026-05-04"), fonte="PLANILHA GERAL OVT 2026"),
            dict(ano=2026, ciclo=1, ds="VI", bairro="BOA VIAGEM", bairro_area="BOA VIAGEM",
                 id_ovt_cru="BVG2", id_ovt="BVG2", n_ovos=25.0, obs=None,
                 dt_coleta=T("2026-05-01"), dt_leitura=T("2026-05-02"), dt_dig=T("2026-05-03"),
                 dt_envio_ds=T("2026-05-04"), fonte="PLANILHA GERAL OVT 2026"),
        ]),
        "leituras_hist": pd.DataFrame(columns=tratamento.COLUNAS_LEITURA),
        # Longitude -30.0 cai fora do Recife e reprova uma das verificações do Write-Audit-Publish
        "geo": pd.DataFrame([
            dict(id_ovt_cru="BVG1", lat_texto="-8.12", lon_texto="-34.90"),
            dict(id_ovt_cru="BVG2", lat_texto="-8.12", lon_texto="-30.00"),
        ]),
        "edl_abas": {
            "DS 6 - TOTAL": [
                ["TIPO PE", "NOME FANTASIA", "LOGRADOURO", "BAIRRO", "COORDENADA", "EDL REAL"],
                ["UBS", "UBS Teste", "Rua Teste", "BOA VIAGEM", "-8.12, -34.90", "2"],
            ]
        },
        "camadas_edl": [],
        "camadas_bairros": [cam_bairros],
        "digital": [],
        "origem": {"fonte": "planilhas", "servidor": None, "extraido_em": "2026-05-05"},
    }
    monkeypatch.setattr(cli, "extrair", lambda fonte_pedida: (bruto, "planilhas"))

    codigo = cli.main(["--fonte", "planilhas", "--forcar", "--sem-externas"])
    assert codigo == 1
    for arq, texto in sentinelas.items():
        assert arq.read_text(encoding="utf-8") == texto

