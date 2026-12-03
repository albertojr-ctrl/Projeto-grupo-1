"""A copia publica do banco nao leva endereco.  Rodar: python -m pytest tests/pipeline -q"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from pipeline import publicar  # noqa: E402


def test_remove_colunas_de_endereco_e_mantem_o_resto(tmp_path):
    con = sqlite3.connect(tmp_path / "b.sqlite")
    con.execute("CREATE TABLE pontos_edl (id_edl TEXT, nome_pe TEXT, logradouro TEXT, lat REAL)")
    con.execute("CREATE INDEX ix_log ON pontos_edl (logradouro)")
    con.execute("CREATE TABLE leituras (id_ovt TEXT, n_ovos INTEGER, endereco_morador TEXT)")
    con.execute("INSERT INTO pontos_edl VALUES ('DS1-001', 'Cemitério', 'Rua X, 10', -8.05)")
    removidas = publicar.remover_colunas_privadas(con)
    assert sorted(removidas) == ["leituras.endereco_morador", "pontos_edl.logradouro"]
    assert publicar._colunas(con, "pontos_edl") == ["id_edl", "nome_pe", "lat"]
    assert con.execute("SELECT nome_pe, lat FROM pontos_edl").fetchone() == ("Cemitério", -8.05)


def test_lista_nome_que_parece_endereco_sem_apagar(tmp_path):
    con = sqlite3.connect(tmp_path / "b.sqlite")
    con.execute("CREATE TABLE pontos_edl (nome_pe TEXT)")
    con.executemany("INSERT INTO pontos_edl VALUES (?)", [("Procuradoria R. da República",), ("Cemitério",)])
    achados = publicar.textos_para_conferir(con)
    assert achados == {"pontos_edl.nome_pe": ["Procuradoria R. da República"]}
    assert con.execute("SELECT count(*) FROM pontos_edl").fetchone()[0] == 2
