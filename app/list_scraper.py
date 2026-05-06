import re
import logging
import pandas as pd
import os
import threading
from playwright.sync_api import sync_playwright, Page
from bs4 import BeautifulSoup

from app.config import NEBIH_SEARCH_URL, DELAY_BETWEEN_PAGES, PAGE_LOAD_TIMEOUT
from app.database import DatabaseManager
from app.paths import get_snapshot_dir

logger = logging.getLogger(__name__)

def parse_delta(text: str):
    tokens = text.split('|')
    panel_html = None
    hidden = {}
    i = 0
    while i < len(tokens) - 2:
        if tokens[i] == 'updatePanel':
            if tokens[i+1] == 'ContentPlaceHolder1_GridViewUpdatePanel':
                panel_html = tokens[i+2]
            i += 3
            continue
        if tokens[i] == 'hiddenField':
            hidden[tokens[i+1]] = tokens[i+2]
            i += 3
            continue
        i += 1
    return panel_html, hidden

def extract_rows_from_html(panel_html: str, page_num: int):
    if not panel_html:
        return []
    soup = BeautifulSoup(panel_html, 'html.parser')
    table = soup.find('table', id='ContentPlaceHolder1_NovszerGridView')
    if not table:
        return []
    
    rows = []
    for idx, tr in enumerate(table.find_all('tr')):
        tds = tr.find_all('td')
        if not tds:
            continue
            
        texts = [td.get_text(strip=True) for td in tds]
        if len(texts) >= 6 and texts[0] == 'Kiválaszt':
            a_tag = tds[0].find('a')
            select_href = a_tag.get('href') if a_tag else None
            
            target, argument = None, None
            if select_href and "javascript:__doPostBack(" in select_href:
                m = re.search(r"__doPostBack\('(.*?)',\s*'(.*?)'\)", select_href)
                if m:
                    target = m.group(1)
                    argument = m.group(2)
            
            # Kombinált tartalom+pozíció alapú kulcs:
            # - A tartalom (név, hatóanyag, érvényesség) az elsődleges azonosító
            # - A page+argument kiegészítés garantálja az egyediséget lapozásnál,
            #   mert a Select$N argument oldalanként ismétlődik (1. oldal Select$1
            #   == 2. oldal Select$1, de különböző termék!)
            vkey = (
                f"name:{texts[1]}|sub:{texts[2]}|"
                f"validity:{texts[5]}|page:{page_num}|arg:{argument or ''}"
            )
            rows.append({
                'source_page': page_num,
                'source_row_index': idx,
                'name': texts[1],
                'active_substance': texts[2],
                'product_type': texts[3],
                'purpose': texts[4],
                'validity': texts[5],
                'list_select_href': select_href,
                'list_postback_target': target,
                'list_postback_argument': argument,
                'variant_key': vkey,
            })
    return rows

def update_hidden_fields(page: Page, hidden: dict):
    for name, value in hidden.items():
        page.evaluate('''(n, v) => {
            const el = document.getElementById(n);
            if (el) el.value = v;
        }''', [name, value])

def do_postback(page: Page, target: str, argument: str):
    with page.expect_response(lambda r: r.url.endswith('/Engedelykereso/kereso') and r.request.method == 'POST', timeout=PAGE_LOAD_TIMEOUT) as resp_info:
        page.evaluate('''(args) => {
            const a = document.createElement('a');
            a.href = `javascript:__doPostBack('${args[0]}','${args[1]}')`;
            document.body.appendChild(a);
            a.click();
            a.remove();
        }''', [target, argument])
    resp = resp_info.value
    return resp.text()

def determine_total_pages(panel_html: str) -> int:
    """Megpróbálja kinyerni az utolsó oldal számát a lapozóból. Default 69, ha nem megy."""
    DEFAULT_PAGES = 69
    if not panel_html:
        return DEFAULT_PAGES
    soup = BeautifulSoup(panel_html, 'html.parser')
    table = soup.find('table', id='ContentPlaceHolder1_NovszerGridView')
    if not table:
        return DEFAULT_PAGES
    
    pager_row = table.find('tr', class_='GridViewPagerStyle')
    if not pager_row:
        return DEFAULT_PAGES
        
    page_numbers = []
    for td in pager_row.find_all('td'):
        for el in td.find_all(['a', 'span']):
            try:
                page_numbers.append(int(el.get_text(strip=True)))
            except ValueError:
                pass
                
    if page_numbers:
        detected = max(page_numbers)
        # ASP.NET pager blocks lehetnek csonkák, így legalább a defaultig iterálunk
        return max(detected, DEFAULT_PAGES)
    return DEFAULT_PAGES

def run_list_scraper(db: DatabaseManager, run_id: int, target_dir: str, stop_event: threading.Event, max_pages: int = None, update_progress_cb=None):
    logger.info("Lista letöltés fázis elindítva.")
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={'width': 1280, 'height': 720})
        all_rows_for_snapshot = []
        
        try:
            logger.info("Főoldal betöltése...")
            page.goto(NEBIH_SEARCH_URL, wait_until='networkidle', timeout=PAGE_LOAD_TIMEOUT)
            if stop_event.is_set(): return
            
            # Üres keresés
            logger.info("Keresés indítása (üres mezőkkel)...")
            text = do_postback(page, 'ctl00$ContentPlaceHolder1$KeresesButton', '')
            panel_html, hidden = parse_delta(text)
            update_hidden_fields(page, hidden)
            if stop_event.is_set(): return
            
            # Név szerinti rendezés
            logger.info("Rendezés Név szerint...")
            text = do_postback(page, 'ctl00$ContentPlaceHolder1$NovszerGridView', 'Sort$SzerNev')
            panel_html, hidden = parse_delta(text)
            update_hidden_fields(page, hidden)
            
            total_pages = determine_total_pages(panel_html)
            end_page = total_pages
            if max_pages and max_pages < total_pages:
                end_page = max_pages
                logger.info(f"Limitált mód: csak az első {end_page} oldalt kérjük le.")
            else:
                logger.info(f"Kezdődik a letöltés. Becsült vagy alapértelmezett oldal: {end_page}")
            
            db.update_run(run_id, total_list_pages=end_page)
            
            total_variants_collected = 0
            
            # Oldalak feldolgozása
            for pg in range(1, end_page + 1):
                if stop_event.is_set():
                    logger.info("Megszakítás kérve a lista letöltés közben.")
                    break
                    
                if update_progress_cb:
                    update_progress_cb(f"Lista letöltése: {pg} / {end_page} oldal")
                
                if pg > 1:
                    logger.info(f"Navigálás az {pg}. oldalra...")
                    try:
                        text = do_postback(page, 'ctl00$ContentPlaceHolder1$NovszerGridView', f'Page${pg}')
                        panel_html, hidden = parse_delta(text)
                        update_hidden_fields(page, hidden)
                    except Exception as e:
                        logger.error(f"Hiba a {pg}. oldal letöltésekor: {e}")
                        break # Ha egy oldal betöltése hibázik, a ciklus megáll.
                    page.wait_for_timeout(DELAY_BETWEEN_PAGES * 1000)
                
                rows = extract_rows_from_html(panel_html, pg)
                if not rows:
                    logger.info(f"A(z) {pg}. oldalon nem található több sor. Leállás.")
                    break
                    
                all_rows_for_snapshot.extend(rows)
                
                for r in rows:
                    db.upsert_variant(run_id, r)
                    
                total_variants_collected += len(rows)
                logger.info(f"Oldal {pg} feldolgozva. Mentve: {len(rows)} sor.")
                
                # Frissítjük a statisztikát menet közben
                db.update_run(run_id, total_variants=total_variants_collected)
                
            # Snapshot mentés a ciklus után
            if all_rows_for_snapshot:
                snap_dir = get_snapshot_dir(target_dir)
                df = pd.DataFrame(all_rows_for_snapshot)
                csv_path = os.path.join(snap_dir, "list.csv")
                excel_path = os.path.join(snap_dir, "list.xlsx")
                df.to_csv(csv_path, index=False, encoding='utf-8')
                try:
                    df.to_excel(excel_path, index=False)
                    logger.info(f"Snapshot lementve: {snap_dir}")
                except Exception as e:
                    logger.error(f"Hiba az Excel snapshot mentése közben: {e}")
                
        except Exception as e:
            logger.error(f"Hiba a lista letöltése során: {e}", exc_info=True)
            raise
        finally:
            browser.close()
            
    logger.info("Lista letöltés fázis befejeződött.")
