import os
import json
import logging
from datetime import datetime
from app.database import DatabaseManager
from app.list_scraper import run_list_scraper
from app.popup_scraper import run_popup_scraper
from app.pdf_downloader import run_pdf_downloader
from app.paths import get_run_summary_path
from app.logging_setup import setup_logging

logger = logging.getLogger(__name__)

class Pipeline:
    def __init__(self, target_dir: str):
        self.target_dir = target_dir
        setup_logging(self.target_dir)
        
        db_path = os.path.join(self.target_dir, "data", "nebih_mirror.sqlite")
        self.db = DatabaseManager(db_path)
        
    def start_full_run(self, update_progress_cb=None, max_pages=None):
        logger.info("Teljes letöltés inicializálása...")
        run_id = self.db.create_run(mode="full", target_dir=self.target_dir)
        
        try:
            # 1. Lista letöltése
            if update_progress_cb: update_progress_cb("Lista letöltés elindítva...")
            run_list_scraper(self.db, run_id, max_pages=max_pages, update_progress_cb=update_progress_cb)
            
            # 2. Popup letöltése
            if update_progress_cb: update_progress_cb("Popup letöltés elindítva...")
            run_popup_scraper(self.db, run_id, self.target_dir, update_progress_cb=update_progress_cb)
            
            # 3. PDF letöltése
            if update_progress_cb: update_progress_cb("PDF letöltés elindítva...")
            run_pdf_downloader(self.db, self.target_dir, update_progress_cb=update_progress_cb)
            
            self.db.update_run(run_id, status="completed", finished_at=datetime.now().isoformat())
            self._generate_summary(run_id)
            if update_progress_cb: update_progress_cb("Folyamat sikeresen befejeződött!")
            
        except Exception as e:
            logger.error(f"Kritikus hiba a folyamatban: {e}", exc_info=True)
            self.db.update_run(run_id, status="failed", finished_at=datetime.now().isoformat(), error_summary=str(e))
            if update_progress_cb: update_progress_cb(f"Hiba történt: {str(e)}")
            raise

    def resume_run(self, update_progress_cb=None):
        logger.info("Folytatás inicializálása...")
        run_id = self.db.create_run(mode="resume", target_dir=self.target_dir)
        
        try:
            if update_progress_cb: update_progress_cb("Popup letöltés folytatása...")
            run_popup_scraper(self.db, run_id, self.target_dir, update_progress_cb=update_progress_cb)
            
            if update_progress_cb: update_progress_cb("PDF letöltés folytatása...")
            run_pdf_downloader(self.db, self.target_dir, update_progress_cb=update_progress_cb)
            
            self.db.update_run(run_id, status="completed", finished_at=datetime.now().isoformat())
            self._generate_summary(run_id)
            if update_progress_cb: update_progress_cb("Folyamat sikeresen befejeződött!")
            
        except Exception as e:
            logger.error(f"Kritikus hiba a folytatásban: {e}", exc_info=True)
            self.db.update_run(run_id, status="failed", finished_at=datetime.now().isoformat(), error_summary=str(e))
            if update_progress_cb: update_progress_cb(f"Hiba történt: {str(e)}")
            raise

    def retry_failed_pdfs(self, update_progress_cb=None):
        logger.info("Hibás PDF-ek újrapróbálása...")
        run_id = self.db.create_run(mode="retry_pdfs", target_dir=self.target_dir)
        try:
            if update_progress_cb: update_progress_cb("PDF letöltés újrapróbálása...")
            run_pdf_downloader(self.db, self.target_dir, update_progress_cb=update_progress_cb)
            
            self.db.update_run(run_id, status="completed", finished_at=datetime.now().isoformat())
            self._generate_summary(run_id)
            if update_progress_cb: update_progress_cb("Újrapróbálás befejeződött!")
        except Exception as e:
            logger.error(f"Hiba: {e}", exc_info=True)
            self.db.update_run(run_id, status="failed", finished_at=datetime.now().isoformat(), error_summary=str(e))
            if update_progress_cb: update_progress_cb(f"Hiba történt: {str(e)}")
            raise

    def _generate_summary(self, run_id: int):
        with self.db._get_conn() as conn:
            c = conn.cursor()
            
            c.execute("SELECT count(*) as c FROM variants")
            total_var = c.fetchone()['c']
            
            c.execute("SELECT count(*) as c FROM variants WHERE status = 'done'")
            done_var = c.fetchone()['c']
            
            c.execute("SELECT count(*) as c FROM documents")
            total_doc = c.fetchone()['c']
            
            c.execute("SELECT count(*) as c FROM documents WHERE status = 'done'")
            done_doc = c.fetchone()['c']
            
            c.execute("SELECT count(*) as c FROM documents WHERE status = 'failed'")
            failed_doc = c.fetchone()['c']

        summary = {
            "run_id": run_id,
            "generated_at": datetime.now().isoformat(),
            "total_variants": total_var,
            "processed_variants": done_var,
            "total_documents": total_doc,
            "downloaded_documents": done_doc,
            "failed_documents": failed_doc,
            "target_dir": self.target_dir
        }
        
        path = get_run_summary_path(self.target_dir)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(summary, f, indent=4, ensure_ascii=False)
        
        logger.info(f"Összefoglaló riport legenerálva: {path}")
