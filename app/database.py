import sqlite3
import os
import json
import logging
from datetime import datetime
from app.config import DEFAULT_TARGET_DIR

logger = logging.getLogger(__name__)

class DatabaseManager:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._init_db()

    def _get_conn(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with self._get_conn() as conn:
            c = conn.cursor()
            
            # runs table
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
                    error_summary TEXT
                )
            ''')

            # variants table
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
                    list_postback_target TEXT,
                    list_postback_argument TEXT,
                    list_select_href TEXT,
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
                    error_count INTEGER DEFAULT 0,
                    last_error TEXT,
                    FOREIGN KEY(run_id) REFERENCES runs(id)
                )
            ''')

            # documents table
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
            
            # changes table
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

            # Indexes
            c.execute('CREATE INDEX IF NOT EXISTS idx_variant_key ON variants(variant_key)')
            c.execute('CREATE INDEX IF NOT EXISTS idx_variant_status ON variants(status)')
            c.execute('CREATE INDEX IF NOT EXISTS idx_doc_status ON documents(status)')
            
            conn.commit()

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

    def upsert_variant(self, run_id: int, variant_data: dict) -> int:
        """
        Beszúr vagy frissít egy variánst.
        """
        # A variant_key lesz az azonosító (ha még nincs generálva, akkor a href/postback alapján kreálunk valamit fallbacknek)
        v_key = variant_data.get('variant_key') or variant_data.get('list_select_href')
        now = datetime.now().isoformat()
        
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute('SELECT id FROM variants WHERE variant_key = ? OR list_select_href = ?', (v_key, variant_data.get('list_select_href')))
            row = c.fetchone()
            
            if row:
                v_id = row['id']
                # Update (csak egy részhalmazt frissítünk alapból)
                c.execute('''
                    UPDATE variants 
                    SET last_seen_at = ?, status = 'pending', run_id = ?
                    WHERE id = ?
                ''', (now, run_id, v_id))
            else:
                c.execute('''
                    INSERT INTO variants (
                        run_id, source_page, source_row_index, name, active_substance, 
                        product_type, purpose, validity, list_postback_target, 
                        list_postback_argument, list_select_href, variant_key, 
                        status, first_seen_at, last_seen_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    run_id,
                    variant_data.get('source_page'),
                    variant_data.get('source_row_index'),
                    variant_data.get('name'),
                    variant_data.get('active_substance'),
                    variant_data.get('product_type'),
                    variant_data.get('purpose'),
                    variant_data.get('validity'),
                    variant_data.get('list_postback_target'),
                    variant_data.get('list_postback_argument'),
                    variant_data.get('list_select_href'),
                    v_key,
                    'pending',
                    now,
                    now
                ))
                v_id = c.lastrowid
            conn.commit()
            return v_id
    
    def get_pending_variants(self, include_failed: bool = False):
        with self._get_conn() as conn:
            c = conn.cursor()
            if include_failed:
                c.execute("SELECT * FROM variants WHERE status IN ('pending', 'failed')")
            else:
                c.execute("SELECT * FROM variants WHERE status = 'pending'")
            return [dict(r) for r in c.fetchall()]

    def get_pending_documents(self, include_failed: bool = False):
        with self._get_conn() as conn:
            c = conn.cursor()
            if include_failed:
                c.execute("SELECT * FROM documents WHERE status IN ('pending', 'retry_pending', 'failed')")
            else:
                c.execute("SELECT * FROM documents WHERE status IN ('pending', 'retry_pending')")
            return [dict(r) for r in c.fetchall()]

    def reset_in_progress(self):
        """Visszaállítja a beragadt in_progress rekordokat pending/retry_pending státuszba."""
        with self._get_conn() as conn:
            c = conn.cursor()
            c.execute("UPDATE variants SET status = 'pending' WHERE status = 'in_progress'")
            c.execute("UPDATE documents SET status = 'retry_pending' WHERE status = 'in_progress'")
            conn.commit()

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
            c.execute('SELECT id FROM documents WHERE variant_id = ? AND document_url = ?', (variant_id, document_url))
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
