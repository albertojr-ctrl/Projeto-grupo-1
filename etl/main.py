"""Orquestrador Prefect da Camada 1: CSV -> Bronze (MongoDB) -> PySpark -> Silver (Neon)."""

from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timedelta

# permite rodar tanto "python etl/main.py" quanto "python -m etl.main"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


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

from etl.extract import Extract  # noqa: E402
from etl.load import Load  # noqa: E402
from etl.transform import Transform  # noqa: E402

TABELAS = {
    "cadastro": "cadastro_2026.csv",
    "monitoramento": "monitoramento.csv",
}
HORA_EXECUCAO = 6


@flow(name="etl-ovitrampas", log_prints=True)
def etl_ovitrampas():
    extrator = Extract()
    transformador = Transform()
    carregamento = Load()

    for nome, arquivo in TABELAS.items():
        print(f"--- ETL: {nome} ---")
        dados_bronze = extrator.extract_csv(arquivo)
        carregamento.load_mongo(dados_bronze, "OVITRAMPAS", nome)
        dados_silver_spark = transformador.transform_to_silver(nome)
        dados_silver = transformador.spark_para_pandas(dados_silver_spark)
        carregamento.load_neon(dados_silver, nome)

    print("ETL finalizado!")


def segundos_ate_proxima_execucao():
    agora = datetime.now()
    proxima = agora.replace(hour=HORA_EXECUCAO, minute=0, second=0, microsecond=0)
    if proxima <= agora:
        proxima += timedelta(days=1)
    return (proxima - agora).total_seconds(), proxima


def rodar_agendado():
    while True:
        espera, proxima = segundos_ate_proxima_execucao()
        print(f"Próxima execução em {proxima:%d/%m/%Y %H:%M}. (Ctrl+C para parar)")
        time.sleep(espera)
        try:
            etl_ovitrampas()
        except Exception as erro:
            print(f"Erro na execução do ETL: {erro}")


if __name__ == "__main__":
    if "--agendar" in sys.argv:
        rodar_agendado()
    else:
        etl_ovitrampas()
