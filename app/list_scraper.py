import logging
import os
import re
import threading
import unicodedata

import pandas as pd
from bs4 import BeautifulSoup
from playwright.sync_api import Page, sync_playwright

from app.config import DELAY_BETWEEN_PAGES, NEBIH_SEARCH_URL, PAGE_LOAD_TIMEOUT
from app.database import DatabaseManager
from app.identity import list_identity, make_list_variant_key
from app.paths import get_snapshot_dir

logger = logging.getLogger(__name__)

MAX_LIST_PAGES = 2000

FIELD_HEADERS = {
    "name": {"nev"},
    "active_substance": {"hatoanyag"},
    "product_type": {"tipus"},
    "purpose": {"rendeltetes"},
    "validity": {"ervenyesseg"},
    "akg": {"akg"},
    "aop_1_bee_risk": {"aop 1 meh vesz", "aop 1 mehvesz"},
    "aop_4_rotation": {"aop 4 forg nelk", "aop 4 forg nelkul"},
    "aop_5_biological_agent": {"aop 5 biologiai agens"},
    "organic": {"oko"},
    "drone_application": {"dron"},
}

FALLBACK_COLUMNS = {
    "name": 1,
    "active_substance": 2,
    "product_type": 3,
    "purpose": 4,
    "validity": 5,
    "akg": 6,
    "aop_1_bee_risk": 7,
    "aop_4_rotation": 8,
    "aop_5_biological_agent": 9,
    "organic": 10,
    "drone_application": 11,
}


def normalize_header(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text or "")
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    normalized = re.sub(r"[^a-zA-Z0-9]+", " ", normalized)
    return " ".join(normalized.casefold().split())


def parse_delta(text: str):
    tokens = text.split("|")
    panel_html = None
    hidden = {}
    index = 0
    while index < len(tokens) - 2:
        if tokens[index] == "updatePanel":
            if tokens[index + 1] == "ContentPlaceHolder1_GridViewUpdatePanel":
                panel_html = tokens[index + 2]
            index += 3
            continue
        if tokens[index] == "hiddenField":
            hidden[tokens[index + 1]] = tokens[index + 2]
            index += 3
            continue
        index += 1

    if panel_html is None and "contentplaceholder1_novszergridview" in text.casefold():
        panel_html = text
    return panel_html, hidden


def cell_text(cell) -> str:
    value = cell.get("title")
    if value and cell.find(class_=re.compile(r"glyphicon")):
        return " ".join(value.split())
    return " ".join(cell.get_text(" ", strip=True).split())


def icon_status(cell) -> str | None:
    icon = cell.find(class_=re.compile(r"glyphicon"))
    if not icon:
        title = cell.get("title", "")
        return " ".join(title.split()) or None

    classes = " ".join(icon.get("class", []))
    title = " ".join((icon.get("title") or cell.get("title") or "").split())
    if "glyphicon-time" in classes:
        return "Lejárt"
    if "glyphicon-ok" in classes:
        return "Igen"
    if "glyphicon-remove" in classes:
        return "Nem"
    return title or None


def extract_rows_from_html(panel_html: str, page_num: int):
    if not panel_html:
        return []

    soup = BeautifulSoup(panel_html, "html.parser")
    table = soup.find("table", id="ContentPlaceHolder1_NovszerGridView")
    if not table:
        return []

    header_row = table.find("tr")
    header_cells = header_row.find_all(["td", "th"], recursive=False) if header_row else []
    header_indexes = {}
    for column_index, cell in enumerate(header_cells):
        normalized = normalize_header(cell.get_text(" ", strip=True))
        for field, names in FIELD_HEADERS.items():
            if normalized in names:
                header_indexes[field] = column_index

    rows = []
    for row_index, tr in enumerate(table.find_all("tr")):
        if tr.find_parent("table") is not table:
            continue
        cells = tr.find_all(["td", "th"], recursive=False)
        if len(cells) < 6:
            continue

        action_link = cells[0].find("a", href=re.compile(r"__doPostBack.*Select\$"))
        if not action_link:
            continue
        select_href = action_link.get("href")
        match = re.search(r"__doPostBack\('(.*?)',\s*'(.*?)'\)", select_href or "")
        target, argument = match.groups() if match else (None, None)

        values = {}
        for field, fallback_index in FALLBACK_COLUMNS.items():
            column_index = header_indexes.get(field, fallback_index)
            values[field] = cells[column_index] if column_index < len(cells) else None

        name = cell_text(values["name"]) if values["name"] else ""
        active_substance = cell_text(values["active_substance"]) if values["active_substance"] else ""
        product_type = cell_text(values["product_type"]) if values["product_type"] else ""
        purpose = cell_text(values["purpose"]) if values["purpose"] else ""
        validity_cell = values["validity"]
        validity = cell_text(validity_cell) if validity_cell else ""
        validity_icon = validity_cell.find(class_=re.compile(r"glyphicon")) if validity_cell else None
        validity_status = "Lejárt" if validity_icon and "glyphicon-time" in validity_icon.get("class", []) else (
            "Érvényes" if validity else None
        )

        variant_key = (
            f"name:{name}|sub:{active_substance}|validity:{validity}|"
            f"page:{page_num}|arg:{argument or ''}"
        )
        row = {
            "source_page": page_num,
            "source_row_index": row_index,
            "name": name,
            "active_substance": active_substance,
            "product_type": product_type,
            "purpose": purpose,
            "validity": validity,
            "validity_status": validity_status,
            "list_select_href": select_href,
            "list_postback_target": target,
            "list_postback_argument": argument,
            "variant_key": variant_key,
        }
        for field in (
            "akg",
            "aop_1_bee_risk",
            "aop_4_rotation",
            "aop_5_biological_agent",
            "organic",
            "drone_application",
        ):
            cell = values[field]
            row[field] = icon_status(cell) if cell else None

        if name:
            rows.append(row)
    return rows


def update_hidden_fields(page: Page, hidden: dict):
    for name, value in hidden.items():
        page.evaluate(
            """(n, v) => {
              const el = document.getElementById(n);
              if (el) el.value = v;
            }""",
            [name, value],
        )


def do_postback(page: Page, target: str, argument: str):
    with page.expect_response(
        lambda response: response.url.endswith("/Engedelykereso/kereso")
        and response.request.method == "POST",
        timeout=PAGE_LOAD_TIMEOUT,
    ) as response_info:
        page.evaluate(
            """(args) => {
              const link = document.createElement('a');
              link.href = `javascript:__doPostBack('${args[0]}','${args[1]}')`;
              document.body.appendChild(link);
              link.click();
              link.remove();
            }""",
            [target, argument],
        )
    return response_info.value.text()


def _page_fingerprint(rows: list[dict]) -> tuple:
    fields = (
        "name",
        "active_substance",
        "product_type",
        "purpose",
        "validity",
        "list_postback_argument",
        "akg",
        "aop_1_bee_risk",
        "aop_4_rotation",
        "aop_5_biological_agent",
        "organic",
        "drone_application",
    )
    return tuple(tuple(row.get(field) for field in fields) for row in rows)


def run_list_scraper(
    db: DatabaseManager,
    run_id: int,
    target_dir: str,
    stop_event: threading.Event,
    max_pages: int = None,
    update_progress_cb=None,
):
    logger.info("Lista letöltés fázis elindítva.")
    page_limit = min(max_pages, MAX_LIST_PAGES) if max_pages else MAX_LIST_PAGES

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        all_rows_for_snapshot = []
        previous_fingerprint = None
        identity_occurrences = {}
        panel_html = None

        try:
            logger.info("NÉBIH kereső betöltése...")
            page.goto(NEBIH_SEARCH_URL, wait_until="networkidle", timeout=PAGE_LOAD_TIMEOUT)
            if stop_event.is_set():
                return

            logger.info("Keresés indítása üres feltételekkel...")
            response_text = do_postback(
                page,
                "ctl00$ContentPlaceHolder1$KeresesButton",
                "",
            )
            panel_html, hidden = parse_delta(response_text)
            update_hidden_fields(page, hidden)
            if not panel_html:
                raise RuntimeError("A NÉBIH keresési válaszában nem található az eredménytábla.")
            if stop_event.is_set():
                return

            logger.info("Találatok rendezése név szerint...")
            response_text = do_postback(
                page,
                "ctl00$ContentPlaceHolder1$NovszerGridView",
                "Sort$SzerNev",
            )
            panel_html, hidden = parse_delta(response_text)
            update_hidden_fields(page, hidden)
            if not panel_html:
                raise RuntimeError("A rendezési válaszban nem található az eredménytábla.")

            total_variants_collected = 0
            processed_page_count = 0
            page_number = 1
            while page_number <= page_limit:
                if stop_event.is_set():
                    logger.info("Megszakítás kérve a lista letöltése közben.")
                    break

                if page_number > 1:
                    try:
                        response_text = do_postback(
                            page,
                            "ctl00$ContentPlaceHolder1$NovszerGridView",
                            f"Page${page_number}",
                        )
                    except Exception as error:
                        raise RuntimeError(
                            f"A(z) {page_number}. listaoldal kérése sikertelen; a tükrözés nem teljes."
                        ) from error
                    panel_html, hidden = parse_delta(response_text)
                    update_hidden_fields(page, hidden)
                    if not panel_html:
                        raise RuntimeError(
                            f"A(z) {page_number}. oldal válaszában nem található az eredménytábla."
                        )
                    page.wait_for_timeout(DELAY_BETWEEN_PAGES * 1000)

                rows = extract_rows_from_html(panel_html, page_number)
                if not rows:
                    if page_number == 1:
                        raise RuntimeError(
                            "A NÉBIH eredménytáblája megérkezett, de nem találtam terméksorokat. "
                            "Az oldal szerkezete megváltozhatott; a pipeline-t leállítottam."
                        )
                    logger.info(f"Elérte a lista végét a(z) {page_number - 1}. oldal után.")
                    break

                fingerprint = _page_fingerprint(rows)
                if fingerprint == previous_fingerprint:
                    raise RuntimeError(
                        f"A lapozás a(z) {page_number}. oldalon nem haladt tovább; "
                        "az ismétlődő oldalt nem mentettem el."
                    )
                previous_fingerprint = fingerprint

                for row in rows:
                    identity = list_identity(row)
                    occurrence_index = identity_occurrences.get(identity, 0)
                    identity_occurrences[identity] = occurrence_index + 1
                    stable_key = make_list_variant_key(row, occurrence_index)
                    row["list_variant_key"] = stable_key
                    row["variant_key"] = stable_key

                if update_progress_cb:
                    suffix = f" / {max_pages}" if max_pages else ""
                    update_progress_cb(f"Lista letöltése: {page_number}{suffix} oldal")

                for row in rows:
                    db.upsert_variant(run_id, row)
                all_rows_for_snapshot.extend(rows)
                total_variants_collected += len(rows)
                processed_page_count = page_number
                db.update_run(
                    run_id,
                    total_list_pages=page_number,
                    total_variants=total_variants_collected,
                )
                logger.info(f"{page_number}. oldal feldolgozva: {len(rows)} variáns.")

                if max_pages and page_number >= max_pages:
                    logger.info(f"A tesztlimit elérte a(z) {max_pages}. oldalt.")
                    break
                if page_number >= MAX_LIST_PAGES and (
                    not max_pages or max_pages > MAX_LIST_PAGES
                ):
                    raise RuntimeError(
                        f"A lista elérte a {MAX_LIST_PAGES} oldalas biztonsági korlátot; "
                        "a letöltés teljessége nem igazolható."
                    )
                page_number += 1

            if stop_event.is_set():
                return
            if not all_rows_for_snapshot:
                raise RuntimeError("A lista letöltése nulla variánst talált; a futás nem tekinthető sikeresnek.")

            snapshot_dir = get_snapshot_dir(target_dir)
            dataframe = pd.DataFrame(all_rows_for_snapshot)
            dataframe.to_csv(
                os.path.join(snapshot_dir, "list.csv"),
                index=False,
                encoding="utf-8-sig",
            )
            dataframe.to_excel(os.path.join(snapshot_dir, "list.xlsx"), index=False)
            logger.info(
                f"Lista snapshot mentve: {snapshot_dir} "
                f"({total_variants_collected} variáns, {processed_page_count} oldal)."
            )
        except Exception:
            logger.exception("Hiba a lista letöltése során.")
            raise
        finally:
            browser.close()

    logger.info("Lista letöltés fázis befejeződött.")
