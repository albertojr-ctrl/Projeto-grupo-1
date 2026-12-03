"""Testes da geração dos dados do Neon quando o app sobe sem eles.  Rodar: python -m pytest tests/app -q"""

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src" / "app"))

import preparo  # noqa: E402


def _rodar(codigo_python):
    p = preparo.Preparo([sys.executable, "-c", codigo_python])
    p.esperar(60)
    assert not p.rodando
    return p


def test_acompanha_a_etapa_e_o_fim_da_saida():
    p = _rodar("print('[10:00:00] 1 extração: Neon, x'); print('[10:00:01] 6 eficácia (diferença em diferenças)');"
               "print('concluído em 1,0 s')")
    assert p.ok and p.codigo == 0
    assert p.etapa == "etapa 6 de 8, eficácia (diferença em diferenças)"
    assert list(p.saida)[-1] == "concluído em 1,0 s"


def test_falha_do_pipeline_fica_registrada():
    p = _rodar("import sys; print('PUBLICAÇÃO BLOQUEADA'); sys.exit(1)")
    assert not p.ok and p.codigo == 1
    assert "PUBLICAÇÃO BLOQUEADA" in p.saida


def test_comando_que_nao_existe_nao_derruba_o_app():
    p = preparo.Preparo([str(RAIZ / "nao-existe")])
    p.esperar(10)
    assert p.codigo == -1 and not p.ok and len(p.saida) == 1


def test_so_prepara_com_o_neon_configurado(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL_UNPOOLED", raising=False)
    assert not preparo.tem_neon()
    monkeypatch.setenv("DATABASE_URL", "postgresql://u@h/db")
    assert preparo.tem_neon()


def test_o_comando_real_roda_o_pipeline_do_neon(monkeypatch):
    """main.py --fonte neon com um banco que recusa a conexão: o erro do pipeline chega ao app."""
    url = "postgresql://ninguem@127.0.0.1:1/nada"   # porta 1: recusa na hora, nunca o Neon de verdade
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("DATABASE_URL_UNPOOLED", url)
    logs = RAIZ / "logs"
    antes = set(logs.glob("pipeline_*.log")) if logs.exists() else set()
    try:
        p = preparo.Preparo()
        p.esperar(120)
        assert not p.ok
        assert any("Não foi possível ler do Neon" in linha for linha in p.saida)
    finally:
        for arq in set(logs.glob("pipeline_*.log")) - antes:
            arq.unlink()
