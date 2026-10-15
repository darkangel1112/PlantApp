import sqlite3
import os
import pandas as pd
from typing import Optional


def _get_db_path(mirror_dir: str) -> str:
    return os.path.join(mirror_dir, "data", "nebih_mirror.sqlite")


def check_db(mirror_dir: str) -> tuple:
    """Ellenőrzi hogy a tükör könyvtár és az adatbázis elérhető-e.
    Visszatér: (ok: bool, message: str)
    """
    if not mirror_dir or not os.path.isdir(mirror_dir):
        return False, f"A tükör könyvtár nem létezik: {mirror_dir}"

    db_path = _get_db_path(mirror_dir)
    if not os.path.isfile(db_path):
        return False, f"Adatbázis fájl nem található: {db_path}"

    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        c = conn.cursor()
        c.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = {row[0] for row in c.fetchall()}
        conn.close()
        required = {'variants', 'documents', 'runs'}
        missing = required - tables
        if missing:
            return False, f"Hiányzó táblák: {missing}"
        return True, "OK"
    except Exception as e:
        return False, f"Adatbázis megnyitási hiba: {e}"


def _get_conn(mirror_dir: str):
    db_path = _get_db_path(mirror_dir)
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _get_variant_columns(mirror_dir: str) -> set:
    try:
        conn = _get_conn(mirror_dir)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(variants)")}
        conn.close()
        return columns
    except Exception:
        return set()


def get_distinct_values(mirror_dir: str, column: str) -> list:
    """Egy oszlop distinct értékeit adja vissza (dropdown szűrőhöz)."""
    allowed = {'product_type', 'purpose', 'status'}
    if column not in allowed:
        return []
    try:
        conn = _get_conn(mirror_dir)
        c = conn.cursor()
        c.execute(
            f"SELECT DISTINCT {column} FROM variants "
            f"WHERE {column} IS NOT NULL AND TRIM({column}) != '' "
            f"ORDER BY {column}"
        )
        result = [row[0] for row in c.fetchall()]
        conn.close()
        return result
    except Exception:
        return []


def get_variants(mirror_dir: str, filters: dict, offset: int = 0, limit: int = 50) -> tuple:
    """Szűrt variáns lista visszaadása DataFrame-ként + teljes találati szám.

    filters kulcsok: name, active_substance, product_type, purpose,
                     permit_number, status, hide_duplicates, only_duplicates
    """
    variant_columns = _get_variant_columns(mirror_dir)
    where_clauses = []
    params = []

    if filters.get('name'):
        where_clauses.append("LOWER(v.name) LIKE ?")
        params.append(f"%{filters['name'].lower()}%")

    if filters.get('active_substance'):
        where_clauses.append("LOWER(v.active_substance) LIKE ?")
        params.append(f"%{filters['active_substance'].lower()}%")

    if filters.get('product_type'):
        where_clauses.append("v.product_type = ?")
        params.append(filters['product_type'])

    if filters.get('purpose'):
        where_clauses.append("v.purpose = ?")
        params.append(filters['purpose'])

    if filters.get('permit_number'):
        where_clauses.append("LOWER(v.permit_number) LIKE ?")
        params.append(f"%{filters['permit_number'].lower()}%")

    if filters.get('status') and filters['status'] != 'mind':
        where_clauses.append("v.status = ?")
        params.append(filters['status'])

    if (
        filters.get('drone_application')
        and filters['drone_application'] != 'mind'
        and 'drone_application' in variant_columns
    ):
        where_clauses.append("v.drone_application = ?")
        params.append(filters['drone_application'])

    if filters.get('hide_duplicates'):
        where_clauses.append("v.duplicate_of_variant_id IS NULL")
    elif filters.get('only_duplicates'):
        where_clauses.append("v.duplicate_of_variant_id IS NOT NULL")

    where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
    optional_columns = (
        "validity_status",
        "akg",
        "aop_1_bee_risk",
        "aop_4_rotation",
        "aop_5_biological_agent",
        "organic",
        "drone_application",
    )
    optional_select = ",\n                ".join(
        f"v.{column}" if column in variant_columns else f"NULL AS {column}"
        for column in optional_columns
    )

    try:
        conn = _get_conn(mirror_dir)

        count_sql = f"SELECT COUNT(*) FROM variants v {where_sql}"
        total = conn.execute(count_sql, params).fetchone()[0]

        data_sql = f"""
            SELECT
                v.id,
                v.name,
                v.permit_number,
                v.permit_type,
                v.permit_validity,
                v.active_substance,
                v.product_type,
                v.purpose,
                COALESCE(v.validity, v.permit_validity) as validity,
                {optional_select},
                v.status,
                v.duplicate_of_variant_id,
                v.item_dir,
                v.last_seen_at,
                v.last_popup_download_at,
                COUNT(d.id) as doc_total,
                SUM(CASE WHEN d.status = 'done' THEN 1 ELSE 0 END) as doc_done,
                SUM(CASE WHEN d.status = 'failed' THEN 1 ELSE 0 END) as doc_failed,
                SUM(CASE WHEN d.status IN ('pending','retry_pending') THEN 1 ELSE 0 END) as doc_pending
            FROM variants v
            LEFT JOIN documents d ON d.variant_id = v.id
            {where_sql}
            GROUP BY v.id
            ORDER BY v.name COLLATE NOCASE ASC
            LIMIT ? OFFSET ?
        """
        df = pd.read_sql_query(data_sql, conn, params=params + [limit, offset])
        conn.close()
        return df, total
    except Exception as e:
        return pd.DataFrame(), 0


def get_variant_detail(mirror_dir: str, variant_id: int) -> Optional[dict]:
    try:
        conn = _get_conn(mirror_dir)
        c = conn.cursor()
        c.execute("SELECT * FROM variants WHERE id = ?", (variant_id,))
        row = c.fetchone()
        conn.close()
        return dict(row) if row else None
    except Exception:
        return None


def get_documents_for_variant(mirror_dir: str, variant_id: int) -> list:
    try:
        conn = _get_conn(mirror_dir)
        c = conn.cursor()
        c.execute(
            "SELECT * FROM documents WHERE variant_id = ? ORDER BY id",
            (variant_id,)
        )
        rows = [dict(r) for r in c.fetchall()]
        conn.close()
        return rows
    except Exception:
        return []


def get_db_stats(mirror_dir: str) -> dict:
    try:
        conn = _get_conn(mirror_dir)
        c = conn.cursor()
        stats = {}

        c.execute("SELECT status, COUNT(*) as cnt FROM variants GROUP BY status")
        stats['variants_by_status'] = {row[0]: row[1] for row in c.fetchall()}

        c.execute("SELECT status, COUNT(*) as cnt FROM documents GROUP BY status")
        stats['documents_by_status'] = {row[0]: row[1] for row in c.fetchall()}

        # Összesített számok – ignored nélkül
        c.execute("SELECT COUNT(*) FROM variants WHERE status != 'ignored'")
        stats['total_variants'] = c.fetchone()[0]

        c.execute("SELECT COUNT(*) FROM documents WHERE status != 'ignored'")
        stats['total_documents'] = c.fetchone()[0]

        c.execute("SELECT COUNT(*) FROM variants WHERE duplicate_of_variant_id IS NOT NULL")
        stats['total_duplicates'] = c.fetchone()[0]

        # Ignored számok (külön)
        c.execute("SELECT COUNT(*) FROM variants WHERE status = 'ignored'")
        stats['ignored_variants'] = c.fetchone()[0]

        c.execute("SELECT COUNT(*) FROM documents WHERE status = 'ignored'")
        stats['ignored_documents'] = c.fetchone()[0]

        conn.close()
        return stats
    except Exception:
        return {}


def get_recent_runs(mirror_dir: str, limit: int = 10) -> list:
    try:
        conn = _get_conn(mirror_dir)
        c = conn.cursor()
        c.execute(
            """SELECT id, mode, status, started_at, finished_at,
                      total_list_pages, total_variants, processed_variants,
                      downloaded_documents, failed_documents
               FROM runs ORDER BY id DESC LIMIT ?""",
            (limit,)
        )
        rows = [dict(r) for r in c.fetchall()]
        conn.close()
        return rows
    except Exception:
        return []


_ERROR_TYPE_MAP = [
    ("Nem talalhato a megfelelo sor",   "\U0001f6ab Nincs benne a NEBIH-ben"),
    ("Nem található a megfelelő sor",   "\U0001f6ab Nincs benne a NÉBIH-ben"),
    ("Nem PDF tartalom",                "\U0001f4c4 PDF nem elérhető a szerveren"),
    ("TimeoutError",                    "\u23f0 Időtúllépés (szerver nem válaszolt)"),
    ("ConnectionError",                 "\U0001f4f5 Hálózati hiba"),
]


def _classify_error(last_error: str) -> str:
    """Hiba szöveg általánosítása ember-barát címkére."""
    if not last_error:
        return "\u2753 Ismeretlen hiba"
    for keyword, label in _ERROR_TYPE_MAP:
        if keyword.lower() in last_error.lower():
            return label
    short = last_error[:80].replace('\n', ' ')
    return f"\u26a0\ufe0f {short}"


def get_failed_items(mirror_dir: str) -> dict:
    """Visszaadja az összes failed státuszú variánst és dokumentumot,
    ember-barát hiba címkével ellátva. A maintenance dialog használja.
    """
    try:
        conn = _get_conn(mirror_dir)
        c = conn.cursor()

        c.execute("""
            SELECT id, name, permit_number, permit_type, error_count, last_error
            FROM variants
            WHERE status = 'failed'
            ORDER BY name COLLATE NOCASE
        """)
        raw_variants = [dict(r) for r in c.fetchall()]

        c.execute("""
            SELECT d.id, d.document_name, d.document_url,
                   d.error_count, d.last_error,
                   v.name as variant_name, v.permit_number
            FROM documents d
            JOIN variants v ON v.id = d.variant_id
            WHERE d.status = 'failed'
            ORDER BY v.name COLLATE NOCASE, d.document_name COLLATE NOCASE
        """)
        raw_docs = [dict(r) for r in c.fetchall()]
        conn.close()

        for v in raw_variants:
            v['error_label'] = _classify_error(v.get('last_error', ''))
        for d in raw_docs:
            d['error_label'] = _classify_error(d.get('last_error', ''))

        return {'variants': raw_variants, 'documents': raw_docs}
    except Exception:
        return {'variants': [], 'documents': []}
