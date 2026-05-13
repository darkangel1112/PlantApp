"""Variáns részletek oldal – metaadatok, dokumentumlista, PDF megjelenítés."""
import os
import streamlit as st
from streamlit_app.db_reader import get_variant_detail, get_documents_for_variant
from streamlit_app.components.status_badges import get_status_badge_html, get_status_emoji
from streamlit_app.components.pdf_viewer import show_pdf, show_pdfs_merged


def _find_file(item_dir: str, filename: str):
    if not item_dir or not os.path.isdir(item_dir):
        return None
    p = os.path.join(item_dir, filename)
    return p if os.path.isfile(p) else None


def _find_pdfs_in_dir(item_dir: str) -> list:
    if not item_dir or not os.path.isdir(item_dir):
        return []
    pdf_dir = os.path.join(item_dir, "pdf")
    if not os.path.isdir(pdf_dir):
        return []
    return sorted([
        os.path.join(pdf_dir, f)
        for f in os.listdir(pdf_dir)
        if f.lower().endswith(".pdf")
    ])


def _meta_row(label: str, value):
    if value:
        st.markdown(
            f"<div style='display:flex;gap:12px;padding:4px 0;border-bottom:1px solid #1f2937;'>"
            f"<span style='color:#9ca3af;min-width:160px;font-size:0.9em;'>{label}</span>"
            f"<span style='color:#f9fafb;font-weight:500;'>{value}</span>"
            f"</div>",
            unsafe_allow_html=True,
        )


def render(mirror_dir: str):
    # ---- Vissza gomb ----
    if st.button("⬅ Vissza a kereséshez", key="back_btn"):
        st.session_state["current_page"] = "search"
        st.rerun()

    variant_id = st.session_state.get("selected_variant_id")
    if not variant_id:
        st.warning("Nincs kiválasztott variáns.")
        return

    variant = get_variant_detail(mirror_dir, variant_id)
    if not variant:
        st.error(f"Variáns nem található (ID={variant_id}).")
        return

    docs = get_documents_for_variant(mirror_dir, variant_id)
    item_dir = variant.get("item_dir") or ""

    # ---- Fejléc ----
    status = variant.get("status", "")
    dup_id = variant.get("duplicate_of_variant_id")
    st.markdown(
        f"<h2 style='margin-bottom:4px;'>📋 {variant.get('name', '—')}</h2>",
        unsafe_allow_html=True,
    )
    badge_html = get_status_badge_html(status)
    dup_badge = (
        f' &nbsp; <span style="color:#8b5cf6;font-size:0.85em;">♊ Duplikátum (→ ID {dup_id})</span>'
        if dup_id else ""
    )
    st.markdown(badge_html + dup_badge, unsafe_allow_html=True)
    st.divider()

    # ---- Metaadatok + Dokumentumok (két oszlop) ----
    left, right = st.columns([1, 1])

    with left:
        st.markdown("#### 📝 Metaadatok")
        _meta_row("Engedélyszám", variant.get("permit_number"))
        _meta_row("Engedély típusa", variant.get("permit_type"))
        _meta_row("Érvényesség", variant.get("permit_validity"))
        _meta_row("Hatóanyag", variant.get("active_substance"))
        _meta_row("Termék típusa", variant.get("product_type"))
        _meta_row("Felhasználás célja", variant.get("purpose"))
        _meta_row("Érvényességi info", variant.get("validity"))
        _meta_row("Első megjelenés", variant.get("first_seen_at"))
        _meta_row("Utolsó látás", variant.get("last_seen_at"))
        _meta_row("Popup letöltve", variant.get("last_popup_download_at"))
        _meta_row("Variant key", variant.get("variant_key"))
        if variant.get("last_error"):
            st.error(f"Utolsó hiba: {variant['last_error']}")

    with right:
        st.markdown("#### 📁 Dokumentumok")
        if docs:
            done = sum(1 for d in docs if d.get("status") == "done")
            failed = sum(1 for d in docs if d.get("status") == "failed")
            pending = sum(1 for d in docs if d.get("status") in ("pending", "retry_pending"))
            st.caption(f"✅ {done} kész · ❌ {failed} hibás · ⏳ {pending} várakozik")
            for doc in docs:
                emoji = get_status_emoji(doc.get("status", ""))
                dname = doc.get("document_name") or os.path.basename(doc.get("document_url", "?"))
                size_kb = (doc.get("file_size") or 0) / 1024
                lp = doc.get("local_path") or ""
                exists = os.path.isfile(lp)
                size_str = f"&nbsp; 💾 {size_kb:.0f} KB" if size_kb > 0 else ""
                disk_str = "&nbsp; ✔ lemezen" if exists else ""
                err = doc.get("last_error") or ""
                err_str = f"<br><span style='color:#ef4444'>{err}</span>" if err else ""
                st.markdown(
                    f"<div style='padding:4px 0;border-bottom:1px solid #1f2937;font-size:0.85em;'>"
                    f"{emoji} <b>{dname}</b>"
                    f"{size_str}{disk_str}{err_str}"
                    f"</div>",
                    unsafe_allow_html=True,
                )
        else:
            st.info("Nincs dokumentum ehhez a variánshoz.")

    st.divider()

    # ---- PDF megjelenítés ----
    popup_pdf = _find_file(item_dir, "popup.pdf")
    popup_html = _find_file(item_dir, "popup.html")
    pdf_files = _find_pdfs_in_dir(item_dir)

    tab_labels = []
    if popup_pdf:
        tab_labels.append("📄 Popup PDF")
    if pdf_files:
        tab_labels.append("📚 PDF-ek egyben")
        tab_labels.append("📋 PDF lista")
    if popup_html:
        tab_labels.append("🌐 Popup HTML")
    if not tab_labels:
        tab_labels = ["ℹ️ Nincs PDF"]

    tabs = st.tabs(tab_labels)
    tab_idx = 0

    if popup_pdf:
        with tabs[tab_idx]:
            st.caption(f"Fájl: `{popup_pdf}`")
            show_pdf(popup_pdf, height=780)
        tab_idx += 1

    if pdf_files:
        with tabs[tab_idx]:
            show_pdfs_merged(pdf_files)
        tab_idx += 1

        with tabs[tab_idx]:
            for i, path in enumerate(pdf_files, 1):
                fname = os.path.basename(path)
                size = os.path.getsize(path) if os.path.isfile(path) else 0
                with st.expander(f"📄 {i}. {fname} ({size / 1024:.0f} KB)"):
                    show_pdf(path, height=600)
        tab_idx += 1

    if popup_html:
        with tabs[tab_idx]:
            st.caption(f"Fájl: `{popup_html}`")
            try:
                with open(popup_html, "r", encoding="utf-8", errors="replace") as f:
                    html_content = f.read()
                st.components.v1.html(html_content, height=700, scrolling=True)
            except Exception as e:
                st.error(f"HTML megjelenítési hiba: {e}")
        tab_idx += 1

    if not (popup_pdf or pdf_files or popup_html):
        with tabs[0]:
            st.info(
                "Ehhez a variánshoz még nem töltöttek le fájlokat. "
                "A Karbantartás oldalon elindíthatod a pipeline-t."
            )
