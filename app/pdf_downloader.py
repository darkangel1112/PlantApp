import os
import logging
import requests
import hashlib
from urllib.parse import urlparse, parse_qs, unquote_plus
from pathlib import Path
from app.config import DOWNLOAD_CHUNK_SIZE, DELAY_BETWEEN_PDFS
from app.database import DatabaseManager
from app.paths import safe_filename
import time

logger = logging.getLogger(__name__)

def filename_from_url(href: str) -> str:
    parsed = urlparse(href)
    qs = parse_qs(parsed.query)
    if "documentName" in qs and qs["documentName"]:
        return safe_filename(unquote_plus(qs["documentName"][0]))
    tail = Path(parsed.path).name
    return safe_filename(tail or "document.pdf")

def run_pdf_downloader(db: DatabaseManager, target_dir: str, update_progress_cb=None):
    logger.info("PDF letöltés fázis elindítva.")
    pending_docs = db.get_pending_documents()
    
    if not pending_docs:
        logger.info("Nincs letöltendő dokumentum.")
        return
        
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 NebihPlantMirror/1.0"})
    
    total = len(pending_docs)
    
    for idx, doc in enumerate(pending_docs):
        if update_progress_cb:
            update_progress_cb(f"PDF letöltés: {idx+1} / {total} (Aktuális: {doc['document_name']})")
            
        href = doc['document_url']
        # Megkeressük a variánst, hogy tudjuk a mappáját
        with db._get_conn() as conn:
            c = conn.cursor()
            c.execute("SELECT item_dir FROM variants WHERE id = ?", (doc['variant_id'],))
            row = c.fetchone()
            if not row or not row['item_dir']:
                logger.warning(f"Nem található mappa a variánshoz: {doc['variant_id']}")
                db.update_document(doc['id'], status='failed', last_error="No item_dir")
                continue
        db.update_document(doc['id'], status='in_progress')
        
        # Fájlnév ütközés kezelése
        out_path = get_unique_filename(variant['item_dir'], doc['document_name'])
        
        logger.info(f"Letöltés alatt: {doc['document_url']} -> {out_path}")
        try:
            file_info = download_file(session, doc['document_url'], out_path)
            
            db.update_document(
                doc['id'],
                local_path=out_path,
                mime_type=file_info['mime_type'],
                file_size=file_info['file_size'],
                sha256=file_info['sha256'],
                status='done',
                last_error=None
            )
            logger.info(f"Sikeres letöltés: {doc['document_name']}")
        except Exception as e:
            logger.error(f"Hiba a dokumentum ({doc['id']}) letöltése során: {e}")
            err_count = doc['error_count'] + 1
            status = 'failed' if err_count >= 3 else 'retry_pending'
            db.update_document(doc['id'], status=status, error_count=err_count, last_error=str(e))
            
    logger.info("PDF letöltés fázis befejeződött.")
