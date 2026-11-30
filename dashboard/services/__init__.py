"""Service layer: thin adapters over the existing Stage 1–5 modules. No Streamlit imports."""
import pathlib
import sys

BASE_DIR = pathlib.Path(__file__).resolve().parent.parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
