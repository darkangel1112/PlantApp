"""Variáns részletek – kéthasábos elrendezés.
Bal (szűk): metaadatok + dokumentumok
Jobb (széles): PDF viewer teljes magasságban, selectbox alapú PDF-választással
"""
import os
import streamlit as st
from streamlit_app.db_reader import get_variant_detail, get_documents_for_variant
from streamlit_app.components.status_badges import get_status_badge_html, get_status_emoji
import streamlit_app.file_server as _fs

VIEWER_HEIGHT = 860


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
    if not value:
        return
    st.markdown(
        f"<div style='display:flex;gap:8px;padding:3px 0;"
        f"border-bottom:1px solid #1f2937;'>"
        f"<span style='color:#6b7280;min-width:110px;font-size:0.8em;"
        f"flex-shrink:0;'>{label}</span>"
        f"<span style='color:#e2e8f0;font-size:0.8em;"
        f"word-break:break-all;'>{value}</span>"
        f"</div>",
        unsafe_allow_html=True,
    )


def _show_pdf(path: str, height: int = VIEWER_HEIGHT):
    """PDF megjelenítés: HTTP szerver URL iframe-ben (st.markdown, nem sandboxolt)."""
    if not path or not os.path.isfile(path):
        st.warning(f"📄 Nem található: `{os.path.basename(path)}`")
        return

    if _fs.is_running():
        try:
            url = _fs.get_pdf_url(path)
            if url:
                st.markdown(
                    f'<iframe src="{url}" width="100%" height="{height}px" '
                    f'style="border:none;border-radius:6px;" '
                    f'type="application/pdf"></iframe>',
                    unsafe_allow_html=True,
                )
                st.caption(f"[📎 Megnyitás új lapon]({url})")
                return
        except Exception:
            pass

    # Fallback: rendszer megjelenítő + letöltés
    c1, c2 = st.columns(2)
    with c1:
        if st.button("🔍 Megnyitás", key=f"open_{hash(path)}"):
            try:
                import subprocess
                subprocess.Popen(["cmd", "/c", "start", "", path], shell=False)
            except Exception as e:
                st.error(str(e))
    with c2:
        try:
            with open(path, "rb") as f:
                st.download_button(
                    "📥 Letöltés", data=f.read(),
                    file_name=os.path.basename(path),
                    mime="application/pdf",
                    key=f"dl_{hash(path)}",
                )
        except Exception as e:
            st.error(str(e))


def render(mirror_dir: str):
    # ── Vissza gomb ──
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

    popup_pdf = _find_file(item_dir, "popup.pdf")
    popup_html = _find_file(item_dir, "popup.html")
    pdf_files = _find_pdfs_in_dir(item_dir)

    # PDF lista (label, path) párok
    all_pdfs = []
    if popup_pdf:
        all_pdfs.append(("📄 Popup PDF", popup_pdf))
    for i, p in enumerate(pdf_files, 1):
        fname = os.path.basename(p)
        kb = os.path.getsize(p) / 1024 if os.path.isfile(p) else 0
        all_pdfs.append((f"📑 {i}. {fname} ({kb:.0f} KB)", p))

    # ── Fejléc (teljes szélességben) ──
    status = variant.get("status", "")
    dup_id = variant.get("duplicate_of_variant_id")
    st.markdown(
        f"<h2 style='margin:0 0 4px;font-size:1.35em;'>"
        f"📋 {variant.get('name', '—')}</h2>",
        unsafe_allow_html=True,
    )
    dup_badge = (
        f' &nbsp;<span style="color:#8b5cf6;font-size:0.8em;">♊ Duplikátum → ID {dup_id}</span>'
        if dup_id else ""
    )
    st.markdown(get_status_badge_html(status) + dup_badge, unsafe_allow_html=True)

    st.markdown(
        "<hr style='margin:8px 0;border-color:#1e293b;'>",
        unsafe_allow_html=True,
    )

    # ── Kéthasábos layout: bal [2] | jobb [5] ──
    left_col, right_col = st.columns([2, 5], gap="large")

    # ────────────── BAL HASÁB ──────────────
    with left_col:
        st.markdown(
            "<div style='font-size:0.85em;font-weight:600;"
            "color:#60a5fa;margin-bottom:6px;'>📝 Metaadatok</div>",
            unsafe_allow_html=True,
        )
        _meta_row("Engedélyszám", variant.get("permit_number"))
        _meta_row("Típus", variant.get("permit_type"))
        _meta_row("Érvényesség", variant.get("permit_validity"))
        _meta_row("Hatóanyag", variant.get("active_substance"))
        _meta_row("Termék típusa", variant.get("product_type"))
        _meta_row("Felhasználás", variant.get("purpose"))
        _meta_row("Érvényességi info", variant.get("validity"))
        _meta_row("Első megjelenés", (variant.get("first_seen_at") or "")[:16])
        _meta_row("Utolsó látás", (variant.get("last_seen_at") or "")[:16])
        _meta_row("Popup letöltve", (variant.get("last_popup_download_at") or "")[:16])
        _meta_row("Variant key", variant.get("variant_key"))
        if variant.get("last_error"):
            st.markdown(
                f"<div style='color:#ef4444;font-size:0.78em;margin-top:4px;'>"
                f"⚠️ {variant['last_error']}</div>",
                unsafe_allow_html=True,
            )

        st.markdown(
            "<hr style='margin:10px 0;border-color:#1e293b;'>",
            unsafe_allow_html=True,
        )
        st.markdown(
            "<div style='font-size:0.85em;font-weight:600;"
            "color:#60a5fa;margin-bottom:6px;'>📁 Dokumentumok</div>",
            unsafe_allow_html=True,
        )
        if docs:
            done = sum(1 for d in docs if d.get("status") == "done")
            failed = sum(1 for d in docs if d.get("status") == "failed")
            pending = sum(1 for d in docs if d.get("status") in ("pending", "retry_pending"))
            st.markdown(
                f"<div style='font-size:0.78em;color:#9ca3af;margin-bottom:4px;'>"
                f"✅ {done} &nbsp; ❌ {failed} &nbsp; ⏳ {pending}</div>",
                unsafe_allow_html=True,
            )
            for doc in docs:
                emoji = get_status_emoji(doc.get("status", ""))
                dname = (doc.get("document_name")
                         or os.path.basename(doc.get("document_url", "?")))
                kb = (doc.get("file_size") or 0) / 1024
                lp = doc.get("local_path") or ""
                exists = os.path.isfile(lp)
                kb_str = f" ({kb:.0f} KB)" if kb > 0 else ""
                disk_str = " ✔" if exists else ""
                err = doc.get("last_error") or ""
                err_html = (
                    f"<br><span style='color:#ef4444;font-size:0.75em;'>{err}</span>"
                    if err else ""
                )
                st.markdown(
                    f"<div style='padding:3px 0;border-bottom:1px solid #1f2937;"
                    f"font-size:0.78em;'>"
                    f"{emoji} <b>{dname}</b>{kb_str}{disk_str}{err_html}"
                    f"</div>",
                    unsafe_allow_html=True,
                )
        else:
            st.caption("Nincs dokumentum ehhez a variánshoz.")

        # Popup HTML gomb
        if popup_html:
            st.markdown(
                "<hr style='margin:10px 0;border-color:#1e293b;'>",
                unsafe_allow_html=True,
            )
            show_html = st.session_state.get("show_popup_html", False)
            if st.button(
                "🌐 Popup HTML " + ("elrejtése" if show_html else "megjelenítése"),
                key="toggle_html",
            ):
                st.session_state["show_popup_html"] = not show_html
                st.rerun()

    # ────────────── JOBB HASÁB: PDF viewer ──────────────
    with right_col:
        if not all_pdfs:
            # Csak HTML vagy semmi
            if popup_html and st.session_state.get("show_popup_html"):
                try:
                    with open(popup_html, "r", encoding="utf-8", errors="replace") as f:
                        html_content = f.read()
                    st.components.v1.html(html_content, height=VIEWER_HEIGHT, scrolling=True)
                except Exception as e:
                    st.error(f"HTML megjelenítési hiba: {e}")
            else:
                st.info(
                    "Ehhez a variánshoz még nem töltöttek le fájlokat.\n\n"
                    "A **Karbantartás** oldalon elindíthatod a pipeline-t."
                )
        else:
            # Ha több PDF → selectbox a tetején
            if len(all_pdfs) > 1:
                labels = [lbl for lbl, _ in all_pdfs]
                selected_label = st.selectbox(
                    "Megjelenítendő PDF:",
                    labels,
                    key="pdf_selector",
                    label_visibility="visible",
                )
                selected_path = dict(all_pdfs)[selected_label]
            else:
                selected_label, selected_path = all_pdfs[0]
                st.caption(f"**{selected_label}**")

            # PDF megjelenítés
            if st.session_state.get("show_popup_html") and popup_html:
                # HTML nézet aktív → HTML-t mutatjuk
                try:
                    with open(popup_html, "r", encoding="utf-8", errors="replace") as f:
                        html_content = f.read()
                    st.components.v1.html(html_content, height=VIEWER_HEIGHT, scrolling=True)
                except Exception as e:
                    st.error(f"HTML megjelenítési hiba: {e}")
            else:
                _show_pdf(selected_path, height=VIEWER_HEIGHT)
