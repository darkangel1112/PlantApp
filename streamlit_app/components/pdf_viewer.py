"""PDF megjelenítő komponensek.

PDF renderelési stratégia (prioritás sorrendben):
1. HTTP iframe – helyi fájlszerver URL (legmegbízhatóbb, modern böngészők támogatják)
2. Download gomb – fallback, ha a szerver még nem indult vagy a fájl nem elérhető

Mód A: pikepdf merge → egyetlen PDF egyben (< 200 oldal, < 30 MB)
Mód B: fallback → egyedi PDF-ek listája
"""
import os
import tempfile
from typing import Optional

import streamlit as st
from streamlit_app import file_server as _fs

MAX_MERGE_PAGES = 200
MAX_MERGE_BYTES = 30 * 1024 * 1024  # 30 MB


def _pdf_iframe(url: str, height: int) -> str:
    return (
        f'<iframe src="{url}" '
        f'width="100%" height="{height}px" '
        f'style="border:none;border-radius:8px;background:#1a1a2e;" '
        f'type="application/pdf">'
        f'<p style="color:#9ca3af;padding:20px;">A böngésző nem tudja megjeleníteni a PDF-et. '
        f'<a href="{url}" target="_blank">Megnyitás új lapon</a></p>'
        f'</iframe>'
    )


def show_pdf(path: str, height: int = 750):
    """Egy PDF fájlt jelenít meg HTTP iframe-ként (helyi fájlszerverrel)."""
    if not path or not os.path.isfile(path):
        st.warning(f"📄 PDF fájl nem található: `{path}`")
        return

    mirror_dir = st.session_state.get("mirror_dir", "")

    # Fájlszerver URL – ez működik modern böngészőkben
    if mirror_dir and _fs.is_running():
        url = _fs.get_pdf_url(path)
        if url:
            st.components.v1.html(_pdf_iframe(url, height), height=height + 10, scrolling=False)
            # Segédlink új lapon nyitáshoz
            st.caption(f"📎 [Megnyitás új lapon]({url}) &nbsp;|&nbsp; `{os.path.basename(path)}`",
                       unsafe_allow_html=False)
            return

    # Fallback: letöltés gomb
    st.info("💡 A PDF megjelenítéséhez a fájlszervernek el kell indulnia. Töltsd le az alábbi gombbal:")
    try:
        with open(path, "rb") as f:
            data = f.read()
        st.download_button(
            label=f"📥 PDF letöltése – {os.path.basename(path)}",
            data=data,
            file_name=os.path.basename(path),
            mime="application/pdf",
        )
    except Exception as e:
        st.error(f"PDF olvasási hiba: {e}")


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
        merged = pikepdf.Pdf.new()
        for p in pdf_paths:
            if os.path.isfile(p):
                src = pikepdf.Pdf.open(p)
                merged.pages.extend(src.pages)
        merged.save(tmp.name)
        merged.close()
        return tmp.name
    except ImportError:
        return None
    except Exception:
        return None


def show_pdfs_merged(pdf_paths: list, height: int = 750):
    """PDF-ek 'egyben' megjelenítése.

    Mód A (< MAX_MERGE_PAGES és < MAX_MERGE_BYTES): pikepdf merge → iframe
    Mód B (fallback): egyenkénti lista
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
        total_pages > 0
        and total_pages < MAX_MERGE_PAGES
        and total_bytes < MAX_MERGE_BYTES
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
        st.warning("PDF összefűzés nem sikerült (pikepdf telepítve van?). Egyenkénti lista:")

    # Mód B: lista
    reason = "(túl nagy vagy sok oldal a merge-hez)" if not use_merge and total_pages > 0 else ""
    st.caption(f"📋 PDF lista · {len(existing)} fájl · {total_bytes / 1024:.0f} KB {reason}")
    for i, path in enumerate(existing, 1):
        fname = os.path.basename(path)
        size = os.path.getsize(path) if os.path.isfile(path) else 0
        with st.expander(f"📄 {i}. {fname} ({size / 1024:.0f} KB)"):
            show_pdf(path, height=600)
