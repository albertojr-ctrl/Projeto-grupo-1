"""Extract: lê CSVs da GEVACZ (fora do Git por LGPD) e APIs públicas (Open-Meteo e InfoDengue)."""

from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests
from prefect import task
from prefect.cache_policies import NO_CACHE
from prefect.tasks import exponential_backoff

RAIZ = Path(__file__).resolve().parents[2]
OPEN_METEO_URL = "https://archive-api.open-meteo.com/v1/archive"
INFODENGUE_URL = "https://info.dengue.mat.br/api/alertcity"
RECIFE = {"latitude": -8.05, "longitude": -34.90}
GEOCODIGO_RECIFE = 2611606
DATA_INICIO_CHUVA = "2024-01-01"


class Extract:
    """Leitura de CSVs locais e APIs públicas (Open-Meteo e InfoDengue) para a camada Bronze."""

    def __init__(self, pasta: Path | None = None):
        self.pastas = [
            p
            for p in (
                pasta,
                RAIZ / "data" / "raw" / "etl",
                Path(__file__).resolve().parent,
            )
            if p is not None
        ]

    def _localizar(self, nome_arquivo: str) -> Path:
        for pasta in self.pastas:
            arq = pasta / nome_arquivo
            if arq.exists():
                return arq
        locais = ", ".join(str(p) for p in self.pastas)
        raise FileNotFoundError(
            f"Arquivo '{nome_arquivo}' não encontrado em ({locais}). "
            "Os CSVs da GEVACZ contêm endereços e ficam fora do GitHub (LGPD)."
        )

    def tem_csv(self, nome_arquivo: str) -> bool:
        return any((pasta / nome_arquivo).exists() for pasta in self.pastas)

    @task(cache_policy=NO_CACHE)
    def extract_csv(self, nome_arquivo: str, sep: str = ",") -> pd.DataFrame:
        caminho = self._localizar(nome_arquivo)
        return pd.read_csv(caminho, sep=sep, encoding="utf-8-sig", low_memory=False)

    @task(cache_policy=NO_CACHE, retries=3, retry_delay_seconds=exponential_backoff(backoff_factor=10))
    def extract_api(
        self, data_inicio: str = DATA_INICIO_CHUVA, data_fim: str | None = None
    ) -> pd.DataFrame:
        """Baixa o histórico diário de chuva do Recife via API pública Open-Meteo."""
        # o endpoint archive do Open-Meteo tem ~5 dias de atraso na publicação
        data_fim = data_fim or (date.today() - timedelta(days=6)).isoformat()
        parametros = {
            **RECIFE,
            "start_date": data_inicio,
            "end_date": data_fim,
            "daily": "precipitation_sum,rain_sum,precipitation_hours",
            "timezone": "America/Recife",
        }
        resposta = requests.get(OPEN_METEO_URL, params=parametros, timeout=60)
        resposta.raise_for_status()
        dados = resposta.json()

        df = pd.DataFrame(dados["daily"])
        df["latitude"] = dados["latitude"]
        df["longitude"] = dados["longitude"]
        df["unidade_precipitacao"] = dados["daily_units"]["precipitation_sum"]
        print(f"{len(df)} dias de chuva baixados da Open-Meteo ({data_inicio} a {data_fim})!")
        return df

    @task(cache_policy=NO_CACHE, retries=3, retry_delay_seconds=exponential_backoff(backoff_factor=10))
    def extract_infodengue(
        self, doenca: str = "dengue", ano_inicio: int = 2024, ano_fim: int | None = None
    ) -> pd.DataFrame:
        """Baixa casos semanais no Recife via API pública InfoDengue (Fiocruz/FGV)."""
        ano_fim = ano_fim or date.today().year
        parametros = {
            "geocode": GEOCODIGO_RECIFE,
            "disease": doenca,
            "format": "json",
            "ew_start": 1,
            "ew_end": 53,
            "ey_start": ano_inicio,
            "ey_end": ano_fim,
        }
        resposta = requests.get(INFODENGUE_URL, params=parametros, timeout=60)
        resposta.raise_for_status()
        registros = resposta.json()
        df = pd.DataFrame(registros)
        df["doenca"] = doenca
        print(f"{len(df)} semanas de {doenca} baixadas do InfoDengue ({ano_inicio} a {ano_fim})!")
        return df
