"""Keresési oldal – szűrők + lapozott variáns lista."""
import streamlit as st
from streamlit_app.db_reader import get_variants, get_distinct_values
from streamlit_app.components.status_badges import get_status_emoji

PAGE_SIZE = 50


def render(mirror_dir: str):
    st.markdown("## 🔍 Keresés")

    # ---- Szűrő panel ----
    with st.expander("🎛️ Szűrők", expanded=True):
        col1, col2, col3 = st.columns(3)

        with col1:
            name_filter = st.text_input(
                "Szer neve (tartalmazza)", key="filter_name"
            )
            permit_filter = st.text_input(
                "Engedélyszám", key="filter_permit"
            )

        with col2:
            substance_filter = st.text_input(
                "Hatóanyag (tartalmazza)", key="filter_substance"
            )
            product_types = [""] + get_distinct_values(mirror_dir, "product_type")
            product_type_filter = st.selectbox(
                "Termék típusa", product_types, key="filter_product_type"
            )

        with col3:
            purposes = [""] + get_distinct_values(mirror_dir, "purpose")
            purpose_filter = st.selectbox(
                "Felhasználás célja", purposes, key="filter_purpose"
            )
            drone_filter = st.selectbox(
                "Drónos kijuttatás",
                ["mind", "Igen", "Nem", "Lejárt"],
                key="filter_drone_application",
            )
            status_opts = [
                "mind", "pending", "done", "failed",
                "retry_pending", "in_progress"
            ]
            status_filter = st.selectbox(
                "Popup státusz", status_opts, key="filter_status"
            )

        dc1, dc2, _, btn_col = st.columns([1, 1, 1, 1])
        with dc1:
            hide_dup = st.checkbox("Duplikátok elrejtése", key="filter_hide_dup")
        with dc2:
            only_dup = st.checkbox(
                "Csak duplikátok", key="filter_only_dup",
                disabled=hide_dup
            )
        with btn_col:
            search_btn = st.button("🔍 Keresés", type="primary", width="stretch")

    if search_btn:
        st.session_state["search_page"] = 0

    if "search_page" not in st.session_state:
        st.session_state["search_page"] = 0

    # ---- Lekérdezés ----
    filters = {
        "name": name_filter,
        "active_substance": substance_filter,
        "product_type": product_type_filter,
        "purpose": purpose_filter,
        "permit_number": permit_filter,
        "status": status_filter,
        "drone_application": drone_filter,
        "hide_duplicates": hide_dup and not only_dup,
        "only_duplicates": only_dup and not hide_dup,
    }

    page = st.session_state["search_page"]
    offset = page * PAGE_SIZE
    df, total = get_variants(mirror_dir, filters, offset=offset, limit=PAGE_SIZE)

    total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)

    st.markdown(
        f"**{total:,} találat** &nbsp;|&nbsp; {page + 1} / {total_pages}. oldal",
        unsafe_allow_html=True,
    )

    if df.empty:
        st.info("Nincs találat a megadott szűrőkkel.")
        return

    # ---- Megjelenített oszlopok ----
    display_df = df[
        ["id", "name", "permit_number", "active_substance", "product_type",
         "purpose", "validity", "validity_status", "akg", "aop_1_bee_risk", "aop_4_rotation",
         "aop_5_biological_agent", "organic", "drone_application", "status",
         "duplicate_of_variant_id", "doc_done", "doc_failed", "doc_pending"]
    ].copy()

    display_df.rename(columns={
        "name": "Szer neve",
        "permit_number": "Engedélyszám",
        "active_substance": "Hatóanyag",
        "product_type": "Típus",
        "purpose": "Rendeltetés",
        "validity": "Érvényesség",
        "akg": "AKG",
        "aop_1_bee_risk": "AÖP 1 Méh vesz.",
        "aop_4_rotation": "AÖP 4 forg. nélk.",
        "aop_5_biological_agent": "AÖP 5 biológiai ágens",
        "organic": "Öko",
        "drone_application": "Drón",
        "status": "Státusz",
    }, inplace=True)

    def format_validity(row):
        date = str(row["Érvényesség"] or "").strip()
        status = str(row["validity_status"] or "").strip()
        if date.casefold() == "nan":
            date = ""
        if status.casefold() == "nan":
            status = ""
        if date and status:
            return f"{date} ({status})"
        return date or "—"

    display_df["Érvényesség"] = display_df.apply(format_validity, axis=1)

    display_df["Státusz"] = display_df["Státusz"].apply(
        lambda s: f"{get_status_emoji(s)} {s or '-'}"
    )
    display_df["PDF"] = display_df.apply(
        lambda r: (
            f"✅{int(r.get('doc_done') or 0)} "
            f"❌{int(r.get('doc_failed') or 0)} "
            f"⏳{int(r.get('doc_pending') or 0)}"
        ),
        axis=1,
    )
    display_df["Dup"] = display_df["duplicate_of_variant_id"].apply(
        lambda x: "♊" if x else ""
    )

    status_columns = [
        "AKG", "AÖP 1 Méh vesz.", "AÖP 4 forg. nélk.",
        "AÖP 5 biológiai ágens", "Öko", "Drón",
    ]
    status_labels = {"Igen": "✅ Igen", "Nem": "❌ Nem", "Lejárt": "⏳ Lejárt"}
    for column in status_columns:
        display_df[column] = display_df[column].apply(
            lambda value: status_labels.get(value, "—")
        )

    show_cols = [
        "Szer neve", "Hatóanyag", "Típus", "Rendeltetés", "Érvényesség",
        "AKG", "AÖP 1 Méh vesz.", "AÖP 4 forg. nélk.",
        "AÖP 5 biológiai ágens", "Öko", "Drón", "Engedélyszám",
        "Státusz", "PDF", "Dup"
    ]

    # Kattintható táblázat
    event = st.dataframe(
        display_df[show_cols],
        width="stretch",
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        height=580,
    )

    # Sor kiválasztás → detail oldal
    if event and event.selection and event.selection.rows:
        idx = event.selection.rows[0]
        if idx < len(df):
            selected_id = int(df.iloc[idx]["id"])
            st.session_state["selected_variant_id"] = selected_id
            st.session_state["current_page"] = "detail"
            st.rerun()

    # ---- Lapozó ----
    p_prev, p_info, p_next = st.columns([1, 2, 1])
    with p_prev:
        if st.button("◀ Előző", disabled=(page == 0), width="stretch"):
            st.session_state["search_page"] = max(0, page - 1)
            st.rerun()
    with p_info:
        st.markdown(
            f"<p style='text-align:center;padding-top:8px;color:#9ca3af;'>"
            f"{page + 1} / {total_pages}</p>",
            unsafe_allow_html=True,
        )
    with p_next:
        if st.button(
            "Következő ▶", disabled=(page >= total_pages - 1), width="stretch"
        ):
            st.session_state["search_page"] = page + 1
            st.rerun()
