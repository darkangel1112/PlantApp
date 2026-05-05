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

        # DB a target_dir/data/ almappában
        db_path = os.path.join(self.target_dir, "data", "nebih_mirror.sqlite")
        self.db = DatabaseManager(db_path)

        # setup_logging(target_dir) → belül létrehozza target_dir/logs/-t
        setup_logging(self.target_dir)

    # ------------------------------------------------------------------
    def run_all(
        self,
        max_pages: int = None,
        max_variants: int = None,
        max_pdfs: int = None,
        update_progress_cb=None,
        stop_event: threading.Event = None,
    ):
        if not stop_event:
            stop_event = threading.Event()

        limits = []
        if max_pages:    limits.append(f"max_pages={max_pages}")
        if max_variants: limits.append(f"max_variants={max_variants}")
        if max_pdfs:     limits.append(f"max_pdfs={max_pdfs}")
        if limits:
            logger.info(f"Teszt mód / limitek: {', '.join(limits)}")

        logger.info("========================================")
        logger.info("NÉBIH Mirror – Teljes Folyamat Indítása")
        logger.info("========================================")

        self.db.reset_in_progress()
        run_id = self.db.create_run(mode="full_sync", target_dir=self.target_dir)

        try:
            run_list_scraper(
                self.db, run_id, self.target_dir, stop_event, max_pages, update_progress_cb
            )
            if stop_event.is_set():
                raise InterruptedError()

            run_popup_scraper(
                self.db, run_id, self.target_dir, stop_event,
                include_failed=False,
                max_variants=max_variants,
                update_progress_cb=update_progress_cb,
            )
            if stop_event.is_set():
                raise InterruptedError()

            run_pdf_downloader(
                self.db, run_id, stop_event,
                include_failed=False,
                max_pdfs=max_pdfs,
                update_progress_cb=update_progress_cb,
            )
            if stop_event.is_set():
                raise InterruptedError()

            logger.info("Minden fázis sikeresen befejeződött.")
            self.db.update_run(
                run_id,
                status="completed",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )

        except InterruptedError:
            logger.info("Folyamat felhasználói kérésre megszakítva.")
            self.db.update_run(
                run_id,
                status="cancelled",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
        except Exception as e:
            logger.error(f"Kritikus hiba a folyamat során: {e}", exc_info=True)
            self.db.update_run(
                run_id,
                status="failed",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )

    # ------------------------------------------------------------------
    def resume_interrupted(
        self,
        max_variants: int = None,
        max_pdfs: int = None,
        update_progress_cb=None,
        stop_event: threading.Event = None,
    ):
        if not stop_event:
            stop_event = threading.Event()

        limits = []
        if max_variants: limits.append(f"max_variants={max_variants}")
        if max_pdfs:     limits.append(f"max_pdfs={max_pdfs}")
        if limits:
            logger.info(f"Teszt mód / limitek: {', '.join(limits)}")

        logger.info("========================================")
        logger.info("NÉBIH Mirror – Folytatás (Resume)")
        logger.info("========================================")

        self.db.reset_in_progress()
        run_id = self.db.create_run(mode="resume", target_dir=self.target_dir)

        try:
            run_popup_scraper(
                self.db, run_id, self.target_dir, stop_event,
                include_failed=False,
                max_variants=max_variants,
                update_progress_cb=update_progress_cb,
            )
            if stop_event.is_set():
                raise InterruptedError()

            run_pdf_downloader(
                self.db, run_id, stop_event,
                include_failed=False,
                max_pdfs=max_pdfs,
                update_progress_cb=update_progress_cb,
            )
            if stop_event.is_set():
                raise InterruptedError()

            self.db.update_run(
                run_id,
                status="completed",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
        except InterruptedError:
            logger.info("Folyamat felhasználói kérésre megszakítva.")
            self.db.update_run(
                run_id,
                status="cancelled",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
        except Exception as e:
            logger.error(f"Hiba a resume során: {e}", exc_info=True)
            self.db.update_run(
                run_id,
                status="failed",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )

    # ------------------------------------------------------------------
    def retry_failed(
        self,
        max_variants: int = None,
        max_pdfs: int = None,
        update_progress_cb=None,
        stop_event: threading.Event = None,
    ):
        if not stop_event:
            stop_event = threading.Event()

        limits = []
        if max_variants: limits.append(f"max_variants={max_variants}")
        if max_pdfs:     limits.append(f"max_pdfs={max_pdfs}")
        if limits:
            logger.info(f"Teszt mód / limitek: {', '.join(limits)}")

        logger.info("========================================")
        logger.info("NÉBIH Mirror – Hibás elemek újrapróbálása")
        logger.info("========================================")

        self.db.reset_in_progress()
        run_id = self.db.create_run(mode="retry", target_dir=self.target_dir)

        try:
            run_popup_scraper(
                self.db, run_id, self.target_dir, stop_event,
                include_failed=True,
                max_variants=max_variants,
                update_progress_cb=update_progress_cb,
            )
            if stop_event.is_set():
                raise InterruptedError()

            run_pdf_downloader(
                self.db, run_id, stop_event,
                include_failed=True,
                max_pdfs=max_pdfs,
                update_progress_cb=update_progress_cb,
            )
            if stop_event.is_set():
                raise InterruptedError()

            self.db.update_run(
                run_id,
                status="completed",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
        except InterruptedError:
            logger.info("Folyamat felhasználói kérésre megszakítva.")
            self.db.update_run(
                run_id,
                status="cancelled",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
        except Exception as e:
            logger.error(f"Hiba a retry során: {e}", exc_info=True)
            self.db.update_run(
                run_id,
                status="failed",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
