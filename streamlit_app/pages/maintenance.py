"""Tükör karbantartás oldal – DB statisztikák, pipeline vezérlés, log tail."""
import time
import streamlit as st
from streamlit_app.db_reader import get_db_stats, get_recent_runs
from streamlit_app.components.status_badges import get_status_badge_html, get_status_emoji
import streamlit_app.pipeline_runner as runner

# Automatikus frissítés futás alatt (ms)
_AUTO_REFRESH_MS = 3000


def _stat_card(label: str, value, color: str = "#f9fafb"):
    st.markdown(
        f"<div style='"
        f"background:#111827;border:1px solid #1f2937;border-radius:10px;"
        f"padding:16px 20px;text-align:center;'>"
        f"<div style='font-size:2em;font-weight:700;color:{color};'>{value}</div>"
        f"<div style='color:#9ca3af;font-size:0.88em;margin-top:4px;'>{label}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )


def render(mirror_dir: str):
    st.markdown("## 🛠️ Tükör karbantartás")

    # ---- DB statisztikák ----
    stats = get_db_stats(mirror_dir)
    v_by_s = stats.get("variants_by_status", {})
    d_by_s = stats.get("documents_by_status", {})

    st.markdown("### 📊 Adatbázis állapot")
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        _stat_card("Variánsok összesen", stats.get("total_variants", 0), "#60a5fa")
    with c2:
        _stat_card("Popup kész", v_by_s.get("done", 0), "#22c55e")
    with c3:
        _stat_card("Popup hibás", v_by_s.get("failed", 0), "#ef4444")
    with c4:
        _stat_card("Popup várakozik", v_by_s.get("pending", 0) + v_by_s.get("retry_pending", 0), "#f59e0b")
    with c5:
        _stat_card("Duplikátumok", stats.get("total_duplicates", 0), "#8b5cf6")

    c6, c7, c8, c9, _ = st.columns(5)
    with c6:
        _stat_card("PDF összesen", stats.get("total_documents", 0), "#60a5fa")
    with c7:
        _stat_card("PDF letöltve", d_by_s.get("done", 0), "#22c55e")
    with c8:
        _stat_card("PDF hibás", d_by_s.get("failed", 0), "#ef4444")
    with c9:
        _stat_card("PDF várakozik", d_by_s.get("pending", 0) + d_by_s.get("retry_pending", 0), "#f59e0b")

    st.divider()

    # ---- Pipeline vezérlés ----
    st.markdown("### 🚀 Pipeline vezérlés")

    is_running = runner.is_running()
    last_status = runner.get_last_status()

    if is_running:
        st.markdown(
            get_status_badge_html("running") + " &nbsp; Pipeline fut…",
            unsafe_allow_html=True,
        )
        if st.button("⏹ Leállítás", type="secondary", use_container_width=False):
            runner.stop_pipeline()
            st.warning("Leállítási kérés elküldve…")
    else:
        status_badge = get_status_badge_html(last_status)
        st.markdown(
            f"Pipeline állapota: {status_badge}",
            unsafe_allow_html=True,
        )
        st.markdown("")

        # Tesztlimitek
        with st.expander("⚙️ Futási beállítások (opcionális tesztlimitek)", expanded=False):
            lc1, lc2, lc3 = st.columns(3)
            with lc1:
                max_pages = st.number_input(
                    "Max. listaoldalak", min_value=0, value=0, step=1,
                    help="0 = korlátlan", key="limit_pages"
                )
            with lc2:
                max_variants = st.number_input(
                    "Max. variánsok (popup)", min_value=0, value=0, step=1,
                    help="0 = korlátlan", key="limit_variants"
                )
            with lc3:
                max_pdfs = st.number_input(
                    "Max. PDF-ek", min_value=0, value=0, step=1,
                    help="0 = korlátlan", key="limit_pdfs"
                )

        limits = {
            "max_pages": int(max_pages) if max_pages > 0 else None,
            "max_variants": int(max_variants) if max_variants > 0 else None,
            "max_pdfs": int(max_pdfs) if max_pdfs > 0 else None,
        }
        is_unlimited = all(v is None for v in limits.values())

        bcol1, bcol2, bcol3 = st.columns(3)

        with bcol1:
            if st.button("🔄 Frissítés / Teljes tükrözés", use_container_width=True, type="primary"):
                if is_unlimited:
                    st.session_state["confirm_mode"] = "full_sync"
                else:
                    ok, msg = runner.start_pipeline("full_sync", mirror_dir, **limits)
                    st.success(msg) if ok else st.error(msg)
                    st.rerun()

        with bcol2:
            if st.button("▶ Folytatás (Resume)", use_container_width=True):
                if is_unlimited:
                    st.session_state["confirm_mode"] = "resume"
                else:
                    ok, msg = runner.start_pipeline("resume", mirror_dir, **limits)
                    st.success(msg) if ok else st.error(msg)
                    st.rerun()

        with bcol3:
            if st.button("🔁 Hibás elemek újrapróbálása", use_container_width=True):
                if is_unlimited:
                    st.session_state["confirm_mode"] = "retry"
                else:
                    ok, msg = runner.start_pipeline("retry", mirror_dir, **limits)
                    st.success(msg) if ok else st.error(msg)
                    st.rerun()

        # Megerősítési dialog korlátlan futásnál
        confirm_mode = st.session_state.get("confirm_mode")
        if confirm_mode:
            mode_labels = {
                "full_sync": "Teljes tükrözés (korlátlan)",
                "resume": "Folytatás (korlátlan)",
                "retry": "Hibás elemek újrapróbálása (korlátlan)",
            }
            st.warning(
                f"⚠️ **{mode_labels.get(confirm_mode, confirm_mode)}** – "
                "Ez korlátlan futás, akár több óra is lehet. Biztosan indítod?"
            )
            cc1, cc2 = st.columns(2)
            with cc1:
                if st.button("✅ Igen, indítás", type="primary", use_container_width=True):
                    ok, msg = runner.start_pipeline(confirm_mode, mirror_dir, **limits)
                    del st.session_state["confirm_mode"]
                    st.success(msg) if ok else st.error(msg)
                    st.rerun()
            with cc2:
                if st.button("❌ Mégse", use_container_width=True):
                    del st.session_state["confirm_mode"]
                    st.rerun()

    st.divider()

    # ---- Log tail ----
    st.markdown("### 📜 Pipeline napló")
    log_lines = runner.get_log_lines(max_lines=120)

    if log_lines:
        log_text = "\n".join(log_lines)
        st.code(log_text, language=None)
    else:
        st.caption("Nincs log üzenet (a pipeline napló itt jelenik meg futás közben).")

    # Auto-refresh futás közben
    if is_running:
        time.sleep(0.1)
        st.markdown(
            f"<script>setTimeout(()=>window.location.reload(), {_AUTO_REFRESH_MS});</script>",
            unsafe_allow_html=True,
        )

    st.divider()

    # ---- Futások history ----
    st.markdown("### 📋 Legutóbbi futások")
    runs = get_recent_runs(mirror_dir, limit=10)

    if not runs:
        st.info("Még nem volt pipeline futás.")
        return

    for run in runs:
        mode_label = {
            "full_sync": "🔄 Teljes tükrözés",
            "resume": "▶ Folytatás",
            "retry": "🔁 Újrapróbálás",
        }.get(run.get("mode", ""), run.get("mode", "?"))

        status = run.get("status", "?")
        badge = get_status_badge_html(status)

        started = (run.get("started_at") or "")[:16].replace("T", " ")
        finished = (run.get("finished_at") or "—")[:16].replace("T", " ")

        st.markdown(
            f"<div style='background:#111827;border:1px solid #1f2937;"
            f"border-radius:8px;padding:10px 16px;margin-bottom:6px;"
            f"display:flex;gap:16px;align-items:center;flex-wrap:wrap;'>"
            f"<span style='color:#60a5fa;font-weight:600;'>#{run['id']}</span>"
            f"<span style='color:#f9fafb;'>{mode_label}</span>"
            f"{badge}"
            f"<span style='color:#6b7280;font-size:0.85em;'>🕐 {started} → {finished}</span>"
            f"<span style='color:#9ca3af;font-size:0.85em;'>"
            f"Variánsok: {run.get('total_variants', 0)} | "
            f"PDF: {run.get('downloaded_documents', 0)}"
            f"</span>"
            f"</div>",
            unsafe_allow_html=True,
        )
