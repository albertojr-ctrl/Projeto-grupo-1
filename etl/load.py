"""Load: grava dados brutos no MongoDB Atlas (Bronze) e Silver no Neon (PostgreSQL)."""

from __future__ import annotations

import io
import os
import re
from pathlib import Path

import certifi
from dotenv import load_dotenv
from prefect import task
from prefect.cache_policies import NO_CACHE
from pymongo import MongoClient
from sqlalchemy import create_engine

_RAIZ = Path(__file__).resolve().parent.parent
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
    """Persistência nas camadas Bronze (MongoDB) e Silver (Neon PostgreSQL)."""

    def __init__(self):
        self.client = MongoClient(_mongo_uri(), tlsCAFile=certifi.where())
        self.engine = create_engine(_neon_sqlalchemy_url())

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
