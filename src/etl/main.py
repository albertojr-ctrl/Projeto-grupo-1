"""Orquestrador Prefect da Camada 1: CSV/Open-Meteo -> Bronze (MongoDB) -> PySpark -> Silver (Neon)."""

from __future__ import annotations

import sys
from pathlib import Path

# permite rodar tanto "python src/etl/main.py" quanto "PYTHONPATH=src python -m etl.main"
_DIR_SRC = Path(__file__).resolve().parents[1]
if str(_DIR_SRC) not in sys.path:
    sys.path.insert(0, str(_DIR_SRC))


def _silenciar_connection_reset_windows():
    if sys.platform != "win32":
        return
    from asyncio.proactor_events import _ProactorBasePipeTransport

    original = _ProactorBasePipeTransport._call_connection_lost

    def _call_connection_lost(self, exc):
        try:
            original(self, exc)
        except ConnectionResetError:
            if self._sock is not None:
                self._sock.close()
                self._sock = None

    _ProactorBasePipeTransport._call_connection_lost = _call_connection_lost


_silenciar_connection_reset_windows()

from prefect import flow  # noqa: E402
from prefect.schedules import Cron  # noqa: E402

from etl.extract import Extract  # noqa: E402
from etl.load import Load  # noqa: E402
from etl.transform import Transform  # noqa: E402

TABELAS = {
    "cadastro": "cadastro_2026.csv",
    "monitoramento": "monitoramento.csv",
    "chuva": "api",
}
HORA_EXECUCAO = 6


@flow(name="etl-ovitrampas", log_prints=True)
def etl_ovitrampas():
    extrator = Extract()
    transformador = Transform()
    carregamento = Load()

    for nome, fonte in TABELAS.items():
        print(f"--- ETL: {nome} ---")
        if fonte == "api":
            dados_bronze = extrator.extract_api()
        else:
            dados_bronze = extrator.extract_csv(fonte)
        carregamento.load_mongo(dados_bronze, "OVITRAMPAS", nome)
        dados_silver_spark = transformador.transform_to_silver(nome)
        dados_silver = transformador.spark_para_pandas(dados_silver_spark)
        carregamento.load_neon(dados_silver, nome)

    print("ETL finalizado!")


def rodar_agendado():
    etl_ovitrampas.serve(
        name="etl-ovitrampas-diario",
        schedules=[Cron(f"0 {HORA_EXECUCAO} * * *", timezone="America/Recife")],
        tags=["etl", "gevacz"],
    )


if __name__ == "__main__":
    if "--agendar" in sys.argv or "--serve" in sys.argv:
        rodar_agendado()
    else:
        etl_ovitrampas()
