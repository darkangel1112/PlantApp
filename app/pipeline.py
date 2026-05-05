import os
import time
import logging
import threading
from app.database import DatabaseManager
from app.list_scraper import run_list_scraper
from app.popup_scraper import run_popup_scraper
from app.pdf_downloader import run_pdf_downloader
from app.logging_setup import setup_logging

logger = logging.getLogger(__name__)

class Pipeline:
    def __init__(self, target_dir: str):
        self.target_dir = os.path.abspath(target_dir)
        os.makedirs(self.target_dir, exist_ok=True)
        
        db_path = os.path.join(self.target_dir, "nebih_mirror.sqlite")
        self.db = DatabaseManager(db_path)
        
        log_dir = os.path.join(self.target_dir, "logs")
        setup_logging(log_dir)

    def run_all(self, max_pages: int = None, update_progress_cb=None, stop_event: threading.Event = None):
        if not stop_event:
            stop_event = threading.Event()
            
        logger.info("========================================")
        logger.info("NÉBIH Mirror Teljes Folyamat Indítása")
        logger.info("========================================")
        
        # Beragadt in_progress rekordok visszaállítása induláskor
        self.db.reset_in_progress()
        
        run_id = self.db.create_run(self.target_dir, mode='full_sync')
        
        try:
            # Fázis 1: Lista
            run_list_scraper(self.db, run_id, self.target_dir, stop_event, max_pages, update_progress_cb)
            if stop_event.is_set(): raise InterruptedError()
            
            # Fázis 2: Popupok
            run_popup_scraper(self.db, run_id, self.target_dir, stop_event, include_failed=False, update_progress_cb=update_progress_cb)
            if stop_event.is_set(): raise InterruptedError()
            
            # Fázis 3: PDF-ek
            run_pdf_downloader(self.db, run_id, stop_event, include_failed=False, update_progress_cb=update_progress_cb)
            if stop_event.is_set(): raise InterruptedError()
            
            logger.info("Minden fázis befejeződött.")
            self.db.update_run(run_id, status='completed')
            
        except InterruptedError:
            logger.info("Folyamat felhasználói kérésre megszakítva.")
            self.db.update_run(run_id, status='cancelled')
        except Exception as e:
            logger.error(f"Kritikus hiba a folyamat során: {e}", exc_info=True)
            self.db.update_run(run_id, status='failed', end_time=time.strftime('%Y-%m-%dT%H:%M:%S'))

    def resume_interrupted(self, update_progress_cb=None, stop_event: threading.Event = None):
        if not stop_event:
            stop_event = threading.Event()
            
        logger.info("========================================")
        logger.info("NÉBIH Mirror Folytatás (Resume)")
        logger.info("========================================")
        
        self.db.reset_in_progress()
        run_id = self.db.create_run(self.target_dir, mode='resume')
        
        try:
            # Csak a még hátralévőket folytatjuk
            run_popup_scraper(self.db, run_id, self.target_dir, stop_event, include_failed=False, update_progress_cb=update_progress_cb)
            if stop_event.is_set(): raise InterruptedError()
            
            run_pdf_downloader(self.db, run_id, stop_event, include_failed=False, update_progress_cb=update_progress_cb)
            if stop_event.is_set(): raise InterruptedError()
            
            self.db.update_run(run_id, status='completed')
        except InterruptedError:
            logger.info("Folyamat felhasználói kérésre megszakítva.")
            self.db.update_run(run_id, status='cancelled')
        except Exception as e:
            logger.error(f"Hiba a resume során: {e}", exc_info=True)
            self.db.update_run(run_id, status='failed', end_time=time.strftime('%Y-%m-%dT%H:%M:%S'))

    def retry_failed(self, update_progress_cb=None, stop_event: threading.Event = None):
        if not stop_event:
            stop_event = threading.Event()
            
        logger.info("========================================")
        logger.info("NÉBIH Mirror Újrapróbálkozás (Retry Failed)")
        logger.info("========================================")
        
        self.db.reset_in_progress()
        run_id = self.db.create_run(self.target_dir, mode='retry')
        
        try:
            # Include_failed=True bekapcsolva
            run_popup_scraper(self.db, run_id, self.target_dir, stop_event, include_failed=True, update_progress_cb=update_progress_cb)
            if stop_event.is_set(): raise InterruptedError()
            
            run_pdf_downloader(self.db, run_id, stop_event, include_failed=True, update_progress_cb=update_progress_cb)
            if stop_event.is_set(): raise InterruptedError()
            
            self.db.update_run(run_id, status='completed')
        except InterruptedError:
            logger.info("Folyamat felhasználói kérésre megszakítva.")
            self.db.update_run(run_id, status='cancelled')
        except Exception as e:
            logger.error(f"Hiba a retry során: {e}", exc_info=True)
            self.db.update_run(run_id, status='failed', end_time=time.strftime('%Y-%m-%dT%H:%M:%S'))
