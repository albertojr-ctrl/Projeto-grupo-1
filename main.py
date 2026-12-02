"""Ponto de entrada do MIRAVEC (Pipeline Gold ou ETL Prefect).

    python main.py [--fonte neon|planilhas] [--forcar] [--sem-externas]
    python main.py --etl [--serve]
"""

import sys
from pathlib import Path

_DIR_SRC = Path(__file__).resolve().parent / "src"
if str(_DIR_SRC) not in sys.path:
    sys.path.insert(0, str(_DIR_SRC))

if __name__ == "__main__":
    if "--etl" in sys.argv:
        from etl.main import etl_ovitrampas, rodar_agendado

        if "--serve" in sys.argv or "--agendar" in sys.argv:
            rodar_agendado()
        else:
            etl_ovitrampas()
        sys.exit(0)

    from pipeline.__main__ import main

    sys.exit(main())
