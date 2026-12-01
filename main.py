"""Ponto de entrada único do pipeline analítico MIRAVEC.

Equivalente a `python -m pipeline`:
    python main.py [--fonte neon|planilhas] [--forcar] [--sem-externas]
"""

import sys

from pipeline.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
