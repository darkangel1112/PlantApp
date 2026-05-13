"""PDF megjelenítő komponensek.

Mód A: pikepdf merge → egyetlen base64 iframe (< 200 old, < 30 MB)
Mód B: fallback → egyedi PDF-ek listája letöltési linkkel
"""
import base64
import os
import tempfile
from typing import Optional

import streamlit as st

MAX_MERGE_PAGES = 200
MAX_MERGE_BYTES = 30 * 1024 * 1024  # 30 MB


def show_pdf(path: str, height: int = 750):
    """Egy PDF fájlt jelenít meg inline base64 iframe-ként."""
    if not path or not os.path.isfile(path):
        st.warning(f"📄 PDF fájl nem található: `{path}`")
        return
    try:
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        pdf_html = (
            f'<iframe src="data:application/pdf;base64,{b64}" '
            f'width="100%" height="{height}px" type="application/pdf" '
            f'style="border:none;border-radius:8px;background:#1e1e1e;">'
            f'</iframe>'
        )
        st.components.v1.html(pdf_html, height=height + 10, scrolling=False)
    except Exception as e:
        st.error(f"PDF megjelenítési hiba: {e}")


def get_pdf_total_pages(pdf_paths: list) -> int:
    """Megbecsüli az összes oldalszámot pikepdf-fel."""
    try:
        import pikepdf
        total = 0
        for p in pdf_paths:
            if os.path.isfile(p):
                with pikepdf.Pdf.open(p) as pdf:
                    total += len(pdf.pages)
        return total
    except Exception:
        return 0


def get_pdf_total_bytes(pdf_paths: list) -> int:
    total = 0
    for p in pdf_paths:
        try:
            total += os.path.getsize(p)
        except Exception:
            pass
    return total


def merge_pdfs_temp(pdf_paths: list) -> Optional[str]:
    """Összefűzi a PDF-eket egy ideiglenes fájlba (pikepdf).
    Visszaad temp path-t vagy None-t hiba / hiányzó lib esetén.
    """
    if not pdf_paths:
        return None
    try:
        import pikepdf
        tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
        tmp.close()
        with pikepdf.Pdf.new() as merged:
            for p in pdf_paths:
                if os.path.isfile(p):
                    src = pikepdf.Pdf.open(p)
                    merged.pages.extend(src.pages)
        merged.save(tmp.name)
        return tmp.name
    except ImportError:
        return None
    except Exception:
        return None


def show_pdfs_merged(pdf_paths: list, height: int = 750):
    """PDF-ek 'egyben' megjelenítése.

    Mód A (< MAX_MERGE_PAGES és < MAX_MERGE_BYTES): pikepdf merge → iframe
    Mód B (fallback): egyenkénti letöltési lista
    """
    if not pdf_paths:
        st.info("Nincs letöltött PDF fájl ehhez a variánshoz.")
        return

    existing = [p for p in pdf_paths if os.path.isfile(p)]
    if not existing:
        st.warning("A PDF fájlok nem találhatók a lemezen.")
        return

    total_bytes = get_pdf_total_bytes(existing)
    total_pages = get_pdf_total_pages(existing)

    use_merge = (
        total_pages < MAX_MERGE_PAGES
        and total_bytes < MAX_MERGE_BYTES
        and total_pages > 0
    )

    if use_merge:
        st.caption(
            f"📄 Összefűzött nézet · {len(existing)} fájl · "
            f"{total_pages} oldal · {total_bytes / 1024:.0f} KB"
        )
        merged_path = merge_pdfs_temp(existing)
        if merged_path:
            show_pdf(merged_path, height=height)
            try:
                os.unlink(merged_path)
            except Exception:
                pass
            return
        # Merge sikertelen → fallback
        st.warning("PDF összefűzés nem sikerült (pikepdf elérhető?). Egyenkénti lista:")

    # Mód B: lista
    st.caption(
        f"📋 PDF lista · {len(existing)} fájl · {total_bytes / 1024:.0f} KB "
        f"{'(túl nagy a merge-hez)' if not use_merge else ''}"
    )
    for i, path in enumerate(existing, 1):
        fname = os.path.basename(path)
        size = os.path.getsize(path) if os.path.isfile(path) else 0
        with st.expander(f"📄 {i}. {fname} ({size / 1024:.0f} KB)"):
            show_pdf(path, height=600)
