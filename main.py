"""Ponto de entrada único do pipeline analítico MIRAVEC.

Equivalente a `PYTHONPATH=src python -m pipeline`:
    python main.py [--fonte neon|planilhas] [--forcar] [--sem-externas]
"""

import sys
from pathlib import Path

_DIR_SRC = Path(__file__).resolve().parent / "src"
if str(_DIR_SRC) not in sys.path:
    sys.path.insert(0, str(_DIR_SRC))

from pipeline.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
