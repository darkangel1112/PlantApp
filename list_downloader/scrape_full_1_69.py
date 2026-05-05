from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup
import pandas as pd
import csv
import os

url = 'https://novenyvedoszer.nebih.gov.hu/Engedelykereso/kereso'

OUTPUT = r'D:\GPT_Projekt\Növényvédőszerek\Adengo\lista_elso_3_oldal.xlsx'
PROGRESS_CSV = r'D:\GPT_Projekt\Növényvédőszerek\Adengo\_progress_full.csv'

END_PAGE = 69


def parse_delta(text):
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


def extract_rows_from_html(panel_html):
    if not panel_html:
        return []
    soup = BeautifulSoup(panel_html, 'html.parser')
    table = soup.find('table', id='ContentPlaceHolder1_NovszerGridView')
    if not table:
        return []
    rows = []
    for tr in table.find_all('tr'):
        tds = tr.find_all('td')
        if not tds:
            continue
        texts = [td.get_text(strip=True) for td in tds]
        if len(texts) >= 6 and texts[0] == 'Kiválaszt':
            rows.append({
                'Név': texts[1],
                'Hatóanyag': texts[2],
                'Típus': texts[3],
                'Rendeltetés': texts[4],
                'Érvényesség': texts[5],
            })
    return rows


def update_hidden_fields(page, hidden):
    for name, value in hidden.items():
        page.evaluate('''(n, v) => {
            const el = document.getElementById(n);
            if (el) el.value = v;
        }''', [name, value])


def do_postback(page, target, argument):
    with page.expect_response(lambda r: r.url.endswith('/Engedelykereso/kereso') and r.request.method == 'POST') as resp_info:
        page.evaluate('''(args) => {
            const a = document.createElement('a');
            a.href = `javascript:__doPostBack('${args[0]}','${args[1]}')`;
            document.body.appendChild(a);
            a.click();
            a.remove();
        }''', [target, argument])
    resp = resp_info.value
    return resp.text()


# prepare progress csv
if os.path.exists(PROGRESS_CSV):
    os.remove(PROGRESS_CSV)
with open(PROGRESS_CSV, 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['Név','Hatóanyag','Típus','Rendeltetés','Érvényesség'])
    w.writeheader()

all_rows = []

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1280, 'height': 720})
    page.goto(url, wait_until='networkidle')

    # Search (empty filters)
    text = do_postback(page, 'ctl00$ContentPlaceHolder1$KeresesButton', '')
    panel_html, hidden = parse_delta(text)
    update_hidden_fields(page, hidden)

    # Sort by Név
    text = do_postback(page, 'ctl00$ContentPlaceHolder1$NovszerGridView', 'Sort$SzerNev')
    panel_html, hidden = parse_delta(text)
    update_hidden_fields(page, hidden)

    # Page 1 from sorted response
    rows = extract_rows_from_html(panel_html)
    all_rows.extend(rows)
    with open(PROGRESS_CSV, 'a', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=['Név','Hatóanyag','Típus','Rendeltetés','Érvényesség'])
        for r in rows:
            w.writerow(r)
    print('Collected page 1', len(rows))

    # Pages 2..END_PAGE
    for pg in range(2, END_PAGE + 1):
        text = do_postback(page, 'ctl00$ContentPlaceHolder1$NovszerGridView', f'Page${pg}')
        panel_html, hidden = parse_delta(text)
        update_hidden_fields(page, hidden)
        rows = extract_rows_from_html(panel_html)
        all_rows.extend(rows)
        with open(PROGRESS_CSV, 'a', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=['Név','Hatóanyag','Típus','Rendeltetés','Érvényesség'])
            for r in rows:
                w.writerow(r)
        print(f'Collected page {pg}', len(rows))

    browser.close()

# write excel

df = pd.DataFrame(all_rows, columns=['Név','Hatóanyag','Típus','Rendeltetés','Érvényesség'])
with pd.ExcelWriter(OUTPUT, engine='openpyxl') as writer:
    df.to_excel(writer, index=False, sheet_name='Lista')

print(f'Wrote pages 1-{END_PAGE}. Total rows: {len(df)}')

