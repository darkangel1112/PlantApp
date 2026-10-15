import logging
import re
import os
import hashlib
import threading
import time
from urllib.parse import urljoin
from playwright.sync_api import sync_playwright, Page, Browser, BrowserContext

from app.config import NEBIH_SEARCH_URL, PAGE_LOAD_TIMEOUT, POPUP_WAIT_TIMEOUT, DELAY_BETWEEN_POPUPS
from app.database import DatabaseManager
from app.paths import get_variant_dir

logger = logging.getLogger(__name__)

# Hány variánsonként indítjuk újra a böngészőt
BROWSER_RESTART_EVERY = 100

# ---------------------------------------------------------------------------
# Segédfüggvények
# ---------------------------------------------------------------------------

def normalize_name(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip()).casefold()

def get_text(page: Page, selector: str) -> str:
    try:
        el = page.query_selector(selector)
        if not el:
            return ""
        return (el.inner_text() or "").strip()
    except Exception:
        return ""

def set_input_value(page: Page, selector: str, value: str):
    page.eval_on_selector(
        selector,
        """(el, v) => {
          el.value = v;
          el.dispatchEvent(new Event('input', { bubbles: true }));
          el.dispatchEvent(new Event('change', { bubbles: true }));
        }""",
        value,
    )

def click_dom(page: Page, selector: str):
    page.eval_on_selector(selector, "el => el.click()")

def fill_input(page: Page, selector: str, value: str):
    loc = page.locator(selector).first
    loc.scroll_into_view_if_needed(timeout=PAGE_LOAD_TIMEOUT)
    try:
        loc.click(timeout=5000)
        loc.fill(value, timeout=5000)
    except Exception:
        set_input_value(page, selector, value)

def click_and_wait_post(page: Page, selector: str):
    with page.expect_response(
        lambda r: r.url.endswith("/Engedelykereso/kereso") and r.request.method == "POST",
        timeout=PAGE_LOAD_TIMEOUT
    ):
        try:
            page.click(selector, timeout=5000)
        except Exception:
            click_dom(page, selector)

def collect_pdf_links(page: Page, container_selector: str) -> list:
    try:
        hrefs = page.eval_on_selector_all(
            f"{container_selector} a",
            "els=>els.map(a=>a.getAttribute('href')).filter(Boolean)",
        )
    except Exception:
        hrefs = []

    out = []
    for href in hrefs:
        if re.search(r"\.pdf(\?|$)", href, re.IGNORECASE):
            out.append(urljoin(NEBIH_SEARCH_URL, href))

    seen = set()
    deduped = []
    for h in out:
        if h not in seen:
            seen.add(h)
            deduped.append(h)
    return deduped

def save_popup_html(page: Page, container_selector: str, out_path: str) -> str:
    container = page.query_selector(container_selector)
    if not container:
        raise RuntimeError(f"Popup container not found: {container_selector}")

    head = page.eval_on_selector("head", "h=>h.innerHTML") or ""
    body_fragment = container.evaluate("e=>e.outerHTML")

    html = (
        "<!doctype html>\n"
        "<html lang=\"hu\">\n"
        "<head>\n"
        "<meta charset=\"utf-8\" />\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />\n"
        f"<base href=\"{NEBIH_SEARCH_URL}\" />\n"
        f"{head}\n"
        "</head>\n"
        "<body style=\"background:#fff; padding: 16px;\">\n"
        f"{body_fragment}\n"
        "</body>\n"
        "</html>\n"
    )

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)

    return hashlib.sha256(html.encode('utf-8')).hexdigest()

def close_popup(page: Page):
    close_sel = "#ContentPlaceHolder1_InfoNovszerControl_CloseButton"
    try:
        page.click(close_sel, timeout=5000)
    except Exception:
        click_dom(page, close_sel)
    page.wait_for_selector(close_sel, state="hidden", timeout=POPUP_WAIT_TIMEOUT)
    page.wait_for_selector(
        "#ContentPlaceHolder1_InfoNovszerControl_NovszerModalPopupExtender_backgroundElement",
        state="hidden",
        timeout=POPUP_WAIT_TIMEOUT,
    )

# ---------------------------------------------------------------------------
# Fő feldolgozó
# ---------------------------------------------------------------------------

def process_variant(page: Page, db: DatabaseManager, variant: dict, target_dir: str) -> bool:
    """
    Egyetlen variáns popup feldolgozása.
    Visszatér True-val ha sikeres, False-szal ha duplikált (kihagyta).
    Kivételt dob hiba esetén.
    """
    product_name = variant['name']
    page.evaluate("window.scrollTo(0, 0)")

    # 1. Keresés inicializálása
    click_and_wait_post(page, "#ContentPlaceHolder1_CancelButton")
    page.wait_for_timeout(300)
    fill_input(page, "#ContentPlaceHolder1_SzernevTextControl", product_name)
    click_and_wait_post(page, "#ContentPlaceHolder1_KeresesButton")
    page.wait_for_timeout(600)

    page.wait_for_selector(
        "table#ContentPlaceHolder1_NovszerGridView",
        timeout=PAGE_LOAD_TIMEOUT, state="attached"
    )

    rows = page.eval_on_selector_all(
        "table#ContentPlaceHolder1_NovszerGridView tr",
        """els => els.map(tr => {
            const tds = tr.querySelectorAll('td');
            if (tds.length < 6) return null;
            const a = tds[0].querySelector('a[href*="Select$"]');
            if (!a) return null;
            const status = td => {
                if (!td) return '';
                const icon = td.querySelector('.glyphicon');
                if (!icon) return td.title || '';
                if (icon.classList.contains('glyphicon-time')) return 'Lejárt';
                if (icon.classList.contains('glyphicon-ok')) return 'Igen';
                if (icon.classList.contains('glyphicon-remove')) return 'Nem';
                return icon.title || td.title || '';
            };
            return {
                href: a.getAttribute('href'),
                name: tds[1].innerText.trim(),
                type: tds[3].innerText.trim(),
                validity: tds[5].innerText.trim(),
                active_substance: tds[2].innerText.trim(),
                purpose: tds[4].innerText.trim(),
                akg: status(tds[6]),
                aop_1_bee_risk: status(tds[7]),
                aop_4_rotation: status(tds[8]),
                aop_5_biological_agent: status(tds[9]),
                organic: status(tds[10]),
                drone_application: status(tds[11])
            };
        }).filter(Boolean)"""
    )

    match_fields = {
        'name': 'name',
        'active_substance': 'active_substance',
        'product_type': 'type',
        'purpose': 'purpose',
        'validity': 'validity',
        'akg': 'akg',
        'aop_1_bee_risk': 'aop_1_bee_risk',
        'aop_4_rotation': 'aop_4_rotation',
        'aop_5_biological_agent': 'aop_5_biological_agent',
        'organic': 'organic',
        'drone_application': 'drone_application',
    }
    matching_rows = [
        row for row in rows
        if all(
            normalize_name(row[row_field]) == normalize_name(variant.get(variant_field))
            for variant_field, row_field in match_fields.items()
            if variant.get(variant_field) is not None
        )
    ]

    if not matching_rows:
        raise ValueError("Nem található a megfelelő sor a keresési találatok között.")

    occurrence_index = db.get_variant_occurrence_index(variant)
    if occurrence_index >= len(matching_rows):
        raise ValueError(
            "A termék több, azonos listaadatú engedélyével szerepel, de a keresési "
            "találatok között nincs meg a forráslistából várt előfordulás."
        )
    target_href = matching_rows[occurrence_index]['href']

    # 2. Popup megnyitása
    link = page.locator(f"a[href=\"{target_href}\"]").first
    link.scroll_into_view_if_needed(timeout=PAGE_LOAD_TIMEOUT)
    link.evaluate("e=>e.click()")
    page.wait_for_selector(
        "#ContentPlaceHolder1_InfoNovszerControl_CloseButton",
        timeout=POPUP_WAIT_TIMEOUT
    )

    # 3. Popup adatok kinyerése
    eng_szam = get_text(page, "#ContentPlaceHolder1_InfoNovszerControl_EngszamDiv")
    eng_tipus = get_text(page, "#ContentPlaceHolder1_InfoNovszerControl_EngTipusDiv")
    ervenyesseg = get_text(page, "#ContentPlaceHolder1_InfoNovszerControl_ErvenyessegDiv")
    v_key = f"{eng_szam}__{eng_tipus}__{ervenyesseg}"

    # 4. DUPLIKÁCIÓ ELLENŐRZÉS – van-e már done rekord ugyanerre a variant_key-re?
    existing = db.get_done_variant_by_key(v_key)
    if existing and existing['id'] != variant['id']:
        logger.info(
            f"Duplikált variant_key ({v_key}): kihagyva, már létezik #{existing['id']} "
            f"({existing['name']}). Jelölés: done_duplicate."
        )
        db.update_variant(
            variant['id'],
            variant_key=v_key,
            item_dir=existing['item_dir'],
            status='done',
            duplicate_of_variant_id=existing['id'],
        )
        # Popup lezárása (ne maradjon nyitva)
        try:
            close_popup(page)
        except Exception:
            pass
        return False  # duplikált, kihagyva

    # 5. Fájlok mentése
    var_dir = get_variant_dir(target_dir, v_key, product_name)
    popup_selector = "#ContentPlaceHolder1_InfoNovszerControl_NovszerPanel"
    html_path = os.path.join(var_dir, "popup.html")

    popup_hash = save_popup_html(page, popup_selector, html_path)

    # 6. Adatbázis frissítése
    db.update_variant(
        variant['id'],
        permit_number=eng_szam,
        permit_type=eng_tipus,
        permit_validity=ervenyesseg,
        variant_key=v_key,
        item_dir=var_dir,
        status='done',
        popup_hash=popup_hash,
        last_popup_download_at=time.strftime("%Y-%m-%dT%H:%M:%S"),
    )

    # 7. Dokumentum linkek kigyűjtése
    okirat_selector = "#ContentPlaceHolder1_InfoNovszerControl_OkiratUpdatePanel"
    pdf_urls = collect_pdf_links(page, okirat_selector)
    for url in pdf_urls:
        db.add_document(variant['id'], url, url.split('/')[-1])

    # 8. Popup lezárása
    close_popup(page)
    return True  # sikeresen feldolgozva


# ---------------------------------------------------------------------------
# Böngésző kezelő
# ---------------------------------------------------------------------------

def _create_page(playwright, browser_holder: list) -> tuple:
    """Új böngészőt és page-t hoz létre; a régi browser_holder-ben van, ha újra kell indítani."""
    if browser_holder and browser_holder[0]:
        try:
            browser_holder[0].close()
        except Exception:
            pass
    browser = playwright.chromium.launch(headless=True)
    context = browser.new_context(viewport={"width": 1400, "height": 900})
    page = context.new_page()
    page.goto(NEBIH_SEARCH_URL, wait_until="networkidle", timeout=PAGE_LOAD_TIMEOUT)
    browser_holder.clear()
    browser_holder.append(browser)
    # context-et is tároljuk, hogy explicit close() hívható legyen
    return browser, context, page


# ---------------------------------------------------------------------------
# Fő scraper függvény
# ---------------------------------------------------------------------------

def run_popup_scraper(
    db: DatabaseManager,
    run_id: int,
    target_dir: str,
    stop_event: threading.Event,
    include_failed: bool = False,
    max_variants: int = None,
    update_progress_cb=None,
):
    logger.info("Popup letöltés fázis elindítva.")
    pending_variants = db.get_pending_variants(include_failed=include_failed)

    if not pending_variants:
        logger.info("Nincs feldolgozásra váró popup.")
        return

    if max_variants is not None and max_variants > 0:
        logger.info(
            f"Tesztlimit aktív: csak az első {max_variants} variáns kerül feldolgozásra "
            f"(összesen {len(pending_variants)} pending)."
        )
        pending_variants = pending_variants[:max_variants]

    total = len(pending_variants)
    processed = 0
    duplicates = 0
    failed_count = 0

    browser_holder = [None]

    with sync_playwright() as p:
        _, ctx, page = _create_page(p, browser_holder)

        for idx, variant in enumerate(pending_variants):
            if stop_event.is_set():
                logger.info("Megszakítás kérve a popup letöltés közben.")
                break

            if update_progress_cb:
                update_progress_cb(
                    f"Popup feldolgozás: {idx + 1} / {total} – {variant['name']}"
                )

            logger.info(f"Feldolgozás alatt: {variant['name']} (ID: {variant['id']})")
            db.update_variant(variant['id'], status='in_progress')

            # Periodikus browser restart
            if idx > 0 and idx % BROWSER_RESTART_EVERY == 0:
                logger.info(f"Browser restart {idx} feldolgozott variáns után.")
                try:
                    _, ctx, page = _create_page(p, browser_holder)
                except Exception as restart_err:
                    logger.error(f"Browser restart sikertelen: {restart_err}")

            try:
                is_real = process_variant(page, db, variant, target_dir)
                if is_real:
                    processed += 1
                    db.update_run(run_id, processed_variants=processed)
                else:
                    duplicates += 1
                    db.update_run(run_id, duplicate_variants_skipped=duplicates)
                page.wait_for_timeout(int(DELAY_BETWEEN_POPUPS * 1000))

            except Exception as e:
                logger.error(
                    f"Hiba a(z) {variant['name']} popup feldolgozása közben: {e}",
                    exc_info=True
                )
                err_count = (variant.get('error_count') or 0) + 1
                status = 'failed' if err_count >= 3 else 'retry_pending'
                db.update_variant(
                    variant['id'],
                    status=status,
                    error_count=err_count,
                    last_error=str(e)
                )
                failed_count += 1

                # Próbálja újraindítani a böngészőt hiba után
                try:
                    _, ctx, page = _create_page(p, browser_holder)
                    logger.info("Browser újraindítva a hiba után.")
                except Exception as restart_err:
                    logger.error(f"Browser restart sikertelen hiba után: {restart_err}")

        # Böngésző és context bezárása
        try:
            ctx.close()
        except Exception:
            pass
        try:
            browser_holder[0].close()
        except Exception:
            pass

    logger.info(
        f"Popup letöltés fázis befejeződött. "
        f"Feldolgozva: {processed}, Duplikált: {duplicates}, Hibás: {failed_count}"
    )
