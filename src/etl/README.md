# Camada 1 — ETL Bronze → Silver (`src/etl/`)

Pipeline de ingestão e tipagem (**Prefect + MongoDB Atlas + PySpark + SQLite + Neon PostgreSQL**)
adaptado ao domínio da GEVACZ Recife.

## Camadas e responsabilidades

| Camada | Arquivo | Responsabilidade |
|---|---|---|
| **Extract** | `src/etl/extract.py` | Busca APIs públicas (**Open-Meteo** `chuva` e **InfoDengue** `casos_dengue`, com `retries=3` e `exponential_backoff`) e CSVs locais da GEVACZ (`cadastro_2026.csv`, `monitoramento.csv`, fora do Git por LGPD) |
| **Transform** | `src/etl/transform.py` | Lê a camada Bronze no MongoDB (`ler_bronze` / `read_bronze`), converte com `spark.createDataFrame`, aplica tipagem via API de DataFrame do **PySpark** e preserva `latitude_texto`/`longitude_texto` |
| **Load** | `src/etl/load.py` | Grava a camada Bronze em **JSON** (`load_json`) e **MongoDB Atlas** (`load_mongo`) e a camada Silver em **SQLite local** (`load_sqlite`) e **Neon PostgreSQL** (`load_neon` via `COPY FROM STDIN`) |
| **Orquestração** | `src/etl/main.py` | Encadeia todas as etapas com **Prefect** (`@flow etl-ovitrampas`, `@task` e `.serve()` com `Cron` diário às 06:00) |

## Como executar

Preencha `MONGODB_uri` e `DATABASE_URL` no `.env.local` (veja `.env.example`) e execute com `pyspark`, `pymongo`, `sqlalchemy`, `prefect`, `certifi` e `requests` (usa **PySpark** automaticamente quando Java 17+ está instalado; sem Java, avisa e aplica a transformação equivalente em pandas):

```powershell
python main.py --etl            # ou: python src/etl/main.py
python main.py --etl --serve    # agendamento diário às 06:00 (America/Recife)
```

Se os CSVs privados da GEVACZ (`data/raw/etl/`) não estiverem presentes na máquina, o ETL avisa e executa normalmente o fluxo completo das APIs públicas (`chuva` e `casos_dengue`).
