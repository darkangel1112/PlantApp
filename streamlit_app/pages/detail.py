"""Variáns részletek – kéthasábos elrendezés.
Bal (szűk): metaadatok + dokumentumok
Jobb (széles): PDF viewer teljes képernyő-magasságban, selectbox alapú PDF-választással,
               összefűzött nézettel (pikepdf) és popup HTML modal overlay-jel.

Változások (2026-05-31):
  - Popup PDF eltávolítva a listából (popup.html van helyette)
  - "Összefűzött nézet" opció: pikepdf-fel temp fájlba merge-eli az összes PDF-et
  - PDF viewer magassága calc(100vh - 180px), igazodik a jobb hasábhoz
  - Viewer alapban üres / átlátszó, csak választás után tölt be
  - Popup HTML → valódi modal overlay (st.dialog dekorátor, Streamlit >=1.32)
"""
import os
import tempfile
import streamlit as st
from streamlit_app.db_reader import get_variant_detail, get_documents_for_variant
from streamlit_app.components.status_badges import get_status_badge_html, get_status_emoji
import streamlit_app.file_server as _fs

VIEWER_HEIGHT_CSS = "calc(100vh - 190px)"


# ── Segédfüggvények ──────────────────────────────────────────────────────────

def _find_file(item_dir: str, filename: str):
    if not item_dir or not os.path.isdir(item_dir):
        return None
    p = os.path.join(item_dir, filename)
    return p if os.path.isfile(p) else None


def _find_pdfs_in_dir(item_dir: str) -> list:
    """Visszaadja a pdf/ almappában lévő PDF fájlok listáját (NEM popup.pdf)."""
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


def _merge_pdfs(paths: list[str]) -> tuple:
    """Pikepdf-fel összefűzi a paths listában lévő PDF-eket egy temp fájlba.
    Visszaad (tmp_path, "") sikernél, (None, hibaüz) hibánál.

    Windows-on a NamedTemporaryFile zárolja a fájlt amíg nyitva van, ezért
    mkstemp + os.close() használunk, így pikepdf szabadon tud menteni.
    """
    file_errors = []
    try:
        import pikepdf
        merged = pikepdf.Pdf.new()
        for p in paths:
            if os.path.isfile(p):
                try:
                    src = pikepdf.Pdf.open(p, suppress_warnings=True)
                    merged.pages.extend(src.pages)
                except Exception as e:
                    file_errors.append(f"{os.path.basename(p)}: {type(e).__name__}: {e}")
        if len(merged.pages) == 0:
            errs = " | ".join(file_errors) if file_errors else "Nincsenek betölthető PDF-ek"
            return None, errs
        # Windows-safe temp fájl: megnyitjuk, LEZÁRJUK, majd pikepdf ment bele
        fd, tmp_path = tempfile.mkstemp(suffix=".pdf")
        os.close(fd)  # fontos: zárjuk le mielőtt pikepdf megpróbál átnevezni!
        merged.save(tmp_path)
        return tmp_path, ""
    except Exception as e:
        return None, f"Hiba: {type(e).__name__}: {e}"


def _show_pdf_iframe(path: str):
    """PDF megjelenítés iframe-ben a fájlszerverről.
    A magasságot CSS-sel állítjuk (VIEWER_HEIGHT_CSS)."""
    if not path or not os.path.isfile(path):
        st.warning(f"📄 Nem található: `{os.path.basename(path) if path else '?'}`")
        return

    if _fs.is_running():
        try:
            url = _fs.get_pdf_url(path)
            if url:
                st.markdown(
                    f'<iframe src="{url}" width="100%"'
                    f' style="height:{VIEWER_HEIGHT_CSS};border:none;'
                    f'border-radius:6px;background:transparent;"'
                    f' type="application/pdf"></iframe>',
                    unsafe_allow_html=True,
                )
                st.caption(f"[📎 Megnyitás új lapon]({url})")
                return
        except Exception:
            pass

    # Fallback: letöltés gomb
    try:
        with open(path, "rb") as f:
            st.download_button(
                "📥 PDF letöltése", data=f.read(),
                file_name=os.path.basename(path),
                mime="application/pdf",
                key=f"dl_{hash(path)}",
            )
    except Exception as e:
        st.error(str(e))



# ── Popup HTML: Törzskönyv kinyerése és dialog megjelenítés ──────────────────

def _extract_torzskoenyv_html(popup_html: str) -> str:
    """BeautifulSoup-pal kinyeri a Törzskönyv tartalom-táblát (NovszerAdatokTable)
    a popup.html fájlból. Visszaadja a tisztított HTML-t saját CSS-sel.
    Ha nem találja, az egész body-t adja vissza.
    """
    from bs4 import BeautifulSoup

    with open(popup_html, "r", encoding="utf-8", errors="replace") as f:
        html = f.read()

    soup = BeautifulSoup(html, "html.parser")

    # Kinyerjük a tényleges adattáblát
    data_table = soup.find("table", id="NovszerAdatokTable")
    # Fejléc: a multiSelectPopupTable caption cellája ("Törzskönyv")
    caption_td = soup.find("td", class_="multiSelectPopupPanelCaption")
    caption_text = caption_td.get_text(strip=True) if caption_td else "Törzskönyv"

    if not data_table:
        # Fallback: a teljes InfoPanel div
        data_table = soup.find("div", id=lambda x: x and "InfoNovszerControl" in (x or ""))

    content_html = str(data_table) if data_table else "<p>Tartalom nem található.</p>"

    return f"""<!DOCTYPE html>
<html lang="hu">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: #0f172a;
    color: #e2e8f0;
    font-family: 'Segoe UI', Arial, sans-serif;
    font-size: 13px;
    padding: 0;
  }}
  .header {{
    background: linear-gradient(135deg, #1e40af, #1d4ed8);
    color: #fff;
    font-size: 15px;
    font-weight: 700;
    text-align: center;
    padding: 10px 16px;
    letter-spacing: 0.04em;
    border-radius: 8px 8px 0 0;
  }}
  .content-wrap {{
    border: 1px solid #1e293b;
    border-top: none;
    border-radius: 0 0 8px 8px;
    overflow: hidden;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
  }}
  tr {{ border-bottom: 1px solid #1e293b; }}
  tr:last-child {{ border-bottom: none; }}
  tr:nth-child(even) {{ background: #111827; }}
  tr:nth-child(odd)  {{ background: #0f172a; }}
  tr:hover {{ background: #1e293b; }}
  td {{
    padding: 7px 12px;
    vertical-align: top;
    line-height: 1.45;
  }}
  td:first-child {{
    color: #94a3b8;
    font-weight: 500;
    white-space: nowrap;
    width: 200px;
    min-width: 160px;
  }}
  td:last-child {{ color: #e2e8f0; }}
  /* Hatóanyag al-tábla */
  table table td {{ padding: 4px 8px; }}
  table table td:first-child {{
    color: #60a5fa;
    font-weight: 600;
    white-space: normal;
    width: auto;
  }}
  /* Elrejt: felesleges üres sorok, gombok */
  input[type=button], button {{ display: none !important; }}
  img {{ max-width: 20px; vertical-align: middle; }}
</style>
</head>
<body>
  <div class="header">🌿 {caption_text}</div>
  <div class="content-wrap">
    {content_html}
  </div>
</body>
</html>"""


@st.dialog("🌿 Törzskönyv", width="large")
def _popup_html_dialog(popup_html: str):
    """Felugró ablak a Törzskönyv táblával.
    BeautifulSoup-pal kinyeri csak a releváns tartalmat – nincs szükség
    a NÉBIH külső CSS/JS-jére, saját dark-theme stílussal renderel.
    """
    try:
        styled_html = _extract_torzskoenyv_html(popup_html)
        st.components.v1.html(styled_html, height=520, scrolling=True)
    except Exception as e:
        st.error(f"HTML megjelenítési hiba: {e}")


# ── Fő render ────────────────────────────────────────────────────────────────

def render(mirror_dir: str):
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

    popup_html = _find_file(item_dir, "popup.html")
    pdf_files = _find_pdfs_in_dir(item_dir)   # popup.pdf NEM szerepel itt

    # ── Fejléc: Vissza gomb | Szer neve | Státusz badge ──
    status = variant.get("status", "")
    dup_id = variant.get("duplicate_of_variant_id")
    dup_badge = (
        f' &nbsp;<span style="color:#8b5cf6;font-size:0.8em;">♊ Duplikátum → ID {dup_id}</span>'
        if dup_id else ""
    )

    hdr_back, hdr_name, hdr_status = st.columns([2, 5, 2])
    with hdr_back:
        if st.button("⬅ Vissza a kereséshez", key="back_btn"):
            st.session_state["current_page"] = "search"
            st.rerun()
    with hdr_name:
        st.markdown(
            f"<h2 style='margin:0;padding:4px 0;font-size:1.35em;line-height:1.2;'>"
            f"📋 {variant.get('name', '—')}</h2>",
            unsafe_allow_html=True,
        )
    with hdr_status:
        st.markdown(
            "<div style='padding-top:6px;'>" + get_status_badge_html(status) + dup_badge + "</div>",
            unsafe_allow_html=True,
        )

    st.markdown(
        "<hr style='margin:6px 0 10px;border-color:#1e293b;'>",
        unsafe_allow_html=True,
    )

    # ── Kéthasábos layout: bal [2] | jobb [5] ──
    left_col, right_col = st.columns([2, 5], gap="large")

    # ────────────── BAL HASÁB: metaadatok + doc összesség + popup ──────────────
    with left_col:
        # Metaadatok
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

        # Dokumentumok – csak fejléc + összesség (nincs egyedi bejegyzés)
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
                f"<div style='font-size:0.85em;padding:4px 0;'>"
                f"✅ {done} &nbsp; ❌ {failed} &nbsp; ⏳ {pending}</div>",
                unsafe_allow_html=True,
            )
        else:
            st.caption("Nincs dokumentum.")

        # Popup HTML gomb – st.dialog az alkalmazáson belül nyitja meg
        if popup_html:
            st.markdown(
                "<hr style='margin:10px 0;border-color:#1e293b;'>",
                unsafe_allow_html=True,
            )
            if st.button("🌿 Törzskönyv megnyitása", key="show_popup_html_btn"):
                _popup_html_dialog(popup_html)


    # ────────────── JOBB HASÁB: PDF viewer ──────────────
    with right_col:
        if not pdf_files:
            st.markdown(
                "<div style='display:flex;align-items:center;justify-content:center;"
                f"height:{VIEWER_HEIGHT_CSS};color:#4b5563;font-size:0.9em;'>"
                "Ehhez a variánshoz még nem töltöttek le PDF fájlokat.</div>",
                unsafe_allow_html=True,
            )
        else:
            # PDF választó selectbox
            MERGE_LABEL = "📚 Összefűzött nézet (minden PDF)"
            pdf_labels = []
            for i, p in enumerate(pdf_files, 1):
                fname = os.path.basename(p)
                kb = os.path.getsize(p) / 1024 if os.path.isfile(p) else 0
                pdf_labels.append((f"📑 {i}. {fname} ({kb:.0f} KB)", p))

            options = ["— Válassz PDF-et —", MERGE_LABEL] + [lbl for lbl, _ in pdf_labels]

            selected_label = st.selectbox(
                "Megjelenítendő PDF:",
                options,
                key="pdf_selector",
                label_visibility="visible",
            )

            if selected_label == "— Válassz PDF-et —":
                # Üres, átlátszó placeholder
                st.markdown(
                    "<div style='display:flex;align-items:center;justify-content:center;"
                    f"height:{VIEWER_HEIGHT_CSS};"
                    "border:1px dashed #1e293b;border-radius:8px;"
                    "color:#374151;font-size:0.9em;'>"
                    "📄 Válassz egy PDF-et a megjelenítéshez</div>",
                    unsafe_allow_html=True,
                )

            elif selected_label == MERGE_LABEL:
                # Összefűzött nézet: pikepdf merge
                merge_key = f"merged_pdf_{variant_id}"
                # Csak sikeres eredményt cache-elünk (hiba esetén mindig újra próbál)
                if merge_key not in st.session_state:
                    with st.spinner("PDF-ek összefűzése…"):
                        merged_path, err_msg = _merge_pdfs([p for _, p in pdf_labels])
                    if merged_path:
                        st.session_state[merge_key] = merged_path
                    else:
                        st.error(f"Összefűzési hiba: {err_msg}")

                merged_path = st.session_state.get(merge_key)
                if merged_path and os.path.isfile(merged_path):
                    _show_pdf_iframe(merged_path)

            else:
                # Egyetlen PDF
                pdf_map = dict(pdf_labels)
                selected_path = pdf_map.get(selected_label)
                if selected_path:
                    _show_pdf_iframe(selected_path)
                else:
                    st.warning("A kiválasztott PDF nem található.")
