import os
import time
import hashlib
import logging
import threading
import requests
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote_plus
from app.config import DELAY_BETWEEN_PDFS, NEBIH_SEARCH_URL
from app.database import DatabaseManager
from app.paths import safe_filename

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Segédfüggvények
# ---------------------------------------------------------------------------

def filename_from_url(href: str) -> str:
    """URL-ből kinyeri a fájlnevet, és biztonságossá teszi."""
    parsed = urlparse(href)
    qs = parse_qs(parsed.query)
    if "documentName" in qs and qs["documentName"]:
        return safe_filename(unquote_plus(qs["documentName"][0]))
    tail = Path(parsed.path).name
    return safe_filename(tail or "document.pdf")


def get_unique_filename(directory: str, base_name: str) -> str:
    """
    Egyedi fájlnevet generál az adott könyvtárban.
    - .pdf kiterjesztést biztosít
    - Ha a fájl már létezik: base_2.pdf, base_3.pdf, ...
    """
    os.makedirs(directory, exist_ok=True)
    stem, ext = os.path.splitext(base_name)
    if not ext.lower() == '.pdf':
        ext = '.pdf'
    candidate = os.path.join(directory, f"{stem}{ext}")
    counter = 1
    while os.path.exists(candidate):
        counter += 1
        candidate = os.path.join(directory, f"{stem}_{counter}{ext}")
    return candidate


def download_file(session: requests.Session, url: str, out_path: str) -> dict:
    """
    Letölti a fájlt, szigorú PDF-validációval.
    Hiba esetén kivételt dob (és ha keletkezett részleges fájl, törli).
    """
    MIN_PDF_SIZE = 1024  # 1 KB
    VALID_CONTENT_TYPES = ('application/pdf', 'application/octet-stream')

    resp = session.get(url, stream=True, timeout=60)

    # 1. HTTP státusz ellenőrzés
    if resp.status_code != 200:
        raise ValueError(f"HTTP {resp.status_code} – nem 200 OK: {url}")

    content_type = resp.headers.get("Content-Type", "").lower()
    content = resp.content

    # 2. Content-Type ellenőrzés
    if not any(vt in content_type for vt in VALID_CONTENT_TYPES):
        raise ValueError(
            f"Érvénytelen Content-Type: '{content_type}' (URL: {url})"
        )

    # 3. Magic bytes: %PDF
    if not content.startswith(b'%PDF'):
        snippet = content[:80].decode('utf-8', errors='replace')
        raise ValueError(
            f"Nem PDF tartalom (nincs %PDF fejléc). Első 80 bájt: {snippet!r}"
        )

    # 4. Minimális méret
    if len(content) < MIN_PDF_SIZE:
        raise ValueError(
            f"Túl kis fájlméret ({len(content)} bájt < {MIN_PDF_SIZE} B), gyanús tartalom."
        )

    # Fájlba írás
    try:
        with open(out_path, "wb") as f:
            f.write(content)
    except Exception as e:
        # Ha a fájl részlegesen létrejött, töröljük
        if os.path.exists(out_path):
            os.replace(out_path, out_path + ".invalid")
        raise RuntimeError(f"Fájlírási hiba: {e}") from e

    sha256_hash = hashlib.sha256(content).hexdigest()
    return {
        "mime_type": content_type,
        "file_size": len(content),
        "sha256": sha256_hash,
    }


# ---------------------------------------------------------------------------
# Fő letöltő függvény
# ---------------------------------------------------------------------------

def run_pdf_downloader(
    db: DatabaseManager,
    run_id: int,
    stop_event: threading.Event,
    include_failed: bool = False,
    max_pdfs: int = None,
    update_progress_cb=None,
):
    logger.info("PDF letöltés fázis elindítva.")
    pending_docs = db.get_pending_documents(include_failed=include_failed)

    if not pending_docs:
        logger.info("Nincs letöltendő dokumentum.")
        return

    if max_pdfs is not None and max_pdfs > 0:
        logger.info(f"Tesztlimit aktív: csak az első {max_pdfs} PDF kerül letöltésre (összesen {len(pending_docs)} pending).")
        pending_docs = pending_docs[:max_pdfs]

    total = len(pending_docs)
    downloaded = 0
    failed = 0

    # Statisztika frissítés
    db.update_run(run_id, total_documents=total)

    # Session előkészítése
    session = requests.Session()
    session.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 Chrome/124 NebihPlantMirror/1.0"
        ),
        "Referer": NEBIH_SEARCH_URL,
        "Accept": "application/pdf,application/octet-stream,*/*;q=0.8",
    })

    for idx, doc in enumerate(pending_docs):
        if stop_event.is_set():
            logger.info("Megszakítás kérve a PDF letöltés közben.")
            break

        if update_progress_cb:
            update_progress_cb(
                f"PDF letöltés: {idx + 1} / {total} – {doc['document_name']}"
            )

        # Variáns mappájának lekérése
        with db._get_conn() as conn:
            c = conn.cursor()
            c.execute("SELECT item_dir FROM variants WHERE id = ?", (doc["variant_id"],))
            row = c.fetchone()

        if not row or not row["item_dir"]:
            logger.warning(
                f"Nincs item_dir a variánshoz (variant_id={doc['variant_id']}). Kihagyva."
            )
            db.update_document(doc["id"], status="failed", last_error="No item_dir for variant")
            failed += 1
            continue

        variant_dir = row["item_dir"]
        pdf_dir = os.path.join(variant_dir, "pdf")
        os.makedirs(pdf_dir, exist_ok=True)

        base_filename = filename_from_url(doc["document_url"])
        out_path = get_unique_filename(pdf_dir, base_filename)

        db.update_document(doc["id"], status="in_progress")
        logger.info(f"Letöltés: {doc['document_url']} -> {out_path}")

        try:
            file_info = download_file(session, doc["document_url"], out_path)
            db.update_document(
                doc["id"],
                local_path=out_path,
                mime_type=file_info["mime_type"],
                file_size=file_info["file_size"],
                sha256=file_info["sha256"],
                status="done",
                last_error=None,
                downloaded_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
            )
            downloaded += 1
            logger.info(f"Sikeres letöltés: {os.path.basename(out_path)}")
        except Exception as e:
            logger.error(f"Hiba a dokument ({doc['id']}) letöltésekor: {e}")
            err_count = (doc.get("error_count") or 0) + 1
            new_status = "failed" if err_count >= 3 else "retry_pending"
            db.update_document(
                doc["id"], status=new_status, error_count=err_count, last_error=str(e)
            )
            # Ha hibás részleges fájl keletkezett, jelöljük
            if os.path.exists(out_path) and os.path.getsize(out_path) == 0:
                os.replace(out_path, out_path + ".invalid")
            failed += 1

        # Statisztika frissítés menet közben
        db.update_run(run_id, downloaded_documents=downloaded, failed_documents=failed)

        time.sleep(DELAY_BETWEEN_PDFS)

    logger.info(
        f"PDF letöltés fázis befejeződött. Letöltve: {downloaded}, Hibás: {failed}"
    )
