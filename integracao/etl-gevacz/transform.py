import os
import sys
import shutil
import certifi
import pandas as pd
from pymongo import MongoClient
from pyspark.sql import SparkSession, functions as F
from pyspark.sql.types import StructType, StructField, StringType, LongType, DateType

from src.config import mongo_uri

# o Spark usa o mesmo Python que está rodando o pipeline (evita erro de worker no Windows)
os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)


def criar_spark():
    if not (os.getenv("JAVA_HOME") or shutil.which("java")):
        raise RuntimeError(
            "O PySpark precisa do Java (versão 8, 11 ou 17) instalado. Instale um JDK "
            "(ex.: Temurin 17 em https://adoptium.net) e configure o JAVA_HOME. No Colab o Java já vem pronto."
        )
    spark = (
        SparkSession.builder
        .appName("ETL-Ovitrampas")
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


class Transform():
    """Camada de transformação Bronze (Mongo) -> Silver usando PySpark."""

    def __init__(self, spark=None):
        self.client = MongoClient(mongo_uri(), tlsCAFile=certifi.where())
        self.db_name = "OVITRAMPAS"
        self.spark = spark or criar_spark()

    # ------------------------------------------------------------------ leitura
    def ler_bronze(self, collection_name):
        """Lê a coleção bronze do Mongo e devolve um DataFrame do pandas (função original)."""
        docs = self.client[self.db_name][collection_name].find({}, {"_id": 0})
        pdf = pd.DataFrame(list(docs))
        if pdf.empty:
            raise RuntimeError(f"A coleção bronze '{collection_name}' está vazia no MongoDB.")
        return pdf

    read_bronze = ler_bronze  # mesmo método com o nome usado no enunciado

    def bronze_para_spark(self, pdf):
        """Converte o resultado do ler_bronze em DataFrame do Spark com spark.createDataFrame.

        O bronze guarda tudo como veio do CSV, então cada coluna pode ter tipos misturados
        (número, texto, None). Para o Spark não errar na inferência, tudo entra como texto
        e a tipagem é feita depois, nas funções abaixo.
        """
        pdf = pdf.astype(object).where(pdf.notna(), None)
        linhas = [
            tuple(None if v is None else str(v) for v in linha)
            for linha in pdf.itertuples(index=False, name=None)
        ]
        schema = StructType([StructField(c, StringType(), True) for c in pdf.columns])
        return self.spark.createDataFrame(linhas, schema=schema)

    # ------------------------------------------------------------- conversões
    def para_texto(self, df, colunas):
        # remove espaços, tabs e quebras de linha das pontas (igual ao str.strip do pandas)
        for col in colunas:
            df = df.withColumn(col, F.regexp_replace(F.col(col).cast("string"), r"(?U)^\s+|\s+$", ""))
        return df

    def para_maiusculo(self, df, colunas):
        for col in colunas:
            df = df.withColumn(col, F.upper(F.col(col)))
        return df

    def para_inteiro(self, df, colunas):
        # passa por double para aceitar "2024.0"; o que não for número vira nulo
        for col in colunas:
            df = df.withColumn(col, F.trim(F.col(col)).cast("double").cast(LongType()))
        return df

    def para_decimal(self, df, colunas):
        for col in colunas:
            df = df.withColumn(col, F.trim(F.col(col)).cast("double"))
        return df

    def para_data(self, df, colunas):
        # datas no formato AAAA-MM-DD; o que estiver errado vira nulo
        for col in colunas:
            df = df.withColumn(col, F.to_date(F.trim(F.col(col)), "yyyy-MM-dd"))
        return df

    # --------------------------------------------------------------- pipeline
    def transform_to_silver(self, tabela):
        """Lê o bronze, transforma com a API de DataFrame do Spark e devolve um DataFrame Spark."""
        df = self.bronze_para_spark(self.ler_bronze(tabela))

        # colunas que existem nas duas tabelas
        df = self.para_texto(df, ["arquivo", "aba", "bairro", "id_ovt", "agente_matricula"])
        df = self.para_maiusculo(df, ["bairro", "id_ovt"])
        df = self.para_inteiro(df, ["linha", "ano", "distrito", "qt"])

        if tabela == "cadastro":
            df = self.para_texto(df, ["endereco"])
            # guarda a coordenada como veio da planilha antes de converter: valores
            # como "8. 0194858" ou "-8067246" viram nulo no cast para double, e o
            # pipeline MIRAVEC sabe convertê-los a partir do texto
            df = df.withColumn("latitude_texto", F.col("latitude")) \
                   .withColumn("longitude_texto", F.col("longitude"))
            df = self.para_texto(df, ["latitude_texto", "longitude_texto"])
            df = self.para_decimal(df, ["latitude", "longitude"])
            df = self.para_data(df, ["data_cadastro"])

        elif tabela == "monitoramento":
            df = self.para_texto(df, ["bairro_area", "tecnico_lab", "observacao"])
            df = self.para_maiusculo(df, ["bairro_area"])
            df = self.para_inteiro(df, ["coluna_ciclo", "ciclo", "numero_ovos"])
            df = self.para_data(df, ["data_campo", "data_entrega_apoio", "data_entrega_lab",
                                     "data_leitura", "data_digitacao", "data_envio_ds"])

        df = df.dropDuplicates()
        print(f"dados de '{tabela}' transformados em silver (PySpark)! {df.count()} linhas")
        return df

    def spark_para_pandas(self, df):
        """Converte o DataFrame Spark para pandas mantendo os tipos da Silver
        (inteiros continuam inteiros mesmo com nulos), para o Load.load_neon gravar
        na mesma tabela de antes."""
        # datas vão como texto AAAA-MM-DD (evita problemas de fuso horário e de datas
        # fora do intervalo do pandas, ex.: "3036-05-21" digitado errado)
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
