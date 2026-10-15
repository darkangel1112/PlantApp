"""
NÉBIH PlantApp – Streamlit offline böngésző
Logika modul – a browser.py hívja meg a main() függvényt.

FONTOS: Ez a fájl nem futtatható közvetlenül streamlit run-nal,
        mert az app/ csomag névütközést okozna.
        Használd: streamlit run browser.py
"""
import os
import sys

# PlantApp gyökér biztosítása sys.path-ban
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st
from app.config import DEFAULT_TARGET_DIR
from streamlit_app.db_reader import check_db
from streamlit_app.components.status_badges import get_status_badge_html
import streamlit_app.pipeline_runner as runner
import streamlit_app.file_server as file_server

# ── Globális CSS (konstans, main()-ben alkalmazzuk) ──────────────────────────
_GLOBAL_CSS = """
<style>
  html, body, [class*="css"] { font-family: 'Segoe UI', Arial, sans-serif; }
  section[data-testid="stSidebar"] {
    background: #0f172a !important;
    border-right: 1px solid #1e293b;
  }
  section[data-testid="stSidebar"] * { color: #e2e8f0 !important; }
  .stApp { background: #0a0f1e; }
  [data-testid="stMetric"] {
    background: #111827;
    border: 1px solid #1f2937;
    border-radius: 10px;
    padding: 12px 16px;
  }
  [data-testid="stDataFrame"] thead th {
    background: #1e293b !important;
    color: #94a3b8 !important;
    font-size: 0.82em !important;
    text-transform: uppercase;
    letter-spacing: 0.05em;
  }
  .stButton > button {
    border-radius: 8px;
    font-weight: 500;
    transition: all 0.15s ease;
  }
  .stButton > button:hover { transform: translateY(-1px); }
  [data-testid="stExpander"] {
    border: 1px solid #1e293b !important;
    border-radius: 10px !important;
    background: #0f172a !important;
  }
  hr { border-color: #1e293b !important; }
  ::-webkit-scrollbar { width: 6px; height: 6px; }
  ::-webkit-scrollbar-track { background: #0f172a; }
  ::-webkit-scrollbar-thumb { background: #334155; border-radius: 3px; }

  /* ── Fő tartalomterület feljebb (Deploy gombbal egy vonalba) ── */
  header[data-testid="stHeader"] {
    background: transparent !important;
  }
  .main .block-container {
    padding-top: 1rem !important;
    padding-bottom: 0.5rem !important;
  }

  /* ── Dialog / Modal átlátszó glassmorphism stílus ── */
  div[data-baseweb="modal"] > div:first-child {
    background-color: rgba(5, 10, 20, 0.65) !important;
    backdrop-filter: blur(6px);
  }
  div[data-baseweb="dialog"] {
    background: rgba(10, 15, 30, 0.92) !important;
    border: 1px solid #1e293b !important;
    border-radius: 14px !important;
    box-shadow: 0 25px 60px rgba(0,0,0,0.6) !important;
    backdrop-filter: blur(10px);
  }
  div[data-baseweb="dialog"] [data-testid="stDialogTitle"] {
    color: #60a5fa !important;
    font-weight: 600;
  }
  div[data-baseweb="dialog"] [data-testid="stDialogContent"] {
    background: transparent !important;
  }

  /* ── Keresési mezők: input és selectbox keretek ── */
  [data-testid="stExpander"] input[type="text"],
  [data-testid="stExpander"] textarea,
  [data-testid="stExpander"] [data-baseweb="input"] > div,
  [data-testid="stExpander"] [data-baseweb="base-input"] {
    background: #111827 !important;
    border: 1px solid #334155 !important;
    border-radius: 8px !important;
    color: #e2e8f0 !important;
    transition: border-color 0.2s ease, box-shadow 0.2s ease !important;
  }
  [data-testid="stExpander"] input[type="text"]:focus,
  [data-testid="stExpander"] textarea:focus,
  [data-testid="stExpander"] [data-baseweb="base-input"]:focus-within {
    border-color: #3b82f6 !important;
    box-shadow: 0 0 0 3px rgba(59,130,246,0.15) !important;
    outline: none !important;
  }
  /* selectbox (legördülő) keret */
  [data-testid="stExpander"] [data-baseweb="select"] > div:first-child {
    background: #111827 !important;
    border: 1px solid #334155 !important;
    border-radius: 8px !important;
    color: #e2e8f0 !important;
    transition: border-color 0.2s ease, box-shadow 0.2s ease !important;
  }
  [data-testid="stExpander"] [data-baseweb="select"] > div:first-child:hover {
    border-color: #4b6b8b !important;
  }
  [data-testid="stExpander"] [data-baseweb="select"] > div:first-child:focus-within {
    border-color: #3b82f6 !important;
    box-shadow: 0 0 0 3px rgba(59,130,246,0.15) !important;
  }
</style>
"""



# ── Session state init ────────────────────────────────────────────────────────
def _init_state():
    mirror = _detect_mirror_dir()
    defaults = {
        "current_page": "search",
        "selected_variant_id": None,
        "search_page": 0,
        "mirror_dir": mirror,
        "file_server_port": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    # Fájlszerver indítása (PDF megjelenítéshez)
    current_mirror = st.session_state["mirror_dir"]
    if os.path.isdir(current_mirror) and not file_server.is_running():
        try:
            port = file_server.start_file_server(current_mirror)
            st.session_state["file_server_port"] = port
        except Exception:
            pass


def _detect_mirror_dir() -> str:
    """Megpróbálja automatikusan megtalálni a tükör mappát."""
    candidates = [
        DEFAULT_TARGET_DIR,
        os.path.join(_ROOT, "..", "Nebih_offline_Tukor"),
        os.path.join(_ROOT, "Nebih_offline_Tukor"),
        os.path.join(_ROOT, "mirror"),
    ]
    for c in candidates:
        c = os.path.abspath(c)
        db = os.path.join(c, "data", "nebih_mirror.sqlite")
        if os.path.isfile(db):
            return c
    # Fallback: első érvényes mappa
    for c in candidates:
        if os.path.isdir(os.path.abspath(c)):
            return os.path.abspath(c)
    return os.path.abspath(candidates[0])


# ── Sidebar ──────────────────────────────────────────────────────────────────
def _render_sidebar():
    with st.sidebar:
        # Logo / cím
        st.markdown("""
        <div style='padding:16px 0 8px;text-align:center;'>
          <div style='font-size:2.2em;'>🌿</div>
          <div style='font-size:1.1em;font-weight:700;color:#60a5fa;'>PlantApp</div>
          <div style='font-size:0.75em;color:#64748b;'>NÉBIH offline tükör</div>
        </div>
        """, unsafe_allow_html=True)

        st.divider()

        # Navigáció
        nav_items = [
            ("🔍 Keresés", "search"),
            ("🛠️ Karbantartás", "maintenance"),
            ("❔ Súgó", "help"),
        ]
        for label, page_id in nav_items:
            is_active = st.session_state["current_page"] == page_id
            btn_type = "primary" if is_active else "secondary"
            if st.button(label, key=f"nav_{page_id}", width="stretch", type=btn_type):
                st.session_state["current_page"] = page_id
                st.rerun()

        st.divider()

        # Tükör mappa konfig
        st.markdown("**📂 Tükör mappa**")
        mirror_dir_input = st.text_input(
            "Elérési út",
            value=st.session_state["mirror_dir"],
            key="mirror_dir_input",
            label_visibility="collapsed",
        )
        if mirror_dir_input != st.session_state["mirror_dir"]:
            if st.button("✔ Alkalmaz", width="stretch"):
                st.session_state["mirror_dir"] = mirror_dir_input
                st.rerun()

        # DB státusz
        mirror_dir = st.session_state["mirror_dir"]
        ok, msg = check_db(mirror_dir)
        if ok:
            st.markdown(
                "<div style='color:#22c55e;font-size:0.82em;padding:4px 0;'>✅ Adatbázis elérhető</div>",
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f"<div style='color:#ef4444;font-size:0.82em;padding:4px 0;'>❌ {msg}</div>",
                unsafe_allow_html=True,
            )

        # PDF fájlszerver státusz
        fs_port = st.session_state.get("file_server_port")
        if file_server.is_running() and fs_port:
            st.markdown(
                f"<div style='color:#60a5fa;font-size:0.78em;padding:2px 0;'>📡 PDF szerver: :{fs_port}</div>",
                unsafe_allow_html=True,
            )

        # Pipeline futás jelző
        st.divider()
        if runner.is_running():
            st.markdown(
                get_status_badge_html("running") + " &nbsp;Pipeline fut…",
                unsafe_allow_html=True,
            )
            if st.button("⏹ Leállítás", width="stretch", type="secondary"):
                runner.stop_pipeline()
                st.warning("Leállítási kérés elküldve.")
        else:
            last = runner.get_last_status()
            if last != "idle":
                st.markdown(
                    get_status_badge_html(last),
                    unsafe_allow_html=True,
                )

        st.divider()
        st.caption("PlantApp v1.0 · dev ág")


# ── Főprogram ────────────────────────────────────────────────────────────────
def main():
    # Oldal konfig – csak egyszer hívható, az első Streamlit hívásnak kell lennie
    st.set_page_config(
        page_title="NÉBIH PlantApp",
        page_icon="🌿",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(_GLOBAL_CSS, unsafe_allow_html=True)
    _init_state()
    _render_sidebar()

    mirror_dir = st.session_state["mirror_dir"]
    ok, db_msg = check_db(mirror_dir)
    current_page = st.session_state["current_page"]

    # Ha nincs DB és nem a karbantartás oldalon vagyunk
    if not ok and current_page not in ("maintenance", "help"):
        st.markdown(
            f"""
            <div style='background:#1a0a0a;border:1px solid #7f1d1d;border-radius:12px;
                        padding:32px;text-align:center;margin:40px auto;max-width:600px;'>
              <div style='font-size:3em;margin-bottom:12px;'>⚠️</div>
              <h2 style='color:#fca5a5;'>Adatbázis nem elérhető</h2>
              <p style='color:#9ca3af;'>{db_msg}</p>
              <p style='color:#6b7280;font-size:0.9em;'>
                A Karbantartás oldalon elindíthatod a teljes tükrözést.
              </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if st.button("🛠️ Ugrás a Karbantartás oldalra", type="primary"):
            st.session_state["current_page"] = "maintenance"
            st.rerun()
        return

    # Oldal routing
    if current_page == "search":
        from streamlit_app.pages import search
        search.render(mirror_dir)

    elif current_page == "detail":
        from streamlit_app.pages import detail
        detail.render(mirror_dir)

    elif current_page == "maintenance":
        from streamlit_app.pages import maintenance
        maintenance.render(mirror_dir)

    elif current_page == "help":
        from streamlit_app.pages import help
        help.render()

    else:
        st.error(f"Ismeretlen oldal: {current_page}")
        st.session_state["current_page"] = "search"
        st.rerun()


if __name__ == "__main__":
    main()
