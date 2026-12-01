"""Extract: lê os CSVs brutos da GEVACZ (mantidos fora do Git por LGPD)."""

from pathlib import Path

import pandas as pd
from prefect import task
from prefect.cache_policies import NO_CACHE

RAIZ = Path(__file__).resolve().parent.parent


class Extract:
    """Leitura dos arquivos CSV locais para a camada Bronze."""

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

    @task(cache_policy=NO_CACHE)
    def extract_csv(self, nome_arquivo: str, sep: str = ",") -> pd.DataFrame:
        caminho = self._localizar(nome_arquivo)
        return pd.read_csv(caminho, sep=sep, encoding="utf-8-sig", low_memory=False)
