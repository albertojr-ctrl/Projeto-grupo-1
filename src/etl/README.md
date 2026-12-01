# Camada 1 — ETL Bronze → Silver (`src/etl/`)

Pipeline de ingestão e tipagem inicial (Prefect + MongoDB Atlas + PySpark + Neon PostgreSQL)
unificado neste repositório a partir do `ETL-GEVACZ`.

## Fluxo

1. **Extract** (`src/etl/extract.py`):
   - `extract_csv`: lê `cadastro_2026.csv` e `monitoramento.csv` de `data/raw/etl/` (ou `src/etl/`). Os CSVs nunca vão para o GitHub (contêm endereços — LGPD).
   - `extract_api`: baixa a série diária de chuva do Recife na API pública **Open-Meteo** (`retries=3`).
2. **Load Bronze** (`src/etl/load.py` → `load_mongo`): grava os registros brutos no **MongoDB Atlas**
   (banco `OVITRAMPAS`, coleções `cadastro`, `monitoramento` e `chuva`).
3. **Transform PySpark** (`src/etl/transform.py`): lê do Mongo (`ler_bronze` / `read_bronze`),
   converte com `spark.createDataFrame`, aplica tipagem via API de DataFrame do Spark (`cadastro`,
   `monitoramento` e `chuva`) e preserva `latitude_texto` e `longitude_texto` antes do cast para
   `double` (evita perda de 256 armadilhas).
4. **Load Silver** (`src/etl/load.py` → `load_neon`): grava as tabelas `cadastro`, `monitoramento`
   e `chuva` no **Neon (PostgreSQL)** via `COPY FROM STDIN`, prontas para consumo da Camada 2 (`src/pipeline/`).

## Como executar

Preencha `MONGODB_uri` e `DATABASE_URL` no `.env.local` (veja `.env.example`), coloque os CSVs
em `data/raw/etl/` e execute (requer Java 8/11/17 + `pyspark`, `pymongo`, `sqlalchemy`,
`prefect`, `certifi`, `requests`):

```powershell
python src/etl/main.py
# ou agendado diariamente às 06:00:
python src/etl/main.py --agendar
```
