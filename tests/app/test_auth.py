"""Testes do login e dos perfis do app.  Rodar: python -m pytest tests/app -q"""

import sys
from pathlib import Path

import pandas as pd
import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "app"))

import auth  # noqa: E402
import dados  # noqa: E402
from armazenamento import Armazenamento  # noqa: E402


@pytest.fixture
def banco(tmp_path):
    return Armazenamento(url="", caminho_sqlite=tmp_path / "app.sqlite")


def test_senha_guardada_so_como_hash(banco):
    auth.criar_usuario(banco, "a@x.org", "Ana", "gestor", senha="segredo123")
    r = banco.consultar("SELECT senha_hash FROM miravec_usuarios")[0]
    assert "segredo123" not in r["senha_hash"] and r["senha_hash"].startswith("$2b$12$")


def test_login_certo_errado_e_email_inexistente(banco):
    auth.criar_usuario(banco, "Ana@X.org ", "Ana", "gestor", senha="segredo123")
    u = auth.entrar(banco, "ana@x.org", "segredo123")
    assert u.perfil == "gestor" and u.trocar_senha
    with pytest.raises(auth.ErroLogin) as e1:
        auth.entrar(banco, "ana@x.org", "errada123")
    with pytest.raises(auth.ErroLogin) as e2:
        auth.entrar(banco, "ninguem@x.org", "errada123")
    assert str(e1.value) == str(e2.value)          # nao revela quem tem conta


def test_bloqueio_depois_de_cinco_falhas(banco):
    auth.criar_usuario(banco, "a@x.org", "Ana", "gestor", senha="segredo123")
    for _ in range(auth.TENTATIVAS_MAX):
        with pytest.raises(auth.ErroLogin):
            auth.entrar(banco, "a@x.org", "errada123")
    with pytest.raises(auth.ErroLogin, match="Muitas tentativas"):
        auth.entrar(banco, "a@x.org", "segredo123")   # nem a senha certa entra


def test_usuario_desativado_nao_entra_e_cai_da_sessao(banco):
    auth.criar_usuario(banco, "a@x.org", "Ana", "agente", bairros=["BOA VIAGEM"], senha="segredo123")
    auth.definir_ativo(banco, "a@x.org", False)
    with pytest.raises(auth.ErroLogin):
        auth.entrar(banco, "a@x.org", "segredo123")
    assert auth.recarregar(banco, "a@x.org") is None


def test_troca_de_senha(banco):
    auth.criar_usuario(banco, "a@x.org", "Ana", "gestor", senha="provisoria1")
    with pytest.raises(auth.ErroLogin):
        auth.trocar_senha(banco, "a@x.org", "provisoria1", "curta")
    with pytest.raises(auth.ErroLogin):
        auth.trocar_senha(banco, "a@x.org", "errada", "minhaSenha9")
    auth.trocar_senha(banco, "a@x.org", "provisoria1", "minhaSenha9")
    u = auth.entrar(banco, "a@x.org", "minhaSenha9")
    assert not u.trocar_senha


def test_regras_de_cada_perfil(banco):
    with pytest.raises(ValueError):
        auth.criar_usuario(banco, "g@x.org", "Gil", "gerente_ds")            # sem distrito
    with pytest.raises(ValueError):
        auth.criar_usuario(banco, "c@x.org", "Cris", "agente")                # sem bairro
    with pytest.raises(ValueError):
        auth.criar_usuario(banco, "z@x.org", "Zé", "administrador")          # perfil inexistente
    auth.criar_usuario(banco, "g@x.org", "Gil", "gerente_ds", ds="VI")
    with pytest.raises(ValueError, match="Já existe"):
        auth.criar_usuario(banco, "G@x.org", "Gil", "gerente_ds", ds="VI")


def test_paginas_por_perfil():
    agente = auth.Usuario("c@x.org", "Cris", "agente", bairros=("BOA VIAGEM",))
    gerente = auth.Usuario("g@x.org", "Gil", "gerente_ds", ds="VI")
    gestor = auth.Usuario("a@x.org", "Ana", "gestor")
    assert auth.pode_ver(gestor, "usuarios")
    assert not auth.pode_ver(gerente, "usuarios") and not auth.pode_ver(agente, "usuarios")
    assert not auth.pode_ver(agente, "instalar") and auth.pode_ver(agente, "area")
    assert not auth.pode_ver(gestor, "area")
    assert all(auth.pode_ver(u, "assistente") for u in (gestor, gerente, agente))


def test_recorte_dos_dados():
    df = pd.DataFrame({"ds": ["VI", "VI", "I"], "bairro": ["BOA VIAGEM", "PINA", "RECIFE ANTIGO"]})
    agente = auth.Usuario("c@x.org", "Cris", "agente", bairros=("BOA VIAGEM",))
    gerente = auth.Usuario("g@x.org", "Gil", "gerente_ds", ds="VI")
    gestor = auth.Usuario("a@x.org", "Ana", "gestor")
    assert dados.recortar(df, gestor).shape[0] == 3
    assert set(dados.recortar(df, gerente).bairro) == {"BOA VIAGEM", "PINA"}
    assert list(dados.recortar(df, agente).bairro) == ["BOA VIAGEM"]
    assert dados.recortar(df, auth.Usuario("x@x.org", "X", "agente")).empty   # agente sem bairro: nada


@pytest.mark.skipif(not dados.BANCO_PIPELINE.exists(), reason="precisa do pipeline rodado")
def test_dados_reais_respeitam_o_recorte():
    agente = auth.Usuario("c@x.org", "Cris", "agente", bairros=("BOA VIAGEM",))
    gerente = auth.Usuario("g@x.org", "Gil", "gerente_ds", ds="VI")
    area = dados.armadilhas_da_area(agente)
    assert len(area) > 0 and set(area.bairro) == {"BOA VIAGEM"}
    assert set(dados.onde_instalar(gerente)["DS"]) <= {"VI"}
    assert set(dados.pendencias(gerente).ds) <= {"VI"}
    assert set(dados.pontos_do_mapa(gerente).ds) == {"VI"}
    assert set(dados.pontos_do_mapa(agente).bairro) == {"BOA VIAGEM"}
    assert set(dados.grade_calor(gerente).get("ds", [])) <= {"VI"}
    assert set(dados.contexto_bairro(gerente).get("ds", [])) <= {"VI"}


def test_mapa_e_contexto_estao_nos_perfis_certos():
    agente = auth.Usuario("c@x.org", "Cris", "agente", bairros=("BOA VIAGEM",))
    assert auth.pode_ver(agente, "mapa") and not auth.pode_ver(agente, "contexto")
    assert auth.pode_ver(auth.Usuario("g@x.org", "Gil", "gerente_ds", ds="VI"), "contexto")


def test_situacao_da_leitura():
    l = pd.DataFrame({"obs": [None, float("nan"), "E", "REC-2026", None], "n_ovos": [10, 0, None, 5, None]})
    assert list(dados.situacao(l)) == ["lida", "lida", "extraviada", "palheta recuperada", "sem contagem"]


@pytest.mark.skipif(not __import__("os").environ.get("MIRAVEC_TESTE_PG"),
                    reason="defina MIRAVEC_TESTE_PG com a URL de um Postgres de teste")
def test_bloqueio_no_postgres():
    import os
    b = Armazenamento(url=os.environ["MIRAVEC_TESTE_PG"])
    b.executar("DELETE FROM miravec_acessos WHERE email = ?", ("pg@x.org",))
    b.executar("DELETE FROM miravec_usuarios WHERE email = ?", ("pg@x.org",))
    auth.criar_usuario(b, "pg@x.org", "Pg", "gestor", senha="segredo123")
    auth.entrar(b, "pg@x.org", "segredo123")
    for _ in range(auth.TENTATIVAS_MAX):        # no mesmo segundo do sucesso
        with pytest.raises(auth.ErroLogin):
            auth.entrar(b, "pg@x.org", "errada123")
    with pytest.raises(auth.ErroLogin, match="Muitas tentativas"):
        auth.entrar(b, "pg@x.org", "segredo123")


def test_armazenamento_normaliza_url_sqlalchemy(monkeypatch):
    import psycopg

    urls = []

    class _ConFake:
        def execute(self, sql, params=()): pass
        def commit(self): pass
        def rollback(self): pass
        def close(self): pass

    def _conectar_fake(url, **kwargs):
        urls.append(url)
        return _ConFake()

    monkeypatch.setattr(psycopg, "connect", _conectar_fake)
    b = Armazenamento(url="postgresql+psycopg://u:s@host/neondb")
    assert b.url == "postgresql://u:s@host/neondb"
    assert urls == ["postgresql://u:s@host/neondb"]



# --- Modo visitante -------------------------------------------------------------

def test_visitante_entra_nas_tres_perspectivas_sem_gravar_nada(banco, monkeypatch):
    monkeypatch.delenv("MIRAVEC_DEMO", raising=False)
    for perfil, (_, _, ds, bairros) in auth.PERSPECTIVAS_VISITANTE.items():
        u = auth.entrar_visitante(perfil)
        assert u.visitante and u.perfil == perfil and u.ds == ds and u.bairros == bairros
        assert u.email == auth.EMAIL_VISITANTE and not u.trocar_senha
    # sem conta: nem usuario criado, nem acesso registrado
    assert not banco.consultar("SELECT 1 FROM miravec_usuarios")
    assert not banco.consultar("SELECT 1 FROM miravec_acessos")


def test_visitante_desligado_ou_perspectiva_inventada(monkeypatch):
    monkeypatch.setenv("MIRAVEC_DEMO", "0")
    with pytest.raises(auth.ErroLogin):
        auth.entrar_visitante("gestor")
    monkeypatch.setenv("MIRAVEC_DEMO", "1")
    with pytest.raises(auth.ErroLogin):
        auth.entrar_visitante("administrador")


def test_visitante_nao_ve_a_pagina_de_usuarios(monkeypatch):
    monkeypatch.delenv("MIRAVEC_DEMO", raising=False)
    gestor = auth.entrar_visitante("gestor")
    assert not auth.pode_ver(gestor, "usuarios") and "usuarios" not in auth.paginas(gestor)
    assert auth.pode_ver(gestor, "mapa") and auth.pode_ver(gestor, "assistente")
    assert auth.paginas(auth.entrar_visitante("agente")) == auth.PAGINAS_POR_PERFIL["agente"]
    # quem tem conta de gestor continua vendo
    assert auth.pode_ver(auth.Usuario("a@x.org", "Ana", "gestor"), "usuarios")


def test_contas_demo_nao_podem_ser_trancadas(banco):
    # as contas de criar_usuarios.py --demo sao compartilhadas: ninguem as tranca
    email, nome, perfil, ds, bairros = auth.CONTAS_DEMO[0]
    auth.criar_usuario(banco, email, nome, perfil, ds, bairros, senha="segredo123")
    with pytest.raises(auth.ErroLogin):
        auth.trocar_senha(banco, email, "segredo123", "outraSenha123")
    with pytest.raises(auth.ContaDeDemonstracao):
        auth.redefinir_senha(banco, email)
    with pytest.raises(auth.ContaDeDemonstracao):
        auth.definir_ativo(banco, email, False)
    assert auth.entrar(banco, email, "segredo123").email == email


def test_cota_do_assistente_e_compartilhada_entre_visitantes(banco, monkeypatch):
    monkeypatch.delenv("MIRAVEC_DEMO", raising=False)
    monkeypatch.delenv("MIRAVEC_IA_LIMITE_VISITANTE", raising=False)
    monkeypatch.setenv("MIRAVEC_IA_LIMITE_DIA", "0")          # contas sem limite...
    gestor, agente = auth.entrar_visitante("gestor"), auth.entrar_visitante("agente")
    assert auth.limite_ia(gestor) == auth.LIMITE_IA_VISITANTE_PADRAO   # ...mas visitante tem
    assert auth.limite_ia(auth.Usuario("a@x.org", "Ana", "gestor")) == 0
    auth.registrar_uso_ia(banco, gestor.email)
    auth.registrar_uso_ia(banco, agente.email)
    assert auth.uso_ia_hoje(banco, auth.EMAIL_VISITANTE) == 2           # uma cota so, somada
    monkeypatch.setenv("MIRAVEC_IA_LIMITE_VISITANTE", "0")             # zero desliga, nao libera
    assert not auth.ia_liberada(gestor)
    assert auth.ia_liberada(auth.Usuario("a@x.org", "Ana", "gestor"))


def _banco_do_mapa(tmp_path):
    import sqlite3
    arq = tmp_path / "miravec.sqlite"
    with sqlite3.connect(arq) as con:
        pd.DataFrame({"id": ["BVG1", "REC1", "E1"], "tipo": ["ovitrampa", "ovitrampa", "EDL"],
                      "ds": ["VI", "I", "VI"], "bairro": ["BOA VIAGEM", "RECIFE", "BOA VIAGEM"],
                      "lat": [-8.123456, -8.061234, -8.125001], "lon": [-34.901234, -34.871111, -34.899999],
                      "ido": [300.0, 50.0, None], "classe_ordem": [4, 1, 5], "classe": ["q4", "q1", "EDL"],
                      "prioridade": ["sim", "nao", None]}).to_sql("pontos_mapa", con, index=False)
        pd.DataFrame({"id_ovt": ["BVG1", "REC1"], "dist_edl_m": [612.4, 90.0],
                      "edl_oculta_no_bairro": [0, 0]}).to_sql("cobertura", con, index=False)
        pd.DataFrame({"id_edl": ["E1"], "ds": ["VI"], "bairro": ["BOA VIAGEM"], "nome_pe": ["Mercado"],
                      "tipo_pe": ["COMERCIO"], "qt_edl": [2], "status": ["ativa"], "data_instalacao": [None],
                      "coord_fonte": ["planilha"], "lat": [-8.125001], "lon": [-34.899999],
                      "logradouro": ["Rua X, 10"]}).to_sql("pontos_edl", con, index=False)
        pd.DataFrame({"ds": ["VI"], "bairro": ["BOA VIAGEM"], "id_ovt": ["BVG1"], "ano": [2026], "ciclo": [1],
                      "n_ovos": [300], "obs": [None], "dt_coleta": ["2026-07-01"]}).to_sql("leituras", con, index=False)
    return arq


def test_visitante_ve_armadilhas_em_posicao_aproximada(tmp_path, monkeypatch):
    monkeypatch.delenv("MIRAVEC_DEMO", raising=False)
    monkeypatch.setattr(dados, "BANCO_PIPELINE", _banco_do_mapa(tmp_path))
    real = auth.Usuario("a@x.org", "Ana", "gestor")
    ovt_real, edl_real = dados.mapa_interativo(real)
    ovt, edl = dados.mapa_interativo(auth.entrar_visitante("gestor"))
    g = dados.GRADE_VISITANTE_GRAUS
    for df_v, df_r in ((ovt, ovt_real), (edl, edl_real)):
        assert (df_v.lat != df_r.lat).all() and (df_v.lon != df_r.lon).all()
        assert ((df_v.lat - df_r.lat).abs() <= g / 2).all() and ((df_v.lon - df_r.lon).abs() <= g / 2).all()
        # o centro da celula: o mesmo para qualquer ponto dentro dela
        assert ((df_v.lat / g - 0.5).round(6) % 1 == 0).all()
    # a distancia ate a EDL vem do pipeline, com a posicao real
    assert list(ovt.dist_edl_m) == list(ovt_real.dist_edl_m)


def test_visitante_nao_recebe_link_nem_coordenada_nem_exemplo_sensivel(tmp_path, monkeypatch):
    monkeypatch.delenv("MIRAVEC_DEMO", raising=False)
    monkeypatch.setattr(dados, "BANCO_PIPELINE", _banco_do_mapa(tmp_path))
    agente_real = auth.Usuario("c@x.org", "Cris", "agente", ds="VI", bairros=("BOA VIAGEM",))
    agente_vis = auth.entrar_visitante("agente")
    assert "mapa" in dados.armadilhas_da_area(agente_real).columns
    assert "mapa" not in dados.armadilhas_da_area(agente_vis).columns
    assert {"lat", "lon"} <= set(dados.cadastro_edl(agente_real).columns)
    assert not {"lat", "lon", "logradouro"} & set(dados.cadastro_edl(agente_vis).columns)
    for tabela in dados.AUDITORIA_SEM_EXEMPLOS_PARA_VISITANTE:
        assert dados.auditoria_exemplos(tabela, auth.entrar_visitante("gestor")).empty


def test_auditoria_da_pagina_qualidade_respeita_o_recorte(tmp_path, monkeypatch):
    import sqlite3
    arq = tmp_path / "miravec.sqlite"
    with sqlite3.connect(arq) as con:
        pd.DataFrame({"id_ovt": ["BVG1", "BVG1", "PIN1", "REC1"], "ds": ["VI", "VI", "VI", "I"],
                      "bairro": ["BOA VIAGEM", "BOA VIAGEM", "PINA", "RECIFE"]}).to_sql("leituras", con, index=False)
        pd.DataFrame({"id_ovt": ["BVG1", "PIN1", "REC1", "SEM9"], "valor_original": ["a", "b", "c", "d"],
                      "regra": "r"}).to_sql("auditoria_coordenadas_ovt", con, index=False)
        pd.DataFrame({"fonte": "leituras", "valor_original": ["bvg 1", "rec 1"], "valor_tratado": ["BVG1", "REC1"],
                      "regra": "r"}).to_sql("auditoria_chaves_ovt", con, index=False)
        pd.DataFrame({"id_edl": ["DS6-001", "DS1-001"], "ds": ["VI", "I"], "nome": ["x", "y"]}).to_sql(
            "auditoria_edl", con, index=False)
    monkeypatch.setattr(dados, "BANCO_PIPELINE", arq)
    gestor = auth.Usuario("a@x.org", "Ana", "gestor")
    gerente = auth.Usuario("g@x.org", "Gil", "gerente_ds", ds="VI")
    agente = auth.Usuario("c@x.org", "Cris", "agente", bairros=("BOA VIAGEM",))

    contagem = lambda u: dict(zip(dados.auditoria_resumo(u).tabela, dados.auditoria_resumo(u).Valores))
    assert contagem(gestor) == {"auditoria_coordenadas_ovt": 4, "auditoria_chaves_ovt": 2, "auditoria_edl": 2}
    assert contagem(gerente) == {"auditoria_coordenadas_ovt": 2, "auditoria_chaves_ovt": 1, "auditoria_edl": 1}
    assert set(dados.auditoria_exemplos("auditoria_coordenadas_ovt", gerente).id_ovt) == {"BVG1", "PIN1"}
    assert list(dados.auditoria_exemplos("auditoria_chaves_ovt", gerente).valor_tratado) == ["BVG1"]
    assert list(dados.auditoria_exemplos("auditoria_edl", gerente).ds) == ["VI"]
    assert list(dados.auditoria_exemplos("auditoria_coordenadas_ovt", agente).id_ovt) == ["BVG1"]
    assert dados.auditoria_exemplos("auditoria_edl", agente).empty
    assert len(dados.auditoria_exemplos("auditoria_coordenadas_ovt", gestor, n=2)) == 2
    with pytest.raises(ValueError):
        dados.auditoria_exemplos("miravec_usuarios", gestor)


def test_cota_diaria_assistente_ia_e_bloqueio_nao_se_misturam(banco, monkeypatch):
    monkeypatch.delenv("MIRAVEC_IA_LIMITE_DIA", raising=False)
    assert auth.limite_ia_dia() == auth.LIMITE_IA_DIA_PADRAO
    monkeypatch.setenv("MIRAVEC_IA_LIMITE_DIA", "5")
    assert auth.limite_ia_dia() == 5
    monkeypatch.setenv("MIRAVEC_IA_LIMITE_DIA", "0")
    assert auth.limite_ia_dia() == 0
    monkeypatch.setenv("MIRAVEC_IA_LIMITE_DIA", "invalido")
    assert auth.limite_ia_dia() == auth.LIMITE_IA_DIA_PADRAO

    banco.executar(
        "INSERT INTO miravec_acessos VALUES (?, ?, ?)",
        ("ana@x.org", "2020-01-01T12:00:00.000000Z", auth.EVENTO_IA),
    )
    auth.registrar_uso_ia(banco, "Ana@X.org ")
    auth.registrar_uso_ia(banco, "ana@x.org")
    assert auth.uso_ia_hoje(banco, "ana@x.org") == 2
    assert auth.uso_ia_hoje(banco, "gil@x.org") == 0

    auth.criar_usuario(banco, "ana@x.org", "Ana", "gestor", senha="segredo123")
    for _ in range(4):
        with pytest.raises(auth.ErroLogin):
            auth.entrar(banco, "ana@x.org", "errada123")
    for _ in range(6):
        auth.registrar_uso_ia(banco, "ana@x.org")
    assert not auth.bloqueado(banco, "ana@x.org")
    with pytest.raises(auth.ErroLogin):
        auth.entrar(banco, "ana@x.org", "errada123")
    assert auth.bloqueado(banco, "ana@x.org")


def test_ler_env_local_carrega_demo_e_limite_ia(tmp_path, monkeypatch):
    import os
    import armazenamento

    (tmp_path / ".env.local").write_text('MIRAVEC_DEMO="0"\nMIRAVEC_IA_LIMITE_DIA="15"\n', encoding="utf-8")
    monkeypatch.setattr(armazenamento, "RAIZ", tmp_path)
    monkeypatch.delenv("MIRAVEC_DEMO", raising=False)
    monkeypatch.delenv("MIRAVEC_IA_LIMITE_DIA", raising=False)
    armazenamento.ler_env_local()
    assert os.environ["MIRAVEC_DEMO"] == "0"
    assert os.environ["MIRAVEC_IA_LIMITE_DIA"] == "15"
