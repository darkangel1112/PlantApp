"""
Pipeline futtatása háttérszálon, Streamlit-kompatibilis módon.
A logokat egy thread-safe queue-ba gyűjti, amit az UI olvashat.
"""
import threading
import sys
import os
import logging
import queue

# PlantApp gyökér elérhetővé tétele
_APP_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _APP_ROOT not in sys.path:
    sys.path.insert(0, _APP_ROOT)

from app.pipeline import Pipeline

_log_queue: queue.Queue = queue.Queue(maxsize=1000)
_pipeline_thread: threading.Thread = None
_stop_event: threading.Event = None
_running: bool = False
_last_status: str = "idle"


class _QueueHandler(logging.Handler):
    """Log handler ami a queue-ba írja az üzeneteket."""

    def emit(self, record):
        try:
            msg = self.format(record)
            _log_queue.put_nowait(msg)
        except Exception:
            pass


def _setup_queue_logging():
    handler = _QueueHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%H:%M:%S")
    )
    root = logging.getLogger()
    # Ne duplikáljuk
    for h in list(root.handlers):
        if isinstance(h, _QueueHandler):
            root.removeHandler(h)
    root.addHandler(handler)


def _drain_queue():
    while not _log_queue.empty():
        try:
            _log_queue.get_nowait()
        except queue.Empty:
            break


def start_pipeline(mode: str, mirror_dir: str, **limits) -> tuple:
    """Pipeline indítása háttérszálon.

    Args:
        mode: 'full_sync' | 'resume' | 'retry'
        mirror_dir: a tükör mappa útvonala
        **limits: max_pages, max_variants, max_pdfs

    Returns:
        (ok: bool, message: str)
    """
    global _pipeline_thread, _stop_event, _running, _last_status

    if _running:
        return False, "Pipeline már fut!"

    _setup_queue_logging()
    _drain_queue()

    _stop_event = threading.Event()
    _running = True
    _last_status = "running"

    def _run():
        global _running, _last_status
        try:
            pipeline = Pipeline(mirror_dir)
            if mode == 'full_sync':
                pipeline.run_all(
                    max_pages=limits.get('max_pages'),
                    max_variants=limits.get('max_variants'),
                    max_pdfs=limits.get('max_pdfs'),
                    stop_event=_stop_event,
                )
            elif mode == 'resume':
                pipeline.resume_interrupted(
                    max_variants=limits.get('max_variants'),
                    max_pdfs=limits.get('max_pdfs'),
                    stop_event=_stop_event,
                )
            elif mode == 'retry':
                pipeline.retry_failed(
                    max_variants=limits.get('max_variants'),
                    max_pdfs=limits.get('max_pdfs'),
                    stop_event=_stop_event,
                )
            _last_status = "cancelled" if _stop_event.is_set() else "completed"
        except Exception as e:
            logging.getLogger(__name__).error(f"Pipeline hiba: {e}", exc_info=True)
            _last_status = "failed"
        finally:
            _running = False

    _pipeline_thread = threading.Thread(target=_run, daemon=True, name="PipelineThread")
    _pipeline_thread.start()
    return True, "Pipeline sikeresen elindítva."


def stop_pipeline() -> bool:
    global _stop_event
    if _stop_event and _running:
        _stop_event.set()
        return True
    return False


def is_running() -> bool:
    return _running


def get_last_status() -> str:
    return _last_status


def get_log_lines(max_lines: int = 150) -> list:
    """Visszaadja az összegyűlt log sorokat (FIFO – nem üríti a queue-t)."""
    lines = []
    temp = []
    while not _log_queue.empty():
        try:
            line = _log_queue.get_nowait()
            temp.append(line)
        except queue.Empty:
            break
    # Visszatöltjük
    for line in temp:
        try:
            _log_queue.put_nowait(line)
        except queue.Full:
            break
        lines.append(line)
    return lines[-max_lines:]


def set_ignored(mirror_dir: str, variant_ids: list = None, document_ids: list = None) -> tuple:
    """Megjelöli a megadott variánsokat és/vagy dokumentumokat 'ignored' státuszba.
    Az ignored elemeket a pipeline nem próbálja újra letölteni.

    Returns:
        (ok: bool, message: str)
    """
    try:
        from app.database import DatabaseManager
        db_path = os.path.join(os.path.abspath(mirror_dir), "data", "nebih_mirror.sqlite")
        db = DatabaseManager(db_path)
        db.set_ignored(variant_ids=variant_ids or [], document_ids=document_ids or [])
        v_count = len(variant_ids or [])
        d_count = len(document_ids or [])
        return True, f"{v_count} variáns és {d_count} dokumentum figyelmen kívül hagyva."
    except Exception as e:
        return False, f"Hiba az ignored beállításakor: {e}"

