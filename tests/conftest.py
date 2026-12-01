"""Ao fim de `python -m pytest`, grava o resumo para a aba Qualidade da página web."""
import datetime
from pathlib import Path

SAIDA = Path(__file__).resolve().parents[1] / "data" / "processed"


def pytest_sessionfinish(session, exitstatus):
    if not SAIDA.exists() or session.testscollected == 0:
        return
    stats = session.config.pluginmanager.get_plugin("terminalreporter").stats
    passou = len([r for r in stats.get("passed", []) if r.when == "call"])
    falhas = len([r for r in stats.get("failed", []) if r.when == "call"])
    if passou + falhas == 0:
        return
    (SAIDA / "testes_unitarios.csv").write_text(   # os pulados (sem banco de teste) não entram
        f"testes,falhas,data\n{passou + falhas},{falhas},{datetime.date.today()}\n", encoding="utf-8")
