"""
NÉBIH PlantApp – Streamlit offline böngésző
============================================
Indítás: streamlit run browser.py
         (a PlantApp/ gyökérből futtatandó)

Ez a fájl a valódi belépési pont. Azért van a gyökérben (nem streamlit_app/app.py-ban),
hogy elkerüljük:
  1) a névütközést az app/ Python csomaggal
  2) a Streamlit multi-page (MPA) automatikus detektálást (streamlit_app/pages/)
"""
import os
import sys

# A PlantApp/ gyökér már a sys.path-ban van, mert innen futtatjuk
_ROOT = os.path.abspath(os.path.dirname(__file__))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

# Importáljuk és futtassuk a valódi app logikát
from streamlit_app.app import main  # noqa: E402

main()
