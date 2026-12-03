"""Gera a cópia pública do banco analítico, a que o app lê no Streamlit Cloud.

    python -m pipeline.publicar
    docker compose run --rm pipeline python -m pipeline.publicar      (no Docker)

O banco do pipeline (data/processed/miravec.sqlite) fica fora do git, e o
Streamlit Cloud só enxerga o que está no GitHub. Por isso o app publicado lê
uma cópia em data/publico/, sem nenhuma coluna de endereço. É a mesma regra do
app HTML no GitHub Pages: o local aparece, o logradouro não.

Rode depois do pipeline, na máquina que tem os shapefiles: sem eles a
cobertura e a eficácia mudam, e a cópia publicaria números diferentes.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import sys

from .config import ARQ_BANCO, DIR_MAPA, RAIZ

DIR_PUBLICO = RAIZ / "data" / "publico"
ARQ_PUBLICO = DIR_PUBLICO / "miravec.sqlite"
GEOJSON_BAIRROS = "bairros.geojson"

# Coluna cujo nome bate aqui não vai para a cópia pública.
COLUNA_PRIVADA = re.compile(
    r"logradouro|endere[cç]o|^end$|^end_|^rua$|^cep$|complemento|telefone|^cpf$|e?mail|morador",
    re.I)
# Texto que lembra endereço: não remove (são nomes de instituição, como
# "Procuradoria R. da República"), só lista para alguém conferir.
PARECE_ENDERECO = re.compile(
    r"\b(RUA|R\.|AV\.?|AVENIDA|TRAVESSA|TV\.?|ESTRADA|PRA[CÇ]A|ALAMEDA|BECO)\s+[A-ZÀ-Ú0-9]", re.I)
LIMITE_MB = 95          # o GitHub recusa arquivo acima de 100 MB


def _tabelas(con: sqlite3.Connection) -> list[str]:
    return [t for (t,) in con.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def _colunas(con: sqlite3.Connection, tabela: str) -> list[str]:
    return [c[1] for c in con.execute(f'PRAGMA table_info("{tabela}")')]


def remover_colunas_privadas(con: sqlite3.Connection) -> list[str]:
    """Apaga as colunas de endereço e devolve 'tabela.coluna' de cada uma."""
    removidas = []
    for t in _tabelas(con):
        for c in _colunas(con, t):
            if COLUNA_PRIVADA.search(c):
                # índice que usa a coluna impede o DROP COLUMN; sai junto
                for (ix,) in con.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = ? AND sql LIKE ?",
                        (t, f"%{c}%")).fetchall():
                    con.execute(f'DROP INDEX "{ix}"')
                con.execute(f'ALTER TABLE "{t}" DROP COLUMN "{c}"')
                removidas.append(f"{t}.{c}")
    return removidas


def textos_para_conferir(con: sqlite3.Connection, n: int = 5) -> dict[str, list[str]]:
    achados = {}
    for t in _tabelas(con):
        for c in _colunas(con, t):
            valores = [v for (v,) in con.execute(f'SELECT DISTINCT "{c}" FROM "{t}" WHERE "{c}" IS NOT NULL')
                       if isinstance(v, str) and PARECE_ENDERECO.search(v)]
            if valores:
                achados[f"{t}.{c}"] = valores[:n] + ([f"... e mais {len(valores) - n}"] if len(valores) > n else [])
    return achados


def publicar_geojson() -> str | None:
    """Os contornos dos bairros orientam o mapa. Copia tirando propriedades de endereço."""
    origem = DIR_MAPA / GEOJSON_BAIRROS
    if not origem.exists():
        return None
    g = json.loads(origem.read_text(encoding="utf-8"))
    for f in g.get("features", []):
        props = f.get("properties") or {}
        f["properties"] = {k: v for k, v in props.items() if not COLUNA_PRIVADA.search(k)}
    destino = DIR_PUBLICO / "mapa" / GEOJSON_BAIRROS
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")
    return f"{len(g.get('features', []))} bairros"


def _tem_contornos() -> bool:
    arq = DIR_MAPA / GEOJSON_BAIRROS
    if not arq.exists():
        return False
    return bool(json.loads(arq.read_text(encoding="utf-8")).get("features"))


def main() -> int:
    if not _tem_contornos() and "--mesmo-sem-shapefile" not in sys.argv:
        print("ERRO: o pipeline rodou sem os shapefiles (o mapa saiu sem os contornos dos bairros).\n"
              "Sem eles a cobertura e a eficácia saem diferentes, e a cópia publicaria números\n"
              "que não batem com os do relatório. Rode na máquina que tem os shapefiles.")
        return 1
    if not ARQ_BANCO.exists():
        print(f"Falta {ARQ_BANCO.relative_to(RAIZ)}. Rode o pipeline antes: python -m pipeline")
        return 1
    DIR_PUBLICO.mkdir(parents=True, exist_ok=True)
    tmp = ARQ_PUBLICO.with_suffix(".sqlite.tmp")
    if tmp.exists():
        tmp.unlink()

    # backup do SQLite em vez de copiar o arquivo: sai consistente mesmo com o app aberto
    with sqlite3.connect(ARQ_BANCO) as origem, sqlite3.connect(tmp) as copia:
        origem.backup(copia)
    con = sqlite3.connect(tmp)
    try:
        removidas = remover_colunas_privadas(con)
        con.commit()
        sobrou = [f"{t}.{c}" for t in _tabelas(con) for c in _colunas(con, t) if COLUNA_PRIVADA.search(c)]
        if sobrou:
            print(f"ERRO: ainda há coluna de endereço: {sobrou}")
            return 1
        conferir = textos_para_conferir(con)
        con.execute("VACUUM")
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        ef = con.execute("SELECT n_coortes, raio_m, efeito_ido FROM eficacia_resumo LIMIT 1").fetchone() \
            if "eficacia_resumo" in _tabelas(con) else None
        n_tabelas = len(_tabelas(con))
    finally:
        con.close()

    mb = tmp.stat().st_size / 1e6
    if mb > LIMITE_MB:
        tmp.unlink()
        print(f"ERRO: a cópia tem {mb:.1f} MB e o GitHub recusa acima de 100 MB.")
        return 1
    os.replace(tmp, ARQ_PUBLICO)
    geo = publicar_geojson()

    print(f"Cópia pública: {ARQ_PUBLICO.relative_to(RAIZ)}  ({mb:.1f} MB, {n_tabelas} tabelas)")
    print(f"Colunas removidas: {', '.join(removidas) or 'nenhuma'}")
    print(f"Contornos dos bairros: {geo or 'não encontrados (o mapa sai sem eles)'}")
    if ef:
        print(f"Eficácia: {ef[0]} coortes, raio de {ef[1]:.0f} m, efeito no IDO de {ef[2] * 100:+.1f}%")
    if conferir:
        print("Nomes de local que lembram endereço (ficaram; confira se são instituições):")
        for onde, ex in conferir.items():
            print(f"  {onde}: {ex}")
    print("\nPara publicar:\n  git add data/publico\n  git commit -m \"Atualiza a cópia pública do banco\"\n  git push")
    return 0


if __name__ == "__main__":
    sys.exit(main())
