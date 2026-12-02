"""Load: grava dados em JSON, MongoDB Atlas (Bronze), SQLite local e Neon PostgreSQL (Silver)."""

from __future__ import annotations

import io
import json
import os
import re
import sqlite3
from pathlib import Path

import certifi
from dotenv import load_dotenv
from prefect import task
from prefect.cache_policies import NO_CACHE
from pymongo import MongoClient
from sqlalchemy import create_engine

_RAIZ = Path(__file__).resolve().parents[2]
DIR_JSON_BRONZE = _RAIZ / "data" / "processed" / "bronze"
SQLITE_ETL = _RAIZ / "data" / "processed" / "miravec_etl.sqlite"

for _arq in (_RAIZ / ".env.local", _RAIZ / ".env"):
    if _arq.exists():
        load_dotenv(_arq, override=False)


def _mongo_uri() -> str:
    uri = os.getenv("MONGODB_uri") or os.getenv("MONGODB_URI")
    if not uri:
        raise RuntimeError("MONGODB_uri não encontrada no ambiente, .env.local ou .env.")
    return uri


def _neon_sqlalchemy_url() -> str:
    url = os.getenv("DATABASE_URL_UNPOOLED") or os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL não encontrada no ambiente, .env.local ou .env.")
    return re.sub(r"^postgres(ql)?(\+[a-z0-9]+)?://", "postgresql+psycopg://", url.strip())


class Load:
    """Persistência em JSON, MongoDB (Bronze), SQLite local e Neon PostgreSQL (Silver)."""

    def __init__(self):
        self.client = MongoClient(_mongo_uri(), tlsCAFile=certifi.where())
        self.engine = create_engine(_neon_sqlalchemy_url())

    @task(cache_policy=NO_CACHE)
    def load_json(self, nome_doc: str, df, pasta: Path = DIR_JSON_BRONZE) -> Path:
        """Grava uma cópia local em JSON dos registros brutos."""
        pasta.mkdir(parents=True, exist_ok=True)
        destino = pasta / f"{nome_doc}.json"
        registros = df.astype(object).where(df.notna(), None).to_dict("records")
        destino.write_text(json.dumps(registros, ensure_ascii=False, default=str), encoding="utf-8")
        rotulo = destino.relative_to(_RAIZ) if destino.is_relative_to(_RAIZ) else destino
        print(f"{len(registros)} registros salvos em JSON ({rotulo})!")
        return destino

    @task(cache_policy=NO_CACHE)
    def load_mongo(self, df, db_name: str, collection_name: str) -> None:
        """Substitui a coleção Bronze no MongoDB (full refresh)."""
        df = df.astype(object).where(df.notna(), None)
        registros = df.to_dict("records")

        colecao = self.client[db_name][collection_name]
        colecao.delete_many({})
        if registros:
            colecao.insert_many(registros)
        print(f"{len(registros)} registros inseridos na coleção '{collection_name}'!")

    @task(cache_policy=NO_CACHE)
    def load_sqlite(self, df, nome_tabela: str, caminho: Path = SQLITE_ETL) -> Path:
        """Grava a tabela Silver localmente em SQLite."""
        caminho.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(caminho) as con:
            df.to_sql(nome_tabela, con, if_exists="replace", index=False)
        print(f"{len(df)} registros salvos no SQLite local na tabela '{nome_tabela}'!")
        return caminho

    @task(cache_policy=NO_CACHE)
    def load_neon(self, df, nome_tabela: str) -> None:
        """Recria a tabela Silver no Neon e carrega os dados em lote via COPY FROM STDIN."""
        print(f"salvando '{nome_tabela}' no Neon...")
        df.head(0).to_sql(nome_tabela, self.engine, if_exists="replace", index=False)

        buffer = io.StringIO()
        df.to_csv(buffer, index=False, header=False)
        buffer.seek(0)

        conexao = self.engine.raw_connection()
        try:
            cursor = conexao.cursor()
            with cursor.copy(f'COPY "{nome_tabela}" FROM STDIN WITH (FORMAT CSV)') as copy:
                copy.write(buffer.getvalue())
            conexao.commit()
        finally:
            conexao.close()

        print(f"{len(df)} registros salvos no Neon na tabela '{nome_tabela}'!")
