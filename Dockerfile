# Dockerfile — Ambiente reprodutível do MIRAVEC (Python 3.12 + Java para PySpark)
#
#   docker build -t miravec .
#   docker run --rm -v "$PWD/data:/app/data" miravec                              # pipeline (planilhas)
#   docker run --rm --env-file .env.local -v "$PWD/data:/app/data" miravec python main.py --fonte neon
#   docker run --rm -p 8501:8501 -v "$PWD/data:/app/data" miravec streamlit run streamlit_app.py --server.address=0.0.0.0
#   docker run --rm --env-file .env.local -v "$PWD/data:/app/data" miravec python src/etl/main.py
#   docker run --rm miravec python -m pytest -q
FROM python:3.12-slim

# Java JRE é exigido pela JVM do PySpark (Camada 1 ETL)
RUN apt-get update && \
    apt-get install -y --no-install-recommends default-jre-headless && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt \
      pyspark pymongo sqlalchemy prefect certifi requests

COPY src/ src/
COPY web/ web/
COPY .streamlit/ .streamlit/
COPY tests/ tests/
COPY main.py streamlit_app.py pytest.ini ./

EXPOSE 8501

# --fonte planilhas evita exigir credenciais do Neon em avaliações offline; passe --env-file .env.local para usar Neon
CMD ["python", "main.py", "--fonte", "planilhas"]
