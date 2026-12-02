"""Transform: camada Bronze (MongoDB) -> Silver (PySpark), preservando coordenadas brutas."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

import certifi
import pandas as pd
from dotenv import load_dotenv
from prefect import task
from prefect.cache_policies import NO_CACHE
from pymongo import MongoClient
from pyspark.sql import SparkSession, functions as F
from pyspark.sql.types import DateType, LongType, StringType, StructField, StructType

_RAIZ = Path(__file__).resolve().parents[2]
for _arq in (_RAIZ / ".env.local", _RAIZ / ".env"):
    if _arq.exists():
        load_dotenv(_arq, override=False)

# o Spark usa o mesmo Python que está rodando o pipeline (evita erro de worker no Windows)
os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)


def _mongo_uri() -> str:
    uri = os.getenv("MONGODB_uri") or os.getenv("MONGODB_URI")
    if not uri:
        raise RuntimeError("MONGODB_uri não encontrada no ambiente, .env.local ou .env.")
    return uri


def criar_spark() -> SparkSession:
    if not (os.getenv("JAVA_HOME") or shutil.which("java")):
        raise RuntimeError(
            "O PySpark precisa do Java (versão 8, 11 ou 17) instalado. Instale um JDK "
            "(ex.: Temurin 17 em https://adoptium.net) e configure o JAVA_HOME. No Colab o Java já vem pronto."
        )
    spark = (
        SparkSession.builder.appName("ETL-Ovitrampas")
        .master("local[*]")
        # valores inválidos viram nulo em vez de quebrar (igual ao errors="coerce" do pandas)
        .config("spark.sql.ansi.enabled", "false")
        .config("spark.sql.legacy.timeParserPolicy", "CORRECTED")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.showConsoleProgress", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")
    return spark


class Transform:
    """Camada de transformação Bronze (Mongo) -> Silver usando PySpark."""

    def __init__(self, spark: SparkSession | None = None):
        self.client = MongoClient(_mongo_uri(), tlsCAFile=certifi.where())
        self.db_name = "OVITRAMPAS"
        self.spark = spark or criar_spark()

    def ler_bronze(self, collection_name: str) -> pd.DataFrame:
        """Lê a coleção bronze do Mongo e devolve um DataFrame do pandas."""
        docs = self.client[self.db_name][collection_name].find({}, {"_id": 0})
        pdf = pd.DataFrame(list(docs))
        if pdf.empty:
            raise RuntimeError(f"A coleção bronze '{collection_name}' está vazia no MongoDB.")
        return pdf

    read_bronze = ler_bronze  # alias compatível com o enunciado da atividade

    def bronze_para_spark(self, pdf: pd.DataFrame):
        """Converte o DataFrame do bronze em Spark DataFrame com tipos iniciais em texto."""
        pdf = pdf.astype(object).where(pdf.notna(), None)
        linhas = [
            tuple(None if v is None else str(v) for v in linha)
            for linha in pdf.itertuples(index=False, name=None)
        ]
        schema = StructType([StructField(c, StringType(), True) for c in pdf.columns])
        return self.spark.createDataFrame(linhas, schema=schema)

    def para_texto(self, df, colunas):
        for col in colunas:
            df = df.withColumn(col, F.regexp_replace(F.col(col).cast("string"), r"(?U)^\s+|\s+$", ""))
        return df

    def para_maiusculo(self, df, colunas):
        for col in colunas:
            df = df.withColumn(col, F.upper(F.col(col)))
        return df

    def para_inteiro(self, df, colunas):
        for col in colunas:
            df = df.withColumn(col, F.trim(F.col(col)).cast("double").cast(LongType()))
        return df

    def para_decimal(self, df, colunas):
        for col in colunas:
            df = df.withColumn(col, F.trim(F.col(col)).cast("double"))
        return df

    def para_data(self, df, colunas):
        for col in colunas:
            texto = F.trim(F.col(col))
            df = df.withColumn(col, F.coalesce(F.to_date(texto, "yyyy-MM-dd"), F.to_date(texto, "dd/MM/yyyy")))
        return df

    def transform_chuva(self, df):
        """Padroniza e tipa os dados de chuva diária da Open-Meteo em PySpark."""
        renomear = {
            "time": "data",
            "precipitation_sum": "precipitacao_mm",
            "rain_sum": "chuva_mm",
            "precipitation_hours": "horas_precipitacao",
        }
        for orig, novo in renomear.items():
            if orig in df.columns:
                df = df.withColumnRenamed(orig, novo)
        df = self.para_data(df, ["data"])
        df = self.para_decimal(df, ["precipitacao_mm", "chuva_mm", "horas_precipitacao", "latitude", "longitude"])
        df = self.para_texto(df, ["unidade_precipitacao"])
        df = df.withColumn("cidade", F.lit("RECIFE"))
        df = df.dropna(subset=["data", "precipitacao_mm"]).dropDuplicates(["data"]).sort("data")
        return df

    def transform_dengue(self, df):
        """Padroniza e tipa os casos semanais do InfoDengue em PySpark."""
        # data_iniSE chega em milissegundos (epoch) ou texto ISO
        bruto = F.trim(F.col("data_iniSE"))
        epoch_seg = (bruto.cast("double") / F.lit(1000.0)).cast("timestamp")
        df = df.withColumn("semana", F.coalesce(F.to_date(bruto, "yyyy-MM-dd"), F.to_date(epoch_seg)))
        colunas_int = [c for c in ("SE", "casos", "nivel") if c in df.columns]
        colunas_dec = [c for c in ("casos_est", "p_inc100k", "Rt") if c in df.columns]
        df = self.para_inteiro(df, colunas_int)
        df = self.para_decimal(df, colunas_dec)
        renomear = {"SE": "semana_epi", "p_inc100k": "incidencia_100k", "Rt": "rt"}
        for orig, novo in renomear.items():
            if orig in df.columns:
                df = df.withColumnRenamed(orig, novo)
        if "doenca" in df.columns:
            df = self.para_texto(df, ["doenca"])
        selecao = [c for c in ("semana", "semana_epi", "doenca", "casos", "casos_est", "incidencia_100k", "nivel", "rt")
                   if c in df.columns]
        return df.select(*selecao).dropna(subset=["semana"]).dropDuplicates(["semana"]).sort("semana")

    @task(cache_policy=NO_CACHE)
    def transform_to_silver(self, tabela: str):
        """Lê o bronze, transforma com a API de DataFrame do Spark e devolve um DataFrame Spark."""
        df = self.bronze_para_spark(self.ler_bronze(tabela))

        if tabela == "chuva":
            df = self.transform_chuva(df)
            print(f"dados de '{tabela}' transformados em silver (PySpark)! {df.count()} linhas")
            return df

        if tabela == "casos_dengue":
            df = self.transform_dengue(df)
            print(f"dados de '{tabela}' transformados em silver (PySpark)! {df.count()} linhas")
            return df

        df = self.para_texto(df, ["arquivo", "aba", "bairro", "id_ovt", "agente_matricula"])
        df = self.para_maiusculo(df, ["bairro", "id_ovt"])
        df = self.para_inteiro(df, ["linha", "ano", "distrito", "qt"])

        if tabela == "cadastro":
            df = self.para_texto(df, ["endereco"])
            # guarda a coordenada original antes do cast para double: evita perda de 256 armadilhas
            df = df.withColumn("latitude_texto", F.col("latitude")).withColumn(
                "longitude_texto", F.col("longitude")
            )
            df = self.para_texto(df, ["latitude_texto", "longitude_texto"])
            df = self.para_decimal(df, ["latitude", "longitude"])
            df = self.para_data(df, ["data_cadastro"])

        elif tabela == "monitoramento":
            df = self.para_texto(df, ["bairro_area", "tecnico_lab", "observacao"])
            df = self.para_maiusculo(df, ["bairro_area"])
            df = self.para_inteiro(df, ["coluna_ciclo", "ciclo", "numero_ovos"])
            df = self.para_data(
                df,
                [
                    "data_campo",
                    "data_entrega_apoio",
                    "data_entrega_lab",
                    "data_leitura",
                    "data_digitacao",
                    "data_envio_ds",
                ],
            )

        df = df.dropDuplicates()
        print(f"dados de '{tabela}' transformados em silver (PySpark)! {df.count()} linhas")
        return df

    def spark_para_pandas(self, df) -> pd.DataFrame:
        """Converte o DataFrame Spark para pandas mantendo tipos da Silver para carga no Neon."""
        datas = [c.name for c in df.schema.fields if isinstance(c.dataType, DateType)]
        for col in datas:
            df = df.withColumn(col, F.date_format(col, "yyyy-MM-dd"))

        pdf = df.toPandas()
        for col in datas:
            pdf[col] = pd.to_datetime(pdf[col], format="%Y-%m-%d", errors="coerce")
        for campo in df.schema.fields:
            if campo.name in datas:
                continue
            if isinstance(campo.dataType, LongType):
                pdf[campo.name] = pdf[campo.name].astype("Int64")
            elif isinstance(campo.dataType, StringType):
                pdf[campo.name] = pdf[campo.name].astype("string")
        return pdf
