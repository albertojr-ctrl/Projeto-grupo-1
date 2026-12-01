"""Ponto de entrada único do Dashboard MIRAVEC (Streamlit + Assistente IA).

Equivalente a `streamlit run app/miravec_app.py`:
    streamlit run streamlit_app.py
"""

import runpy
from pathlib import Path

if __name__ == "__main__":
    app_path = Path(__file__).resolve().parent / "app" / "miravec_app.py"
    runpy.run_path(str(app_path), run_name="__main__")
