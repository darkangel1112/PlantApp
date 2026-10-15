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

        db_path = os.path.join(self.target_dir, "data", "nebih_mirror.sqlite")
        self.db = DatabaseManager(db_path)
        setup_logging(self.target_dir)

    # ------------------------------------------------------------------
    def _log_limits(self, **limits):
        aktiv = {k: v for k, v in limits.items() if v is not None}
        if aktiv:
            logger.info("Teszt mód / limitek: " + ", ".join(f"{k}={v}" for k, v in aktiv.items()))
        else:
            logger.info("Teljes korlátlan éjszakai futás indul.")

    def _log_summary(self, run_id: int):
        """Futás végén összefoglaló a logba."""
        try:
            s = self.db.get_run_summary(run_id)
            logger.info("=" * 48)
            logger.info("FUTÁS ÖSSZEFOGLALÓJA")
            logger.info("=" * 48)
            logger.info(f"  Futás ID:              {run_id}")
            logger.info(f"  Mód:                   {s.get('mode', '?')}")
            logger.info(f"  Státusz:               {s.get('status', '?')}")
            logger.info(f"  Listaoldalak:          {s.get('total_list_pages', 0)}")
            logger.info(f"  Variánsok (DB):        {s.get('db_total_variants', 0)}")
            logger.info(f"  Popup feldolgozva:     {s.get('db_popup_done', 0)}")
            logger.info(f"  Popup hibás:           {s.get('db_popup_failed', 0)}")
            logger.info(f"  Duplikált variáns:     {s.get('db_popup_duplicates', 0)}")
            logger.info(f"  Dokumentumok (DB):     {s.get('db_total_documents', 0)}")
            logger.info(f"  PDF letöltve:          {s.get('db_pdf_done', 0)}")
            logger.info(f"  PDF hibás:             {s.get('db_pdf_failed', 0)}")
            logger.info(f"  Dedup PDF kihagyva:    {s.get('duplicate_pdfs_skipped', 0)}")
            logger.info(f"  Célmappa:              {self.target_dir}")
            logger.info("=" * 48)
        except Exception as e:
            logger.warning(f"Összefoglaló generálás sikertelen: {e}")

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

        logger.info("=" * 48)
        logger.info("NÉBIH Mirror – Teljes Folyamat Indítása")
        logger.info("=" * 48)
        self._log_limits(max_pages=max_pages, max_variants=max_variants, max_pdfs=max_pdfs)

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

            self.db.update_run(
                run_id, status="completed",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
            logger.info("Minden fázis sikeresen befejeződött.")

        except InterruptedError:
            logger.info("Folyamat felhasználói kérésre megszakítva.")
            self.db.update_run(
                run_id, status="cancelled",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
        except Exception as e:
            logger.error(f"Kritikus hiba a folyamat során: {e}", exc_info=True)
            self.db.update_run(
                run_id, status="failed",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
            raise
        finally:
            self._log_summary(run_id)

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

        logger.info("=" * 48)
        logger.info("NÉBIH Mirror – Folytatás (Resume)")
        logger.info("=" * 48)
        self._log_limits(max_variants=max_variants, max_pdfs=max_pdfs)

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
                run_id, status="completed",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
        except InterruptedError:
            logger.info("Folyamat felhasználói kérésre megszakítva.")
            self.db.update_run(
                run_id, status="cancelled",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
        except Exception as e:
            logger.error(f"Hiba a resume során: {e}", exc_info=True)
            self.db.update_run(
                run_id, status="failed",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
            raise
        finally:
            self._log_summary(run_id)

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

        logger.info("=" * 48)
        logger.info("NÉBIH Mirror – Hibás elemek újrapróbálása")
        logger.info("=" * 48)
        self._log_limits(max_variants=max_variants, max_pdfs=max_pdfs)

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
                run_id, status="completed",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
        except InterruptedError:
            logger.info("Folyamat felhasználói kérésre megszakítva.")
            self.db.update_run(
                run_id, status="cancelled",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
        except Exception as e:
            logger.error(f"Hiba a retry során: {e}", exc_info=True)
            self.db.update_run(
                run_id, status="failed",
                finished_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
            raise
        finally:
            self._log_summary(run_id)
