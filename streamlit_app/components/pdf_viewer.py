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


def _pdf_iframe_html(url: str, height: int) -> str:
    return (
        f'<iframe src="{url}" '
        f'width="100%" height="{height}px" '
        f'style="border:none;border-radius:8px;" '
        f'type="application/pdf">'
        f'</iframe>'
    )


def show_pdf(path: str, height: int = 750):
    """PDF megjelenítés: HTTP fájlszerver URL-lel (st.markdown iframe = nem sandboxolt).

    Fallback sorrend:
    1. st.markdown iframe http://localhost:PORT/... URL-lel
    2. os.startfile gomb (rendszer PDF megjelenítő)
    3. st.download_button
    """
    if not path or not os.path.isfile(path):
        st.warning(f"📄 PDF fájl nem található: `{path}`")
        return

    shown = False
    if _fs.is_running():
        try:
            url = _fs.get_pdf_url(path)
            if url:
                # st.markdown-kal renderelt iframe – NEM sandboxolt, ezért más origin is betölt
                st.markdown(
                    _pdf_iframe_html(url, height),
                    unsafe_allow_html=True,
                )
                st.caption(f"📎 [Megnyitás új lapon]({url})  ·  `{os.path.basename(path)}`")
                shown = True
        except Exception:
            pass

    if not shown:
        # Rendszer PDF megjelenítő gomb
        col1, col2 = st.columns(2)
        with col1:
            if st.button(f"🔍 Megnyitás ({os.path.basename(path)})", key=f"open_{hash(path)}"):
                try:
                    import subprocess
                    subprocess.Popen(["cmd", "/c", "start", "", path], shell=False)
                except Exception as e:
                    st.error(f"Megnyitási hiba: {e}")
        with col2:
            try:
                with open(path, "rb") as f:
                    data = f.read()
                st.download_button(
                    label=f"📥 Letöltés",
                    data=data,
                    file_name=os.path.basename(path),
                    mime="application/pdf",
                    key=f"dl_{hash(path)}",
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


def merge_pdfs_temp(pdf_paths: list, output_dir: str = None) -> Optional[str]:
    """Összefűzi a PDF-eket egy ideiglenes fájlba (pikepdf).

    output_dir: ha meg van adva, ott hozza létre a temp fájlt (fontos: legyen
    ugyanazon a drive-on mint a fájlszerver gyökere, különben os.path.relpath hibát dob).
    """
    if not pdf_paths:
        return None
    try:
        import pikepdf
        # output_dir-t használjuk hogy ne kerüljön pl. C:\Temp-be ha a PDFs D:-n vannak
        tmp_dir = output_dir if (output_dir and os.path.isdir(output_dir)) else None
        tmp = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False, dir=tmp_dir)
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
        # output_dir = mirror_dir, hogy ugyanazon a drive-on legyen a temp fájl
        mirror_dir = st.session_state.get("mirror_dir") or None
        merged_path = merge_pdfs_temp(existing, output_dir=mirror_dir)
        if merged_path:
            show_pdf(merged_path, height=height)
            # Törlés kísérlet (nem baj ha nem sikerül, az OS törli induláskor)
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
