# Camada 1 — ETL Bronze → Silver (`etl/`)

Pipeline de ingestão e tipagem inicial (Prefect + MongoDB Atlas + PySpark + Neon PostgreSQL)
unificado neste repositório a partir do `ETL-GEVACZ`.

## Fluxo

1. **Extract** (`etl/extract.py`): lê `cadastro_2026.csv` e `monitoramento.csv` de
   `data/raw/etl/` (ou `etl/` localmente). Os CSVs nunca vão para o GitHub (contêm endereços
   e matrículas — LGPD).
2. **Load Bronze** (`etl/load.py` → `load_mongo`): grava os registros brutos no **MongoDB Atlas**
   (banco `OVITRAMPAS`).
3. **Transform PySpark** (`etl/transform.py`): lê do Mongo (`ler_bronze` / `read_bronze`),
   converte com `spark.createDataFrame`, aplica tipagem via API de DataFrame do Spark e preserva
   `latitude_texto` e `longitude_texto` antes do cast para `double` (evita perda de 256
   armadilhas com coordenadas fora do padrão).
4. **Load Silver** (`etl/load.py` → `load_neon`): grava as tabelas `cadastro` e `monitoramento`
   no **Neon (PostgreSQL)** via `COPY FROM STDIN`, prontas para consumo da Camada 2 (`pipeline/`).

## Como executar

Preencha `MONGODB_uri` e `DATABASE_URL` no `.env.local` (veja `.env.example`), coloque os CSVs
em `data/raw/etl/` e execute (requer Java 8/11/17 + `pyspark`, `pymongo`, `sqlalchemy`,
`prefect`, `certifi`):

```powershell
python -m etl.main
# ou agendado diariamente às 06:00:
python -m etl.main --agendar
```
