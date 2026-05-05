import re
import os
from datetime import datetime

def safe_filename(name: str) -> str:
    if not name:
        return "output"
    name = str(name).strip().strip(".")
    name = re.sub(r'[<>:"/\\\\|?*]+', "_", name)
    name = re.sub(r"\s+", " ", name).strip()
    return name or "output"

def get_run_summary_path(target_dir: str) -> str:
    now = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(target_dir, "data", "runs", f"run_{now}_summary.json")

def get_snapshot_dir(target_dir: str) -> str:
    now = datetime.now().strftime("%Y%m%d_%H%M%S")
    d = os.path.join(target_dir, "data", "snapshots", now)
    os.makedirs(d, exist_ok=True)
    return d

def get_variant_dir(target_dir: str, variant_key: str, szer_nev: str) -> str:
    szer_slug = safe_filename(szer_nev)
    var_slug = safe_filename(variant_key)
    d = os.path.join(target_dir, "items", szer_slug, var_slug)
    os.makedirs(d, exist_ok=True)
    return d

def get_pdf_dir(variant_dir: str) -> str:
    d = os.path.join(variant_dir, "pdf")
    os.makedirs(d, exist_ok=True)
    return d
