import sqlite3
import os
import logging
from contextlib import contextmanager
from datetime import datetime
from app.config import DEFAULT_TARGET_DIR
from app.identity import list_identity, make_list_variant_key

logger = logging.getLogger(__name__)

class DatabaseManager:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._init_db()
        self._migrate_db()

    @contextmanager
    def _get_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self):
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with self._get_conn() as conn:
            c = conn.cursor()

            c.execute('''
                CREATE TABLE IF NOT EXISTS runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at TEXT,
                    finished_at TEXT,
                    mode TEXT,
                    target_dir TEXT,
                    status TEXT,
                    total_list_pages INTEGER DEFAULT 0,
                    total_variants INTEGER DEFAULT 0,
                    processed_variants INTEGER DEFAULT 0,
                    total_documents INTEGER DEFAULT 0,
                    downloaded_documents INTEGER DEFAULT 0,
                    failed_documents INTEGER DEFAULT 0,
                    duplicate_variants_skipped INTEGER DEFAULT 0,
                    duplicate_pdfs_skipped INTEGER DEFAULT 0,
                    error_summary TEXT
                )
            ''')

            c.execute('''
                CREATE TABLE IF NOT EXISTS variants (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id INTEGER,
                    source_page INTEGER,
                    source_row_index INTEGER,
                    name TEXT,
                    active_substance TEXT,
                    product_type TEXT,
                    purpose TEXT,
                    validity TEXT,
                    validity_status TEXT,
                    akg TEXT,
                    aop_1_bee_risk TEXT,
                    aop_4_rotation TEXT,
                    aop_5_biological_agent TEXT,
                    organic TEXT,
                    drone_application TEXT,
                    list_postback_target TEXT,
                    list_postback_argument TEXT,
                    list_select_href TEXT,
                    list_variant_key TEXT,
                    permit_number TEXT,
                    permit_type TEXT,
                    permit_validity TEXT,
                    variant_key TEXT,
                    item_dir TEXT,
                    status TEXT,
                    first_seen_at TEXT,
                    last_seen_at TEXT,
                    last_popup_download_at TEXT,
                    popup_hash TEXT,
                    duplicate_of_variant_id INTEGER,
                    error_count INTEGER DEFAULT 0,
                    last_error TEXT,
                    FOREIGN KEY(run_id) REFERENCES runs(id)
                )
            ''')

            c.execute('''
                CREATE TABLE IF NOT EXISTS documents (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    variant_id INTEGER,
                    document_url TEXT,
                    document_name TEXT,
                    local_path TEXT,
                    mime_type TEXT,
                    file_size INTEGER,
                    sha256 TEXT,
                    status TEXT,
                    first_seen_at TEXT,
                    downloaded_at TEXT,
                    error_count INTEGER DEFAULT 0,
                    last_error TEXT,
                    FOREIGN KEY(variant_id) REFERENCES variants(id)
                )
            ''')

            c.execute('''
                CREATE TABLE IF NOT EXISTS changes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    variant_id INTEGER,
                    change_type TEXT,
                    old_value TEXT,
                    new_value TEXT,
                    detected_at TEXT,
                    FOREIGN KEY(variant_id) REFERENCES variants(id)
                )
            ''')

            c.execute('CREATE INDEX IF NOT EXISTS idx_variant_key ON variants(variant_key)')
            c.execute('CREATE INDEX IF NOT EXISTS idx_variant_status ON variants(status)')
            c.execute('CREATE INDEX IF NOT EXISTS idx_doc_status ON documents(status)')
            c.execute('CREATE INDEX IF NOT EXISTS idx_doc_url ON documents(document_url)')

            conn.commit()

    def _migrate_db(self):
        """Meglévő adatbázisra alkalmaz schema-bővítéseket (nem töri el a data-t)."""
        with self._get_conn() as conn:
            c = conn.cursor()
            variant_columns = {
                row["name"] for row in c.execute("PRAGMA table_info(variants)").fetchall()
            }
            new_variant_columns = {
                "validity_status": "TEXT",
                "akg": "TEXT",
                "aop_1_bee_risk": "TEXT",
                "aop_4_rotation": "TEXT",
                "aop_5_biological_agent": "TEXT",
                "organic": "TEXT",
                "drone_application": "TEXT",
                "list_variant_key": "TEXT",
            }
            for column, column_type in new_variant_columns.items():
                if column not in variant_columns:
                    c.execute(f"ALTER TABLE variants ADD COLUMN {column} {column_type}")
                    logger.info("Migration: variants.%s hozzáadva.", column)
            list_rows = c.execute(
                """SELECT id, name, active_substance, validity, source_page,
                          product_type, purpose, source_row_index, list_variant_key
                   FROM variants
                   ORDER BY COALESCE(source_page, 0), COALESCE(source_row_index, 0), id"""
            ).fetchall()
            identity_occurrences = {}
            for row in list_rows:
                identity = list_identity(dict(row))
                occurrence_index = identity_occurrences.get(identity, 0)
                identity_occurrences[identity] = occurrence_index + 1
                if row["list_variant_key"] is None:
                    c.execute(
                        "UPDATE variants SET list_variant_key = ? WHERE id = ?",
                        (make_list_variant_key(dict(row), occurrence_index), row["id"]),
                    )
            c.execute(
                "CREATE INDEX IF NOT EXISTS idx_variant_list_key ON variants(list_variant_key)"
            )
            conn.commit()

            # variants.duplicate_of_variant_id
            try:
                c.execute("ALTER TABLE variants ADD COLUMN duplicate_of_variant_id INTEGER")
                conn.commit()
                logger.info("Migration: variants.duplicate_of_variant_id hozzáadva.")
            except Exception:
                pass  # már létezik
            # runs.duplicate_variants_skipped / duplicate_pdfs_skipped
            for col in ("duplicate_variants_skipped INTEGER DEFAULT 0",
                        "duplicate_pdfs_skipped INTEGER DEFAULT 0"):
                try:
                    c.execute(f"ALTER TABLE runs ADD COLUMN {col}")
                    conn.commit()
                except Exception:
                    pass
            # documents index
            try:
                c.execute('CREATE INDEX IF NOT EXISTS idx_doc_url ON documents(document_url)')
                conn.commit()
            except Exception:
                pass

    # ------------------------------------------------------------------
    def create_run(self, mode: str, target_dir: str) -> int:
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute(
                'INSERT INTO runs (started_at, mode, target_dir, status) VALUES (?, ?, ?, ?)',
                (datetime.now().isoformat(), mode, target_dir, 'in_progress')
            )
            conn.commit()
            return c.lastrowid

    def update_run(self, run_id: int, **kwargs):
        if not kwargs:
            return
        fields = ', '.join([f'{k} = ?' for k in kwargs.keys()])
        values = list(kwargs.values()) + [run_id]
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute(f'UPDATE runs SET {fields} WHERE id = ?', values)
            conn.commit()

    def get_run_summary(self, run_id: int) -> dict:
        """Futás végén összefoglaló statisztika."""
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute("SELECT * FROM runs WHERE id = ?", (run_id,))
            run = dict(c.fetchone() or {})

            c.execute("SELECT COUNT(*) FROM variants WHERE run_id = ?", (run_id,))
            run['db_total_variants'] = c.fetchone()[0]

            c.execute("SELECT COUNT(*) FROM variants WHERE run_id = ? AND status = 'done'", (run_id,))
            run['db_popup_done'] = c.fetchone()[0]

            c.execute("SELECT COUNT(*) FROM variants WHERE run_id = ? AND status = 'failed'", (run_id,))
            run['db_popup_failed'] = c.fetchone()[0]

            c.execute("SELECT COUNT(*) FROM variants WHERE run_id = ? AND status = 'done' AND duplicate_of_variant_id IS NOT NULL", (run_id,))
            run['db_popup_duplicates'] = c.fetchone()[0]

            c.execute("""
                SELECT COUNT(*) FROM documents d
                JOIN variants v ON v.id = d.variant_id
                WHERE v.run_id = ?
            """, (run_id,))
            run['db_total_documents'] = c.fetchone()[0]

            c.execute("""
                SELECT COUNT(*) FROM documents d
                JOIN variants v ON v.id = d.variant_id
                WHERE v.run_id = ? AND d.status = 'done'
            """, (run_id,))
            run['db_pdf_done'] = c.fetchone()[0]

            c.execute("""
                SELECT COUNT(*) FROM documents d
                JOIN variants v ON v.id = d.variant_id
                WHERE v.run_id = ? AND d.status = 'failed'
            """, (run_id,))
            run['db_pdf_failed'] = c.fetchone()[0]

        return run

    # ------------------------------------------------------------------
    def upsert_variant(self, run_id: int, variant_data: dict) -> int:
        list_key = variant_data.get('list_variant_key') or variant_data.get('variant_key')
        v_key = list_key or variant_data.get('list_select_href')
        now = datetime.now().isoformat()

        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute(
                    'SELECT id, status FROM variants WHERE list_variant_key = ?',
                (list_key,)
            )
            row = c.fetchone()

            if row:
                v_id = row['id']
                c.execute(
                    """UPDATE variants SET
                       run_id = ?, source_page = ?, source_row_index = ?, name = ?,
                       active_substance = ?, product_type = ?, purpose = ?, validity = ?,
                       validity_status = ?, akg = ?, aop_1_bee_risk = ?, aop_4_rotation = ?,
                       aop_5_biological_agent = ?, organic = ?, drone_application = ?,
                       list_postback_target = ?, list_postback_argument = ?, list_select_href = ?,
                       list_variant_key = ?,
                       last_seen_at = ?,
                       status = CASE WHEN status IN ('done', 'done_duplicate')
                                     THEN status ELSE 'pending' END
                       WHERE id = ?""",
                    (
                        run_id,
                        variant_data.get('source_page'),
                        variant_data.get('source_row_index'),
                        variant_data.get('name'),
                        variant_data.get('active_substance'),
                        variant_data.get('product_type'),
                        variant_data.get('purpose'),
                        variant_data.get('validity'),
                        variant_data.get('validity_status'),
                        variant_data.get('akg'),
                        variant_data.get('aop_1_bee_risk'),
                        variant_data.get('aop_4_rotation'),
                        variant_data.get('aop_5_biological_agent'),
                        variant_data.get('organic'),
                        variant_data.get('drone_application'),
                        variant_data.get('list_postback_target'),
                        variant_data.get('list_postback_argument'),
                        variant_data.get('list_select_href'),
                        list_key,
                        now,
                        v_id,
                    ),
                )
            else:
                c.execute('''
                    INSERT INTO variants (
                        run_id, source_page, source_row_index, name, active_substance,
                        product_type, purpose, validity, validity_status, akg,
                        aop_1_bee_risk, aop_4_rotation, aop_5_biological_agent,
                        organic, drone_application, list_postback_target,
                        list_postback_argument, list_select_href, list_variant_key, variant_key,
                        status, first_seen_at, last_seen_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    run_id,
                    variant_data.get('source_page'),
                    variant_data.get('source_row_index'),
                    variant_data.get('name'),
                    variant_data.get('active_substance'),
                    variant_data.get('product_type'),
                    variant_data.get('purpose'),
                    variant_data.get('validity'),
                    variant_data.get('validity_status'),
                    variant_data.get('akg'),
                    variant_data.get('aop_1_bee_risk'),
                    variant_data.get('aop_4_rotation'),
                    variant_data.get('aop_5_biological_agent'),
                    variant_data.get('organic'),
                    variant_data.get('drone_application'),
                    variant_data.get('list_postback_target'),
                    variant_data.get('list_postback_argument'),
                    variant_data.get('list_select_href'),
                    list_key,
                    v_key,
                    'pending',
                    now,
                    now
                ))
                v_id = c.lastrowid
            conn.commit()
            return v_id

    def get_variant_occurrence_index(self, variant: dict) -> int:
        """Az azonos listamezőkkel rendelkező sorok forráslistabeli sorszáma."""
        identity_fields = [
            "name",
            "active_substance",
            "product_type",
            "purpose",
            "validity",
        ]
        status_fields = [
            "akg",
            "aop_1_bee_risk",
            "aop_4_rotation",
            "aop_5_biological_agent",
            "organic",
            "drone_application",
        ]
        fields = identity_fields + [
            field for field in status_fields if variant.get(field) is not None
        ]
        where_sql = " AND ".join(f"{field} IS ?" for field in fields)
        values = [variant.get(field) for field in fields]
        with self._get_conn() as conn:
            rows = conn.execute(
                f"""SELECT id, source_page, source_row_index
                    FROM variants
                    WHERE {where_sql}
                    ORDER BY COALESCE(source_page, 0), COALESCE(source_row_index, 0), id""",
                values,
            ).fetchall()
        for occurrence_index, row in enumerate(rows):
            if row["id"] == variant.get("id"):
                return occurrence_index
        return 0

    # ------------------------------------------------------------------
    def get_pending_variants(self, include_failed: bool = False):
        """Visszaadja a feldolgozandó variánsokat. Az 'ignored' státuszúak mindig ki vannak zárva."""
        with self._get_conn() as conn:
            c = conn.cursor()
            if include_failed:
                c.execute("""
                    SELECT * FROM variants
                    WHERE status IN ('pending', 'retry_pending', 'failed')
                      AND status != 'ignored'
                """)
            else:
                c.execute("""
                    SELECT * FROM variants
                    WHERE status IN ('pending', 'retry_pending')
                """)
            return [dict(r) for r in c.fetchall()]

    def get_done_variant_by_key(self, variant_key: str) -> dict | None:
        """Visszaadja az első done státuszú variánst adott variant_key alapján."""
        if not variant_key:
            return None
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute(
                "SELECT * FROM variants WHERE variant_key = ? AND status = 'done' LIMIT 1",
                (variant_key,)
            )
            row = c.fetchone()
            return dict(row) if row else None

    def get_pending_documents(self, include_failed: bool = False):
        """Visszaadja a letöltendő dokumentumokat. Az 'ignored' státuszúak mindig ki vannak zárva."""
        with self._get_conn() as conn:
            c = conn.cursor()
            if include_failed:
                c.execute("SELECT * FROM documents WHERE status IN ('pending', 'retry_pending', 'failed') AND status != 'ignored'")
            else:
                c.execute("SELECT * FROM documents WHERE status IN ('pending', 'retry_pending')")
            return [dict(r) for r in c.fetchall()]

    def get_done_document_by_url(self, document_url: str) -> dict | None:
        """Visszaadja az első done státuszú dokumentumot adott URL alapján (globális dedup)."""
        if not document_url:
            return None
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute(
                "SELECT * FROM documents WHERE document_url = ? AND status = 'done' AND local_path IS NOT NULL LIMIT 1",
                (document_url,)
            )
            row = c.fetchone()
            return dict(row) if row else None

    # ------------------------------------------------------------------
    def reset_in_progress(self):
        """Visszaállítja a beragadt in_progress rekordokat pending/retry_pending státuszba."""
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute("UPDATE variants SET status = 'pending' WHERE status = 'in_progress'")
            c.execute("UPDATE documents SET status = 'retry_pending' WHERE status = 'in_progress'")
            conn.commit()

    # ------------------------------------------------------------------
    def get_failed_variants(self) -> list:
        """Visszaadja a failed státuszú variánsokat a hiba részleteivel (UI-hoz)."""
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute("""
                SELECT id, name, permit_number, permit_type, error_count, last_error
                FROM variants
                WHERE status = 'failed'
                ORDER BY name COLLATE NOCASE
            """)
            return [dict(r) for r in c.fetchall()]

    def get_failed_documents(self) -> list:
        """Visszaadja a failed státuszú dokumentumokat a hiba részleteivel (UI-hoz)."""
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute("""
                SELECT d.id, d.document_name, d.document_url,
                       d.error_count, d.last_error,
                       v.name as variant_name, v.permit_number
                FROM documents d
                JOIN variants v ON v.id = d.variant_id
                WHERE d.status = 'failed'
                ORDER BY v.name COLLATE NOCASE, d.document_name COLLATE NOCASE
            """)
            return [dict(r) for r in c.fetchall()]

    def set_ignored(self, variant_ids: list = None, document_ids: list = None):
        """Megjelöli a megadott variánsokat és/vagy dokumentumokat 'ignored' státuszba.
        Az ignored elemeket a pipeline nem próbálja újra letölteni.
        """
        with self._get_conn() as conn:
            c = conn.cursor()
            if variant_ids:
                placeholders = ','.join('?' * len(variant_ids))
                c.execute(
                    f"UPDATE variants SET status = 'ignored' WHERE id IN ({placeholders})",
                    variant_ids
                )
            if document_ids:
                placeholders = ','.join('?' * len(document_ids))
                c.execute(
                    f"UPDATE documents SET status = 'ignored' WHERE id IN ({placeholders})",
                    document_ids
                )
            conn.commit()
            logger.info(
                f"Ignored: {len(variant_ids or [])} variáns, "
                f"{len(document_ids or [])} dokumentum."
            )

    # ------------------------------------------------------------------
    def update_variant(self, variant_id: int, **kwargs):
        if not kwargs:
            return
        fields = ', '.join([f'{k} = ?' for k in kwargs.keys()])
        values = list(kwargs.values()) + [variant_id]
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute(f'UPDATE variants SET {fields} WHERE id = ?', values)
            conn.commit()

    def add_document(self, variant_id: int, document_url: str, document_name: str):
        now = datetime.now().isoformat()
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute(
                'SELECT id FROM documents WHERE variant_id = ? AND document_url = ?',
                (variant_id, document_url)
            )
            if not c.fetchone():
                c.execute('''
                    INSERT INTO documents (variant_id, document_url, document_name, status, first_seen_at)
                    VALUES (?, ?, ?, ?, ?)
                ''', (variant_id, document_url, document_name, 'pending', now))
            conn.commit()

    def update_document(self, document_id: int, **kwargs):
        if not kwargs:
            return
        fields = ', '.join([f'{k} = ?' for k in kwargs.keys()])
        values = list(kwargs.values()) + [document_id]
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute(f'UPDATE documents SET {fields} WHERE id = ?', values)
            conn.commit()

    def get_variant_by_id(self, variant_id: int) -> dict | None:
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute("SELECT * FROM variants WHERE id = ?", (variant_id,))
            row = c.fetchone()
            return dict(row) if row else None
