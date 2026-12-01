"""Ponto de entrada único do Dashboard MIRAVEC (Streamlit + Assistente IA).

Equivalente a `streamlit run src/app/miravec_app.py`:
    streamlit run streamlit_app.py
"""

import runpy
import sys
from pathlib import Path

if __name__ == "__main__":
    raiz = Path(__file__).resolve().parent
    src_dir = raiz / "src"
    if str(src_dir) not in sys.path:
        sys.path.insert(0, str(src_dir))
    app_path = src_dir / "app" / "miravec_app.py"
    runpy.run_path(str(app_path), run_name="__main__")
