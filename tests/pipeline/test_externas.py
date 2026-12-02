"""Leitores das fontes externas e análises de contexto, com respostas de exemplo (sem rede)."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pipeline.analise import contexto
from pipeline.extracao import externas

F = Path(__file__).parent / "fixtures"
ler = lambda n: (F / n).read_bytes()


def test_infodengue_uma_linha_por_semana_em_ordem():
    t = externas.ler_infodengue(ler("infodengue_dengue.json"), "dengue")
    assert t.semana.tolist() == [pd.Timestamp(d) for d in ("2026-01-04", "2026-01-11", "2026-01-18")]
    assert t.casos.tolist() == [240, 186, 214]
    assert t.se.tolist() == [202601, 202602, 202603]
    assert (t.doenca == "dengue").all()


def test_infodengue_aceita_data_em_texto():
    t = externas.ler_infodengue(b'[{"data_iniSE": "2026-01-04", "SE": 202601, "casos": 3}]', "zika")
    assert t.semana[0] == pd.Timestamp("2026-01-04") and np.isnan(t.casos_est[0])


def test_openmeteo_historico_e_previsao():
    h = externas.ler_openmeteo(ler("openmeteo_historico.json"), "historico")
    assert h.chuva_mm.tolist()[:2] == [0.0, 12.4] and np.isnan(h.chuva_mm[2])
    p = externas.ler_openmeteo(ler("openmeteo_previsao.json"), "previsao")
    assert p.temp_media.tolist() == [27.0, 27.7]          # sem média na resposta: (máx + mín) / 2


def test_inmet_json_vira_diario_e_dia_incompleto_nao_soma_chuva():
    d = externas.ler_inmet_json(ler("inmet_A301_2026.json"))
    assert d.data.tolist() == [pd.Timestamp("2026-01-04"), pd.Timestamp("2026-01-05")]
    assert d.chuva_mm.tolist() == [0.0, 2.0]               # dia 4 tem 20 horas: ainda vale
    assert d.temp_max.tolist() == [31.2, 31.2] and d.temp_min.tolist() == [23.4, 23.4]


def test_inmet_csv_do_portal():
    d = externas.ler_inmet_csv(ler("INMET_NE_PE_A301_RECIFE_2026.CSV"))
    assert d.chuva_mm[0] == 2.0 and np.isnan(d.chuva_mm[1])  # -9999 é falta
    assert d.temp_max[0] == pytest.approx(30.1)


def test_ibge_so_recife_com_nome_normalizado():
    p = externas.ler_ibge_bairros(ler("ibge_bairros_basico.zip"))
    assert p.bairro.tolist() == ["RECIFE", "BOA VIAGEM", "VARZEA"]
    assert p.populacao.tolist() == [1000, 124000, 70000]
    assert p.area_km2.tolist() == [5.1, 7.5, 22.0]


def test_url_do_inmet_nao_mostra_token():
    assert externas._sem_token("https://x/token/estacao/2024-01-01/2024-12-31/A301/SEGREDO").endswith("/****")


def test_carregar_le_a_pasta_e_soma_ao_manifesto(tmp_path, monkeypatch):
    for n in ("infodengue_dengue.json", "openmeteo_historico.json", "ibge_bairros_basico.zip"):
        destino = tmp_path / n.split("_")[0].replace("openmeteo", "openmeteo") / n
        destino.parent.mkdir(exist_ok=True)
        destino.write_bytes(ler(n))
    monkeypatch.setattr(externas, "DIR_EXTERNAS", tmp_path)
    e = externas.carregar("planilhas")
    assert len(e["casos"]) == 3 and len(e["clima"]) == 3 and len(e["populacao"]) == 3
    assert len(e["digital"]) == 3 and all(len(d["sha256"]) == 64 for d in e["digital"])


# --- Contexto ----------------------------------------------------------------------------------

def test_semana_epidemiologica_comeca_no_domingo():
    s = contexto.inicio_semana_epi(pd.Series(pd.to_datetime(["2026-01-04", "2026-01-07", "2026-01-10"])))
    assert (s == pd.Timestamp("2026-01-04")).all()


def test_defasagem_acha_casos_que_seguem_o_ido():
    semanas = pd.date_range("2025-01-05", periods=40, freq="7D")
    ido = 100 + 50 * np.sin(np.arange(40) / 4)
    s = pd.DataFrame(dict(semana=semanas, ido=ido, examinadas=500,
                          casos_dengue=np.r_[np.zeros(3), ido[:-3]],        # casos = IDO de 3 semanas antes
                          chuva_mm=np.r_[ido[2:], np.zeros(2)]))           # chuva = IDO de 2 semanas depois
    d = contexto.defasagens(s)
    casos = d[d.relacao.str.startswith("casos")].set_index("defasagem_semanas").spearman
    chuva = d[d.relacao.str.startswith("chuva")].set_index("defasagem_semanas").spearman
    assert casos.idxmax() == 3 and casos[3] == 1.0
    assert chuva.idxmax() == 2


def test_por_bairro_calcula_taxa_por_10_mil():
    ranking = pd.DataFrame(dict(posicao=[1], bairro=["BOA VIAGEM"], ds=["VI"], armadilhas=[124], ido=[226.0],
                                pontos_quentes_descobertos=[23]))
    edl = pd.DataFrame(dict(status=["ativa"], bairro=["BOA VIAGEM"], qt_edl=[62.0]))
    pop = pd.DataFrame(dict(bairro=["BOA VIAGEM"], populacao=[124000], area_km2=[7.5]))
    r = contexto.por_bairro(ranking, edl, pop).iloc[0]
    assert r.armadilhas_por_10mil_hab == 10.0 and r.edls_por_10mil_hab == 5.0


def test_infodengue_vazio_retorna_tabela_vazia():
    t = externas.ler_infodengue(b"[]", "zika")
    assert t.empty and "semana" in t.columns


def test_baixar_sem_ibge_nao_consulta_ftp_e_omite_historico_futuro(tmp_path, monkeypatch):
    import datetime as dt
    import json

    monkeypatch.setattr(externas, "DIR_EXTERNAS", tmp_path)
    monkeypatch.setattr(externas, "url_ibge", lambda: (_ for _ in ()).throw(AssertionError("não deveria consultar IBGE")))
    payload = json.dumps({"daily": {"time": ["2026-01-01"], "precipitation_sum": [0.0],
                                    "temperature_2m_mean": [27.0], "temperature_2m_max": [30.0],
                                    "temperature_2m_min": [24.0]}}).encode()
    monkeypatch.setattr(externas, "_get", lambda url, timeout=90: payload)
    hoje = dt.date.today()
    regs = externas.baixar(hoje, hoje, fontes=["openmeteo"])
    assert list(regs.arquivo) == ["openmeteo/openmeteo_previsao.json"]

