import re
import logging
from playwright.sync_api import sync_playwright, Page
from bs4 import BeautifulSoup

from app.config import NEBIH_SEARCH_URL, DELAY_BETWEEN_PAGES, PAGE_LOAD_TIMEOUT
from app.database import DatabaseManager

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
                'variant_key': None # Később fogjuk beállítani a popup-ban, vagy ideiglenesen generáljuk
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
    """Megpróbálja kinyerni az utolsó oldal számát a lapozóból."""
    if not panel_html:
        return 1
    soup = BeautifulSoup(panel_html, 'html.parser')
    table = soup.find('table', id='ContentPlaceHolder1_NovszerGridView')
    if not table:
        return 1
    
    pager_row = table.find('tr', class_='GridViewPagerStyle')
    if not pager_row:
        return 1
        
    page_numbers = []
    for td in pager_row.find_all('td'):
        a_tags = td.find_all('a')
        for a in a_tags:
            try:
                page_numbers.append(int(a.get_text(strip=True)))
            except ValueError:
                pass
        span = td.find('span')
        if span:
            try:
                page_numbers.append(int(span.get_text(strip=True)))
            except ValueError:
                pass
                
    if page_numbers:
        return max(page_numbers)
    return 1

def run_list_scraper(db: DatabaseManager, run_id: int, max_pages: int = None, update_progress_cb=None):
    logger.info("Lista letöltés fázis elindítva.")
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={'width': 1280, 'height': 720})
        
        try:
            logger.info("Főoldal betöltése...")
            page.goto(NEBIH_SEARCH_URL, wait_until='networkidle', timeout=PAGE_LOAD_TIMEOUT)
            
            # Üres keresés
            logger.info("Keresés indítása (üres mezőkkel)...")
            text = do_postback(page, 'ctl00$ContentPlaceHolder1$KeresesButton', '')
            panel_html, hidden = parse_delta(text)
            update_hidden_fields(page, hidden)
            
            # Név szerinti rendezés (opcionális, de jó, hogy stabil legyen)
            logger.info("Rendezés Név szerint...")
            text = do_postback(page, 'ctl00$ContentPlaceHolder1$NovszerGridView', 'Sort$SzerNev')
            panel_html, hidden = parse_delta(text)
            update_hidden_fields(page, hidden)
            
            total_pages = determine_total_pages(panel_html)
            end_page = total_pages
            if max_pages and max_pages < total_pages:
                end_page = max_pages
                logger.info(f"Limitált mód: csak az első {end_page} oldalt kérjük le a {total_pages}-ből.")
            else:
                logger.info(f"Összesen {total_pages} oldal található.")
            
            db.update_run(run_id, total_list_pages=end_page)
            
            total_variants_collected = 0
            
            # Oldalak feldolgozása
            for pg in range(1, end_page + 1):
                if update_progress_cb:
                    update_progress_cb(f"Lista letöltése: {pg} / {end_page} oldal")
                
                if pg > 1:
                    logger.info(f"Navigálás az {pg}. oldalra...")
                    text = do_postback(page, 'ctl00$ContentPlaceHolder1$NovszerGridView', f'Page${pg}')
                    panel_html, hidden = parse_delta(text)
                    update_hidden_fields(page, hidden)
                    page.wait_for_timeout(DELAY_BETWEEN_PAGES * 1000)
                
                rows = extract_rows_from_html(panel_html, pg)
                for r in rows:
                    db.upsert_variant(run_id, r)
                    
                total_variants_collected += len(rows)
                logger.info(f"Oldal {pg} feldolgozva. Mentve: {len(rows)} sor.")
                
                # Frissítjük a statisztikát menet közben
                db.update_run(run_id, total_variants=total_variants_collected)
                
        except Exception as e:
            logger.error(f"Hiba a lista letöltése során: {e}", exc_info=True)
            raise
        finally:
            browser.close()
            
    logger.info("Lista letöltés fázis befejeződött.")
