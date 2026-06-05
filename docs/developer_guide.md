# 🛠️ Fejlesztői dokumentáció – PlantApp

## Tartalomjegyzék
1. [Architektúra áttekintés](#1-architektúra-áttekintés)
2. [Modulok leírása](#2-modulok-leírása)
3. [Adatbázis séma](#3-adatbázis-séma)
4. [Státuszok és életciklus](#4-státuszok-és-életciklus)
5. [Pipeline módok](#5-pipeline-módok)
6. [Streamlit UI felépítése](#6-streamlit-ui-felépítése)
7. [Fejlesztői környezet](#7-fejlesztői-környezet)
8. [Ismert korlátok](#8-ismert-korlátok)
9. [Változásnapló](#9-változásnapló)

---

## 1. Architektúra áttekintés

```
                    ┌──────────────────────────────────┐
                    │         NÉBIH weboldal            │
                    │  (ASP.NET WebForms, Playwright)   │
                    └────────────┬─────────────────────┘
                                 │ Scraping
                    ┌────────────▼─────────────────────┐
                    │          Pipeline (app/)           │
                    │  list_scraper → popup_scraper      │
                    │           → pdf_downloader         │
                    └────────────┬─────────────────────┘
                                 │ SQLite + fájlrendszer
                    ┌────────────▼─────────────────────┐
                    │    Nebih_offline_Tukor/            │
                    │    ├── data/nebih_mirror.sqlite    │
                    │    └── items/<termék>/<variáns>/  │
                    │        ├── popup.html              │
                    │        └── pdf/                   │
                    └────────────┬─────────────────────┘
                                 │ Read-only lekérdezés
                    ┌────────────▼─────────────────────┐
                    │       Streamlit UI (streamlit_app/)│
                    │   Keresés | Részletek | Karbantartás│
                    └──────────────────────────────────┘
```

---

## 2. Modulok leírása

### `app/pipeline.py` – Pipeline orchestrator
A fő vezérlő osztály. Három módot implementál:
- `run_all()` – teljes letükrözés (full_sync)
- `resume_interrupted()` – folytatás (resume): csak pending elemek
- `retry_failed()` – újrapróbálás: failed státuszú elemek

Minden mód a következő sorrendben fut:
1. `run_list_scraper()` – listaoldalak végigpásztázása
2. `run_popup_scraper()` – Törzskönyv popup HTML letöltése
3. `run_pdf_downloader()` – PDF fájlok letöltése

### `app/list_scraper.py` – Lista scraper
Playwright-tal végigmegy a NÉBIH EngedélyKereső listaoldalain.  
Minden megtalált variánst `upsert_variant()` hívással ment a DB-be.

**Fontos:** A NÉBIH ASP.NET PostBack mechanizmust használ lapozáshoz → Playwright szükséges.

### `app/popup_scraper.py` – Popup scraper
A NÉBIH keresőjébe beírja a termék nevét, megtalálja a sort, majd kinyeri a Törzskönyv HTML tartalmát. BeautifulSoup-pal tisztítja, majd `popup.html` fájlba menti.

**Hibák típusai:**
- `Nem található a megfelelő sor` → termék már nem szerepel a NÉBIH-ben
- `TimeoutError` → NÉBIH szerver nem válaszolt

### `app/pdf_downloader.py` – PDF letöltő
Requests könyvtárral tölti le a PDF-eket a NÉBIH DocumentHandler.ashx végpontjáról.  
Magic bytes ellenőrzéssel (`%PDF`) validálja hogy valódi PDF-et kapott-e.

**Hibák típusai:**
- `Nem PDF tartalom` → a szerver HTML hibaoldalt adott vissza (dokumentum nem elérhető)

### `app/database.py` – DatabaseManager
SQLite adatbázis-kezelő. Legfontosabb metódusok:

| Metódus | Leírás |
|---|---|
| `upsert_variant()` | Variáns létrehozása vagy frissítése |
| `upsert_document()` | Dokumentum rekord kezelése |
| `get_pending_variants(include_failed)` | Feldolgozandó variánsok lekérése |
| `get_pending_documents(include_failed)` | Letöltendő dokumentumok lekérése |
| `get_failed_variants()` | Hibás popup-ok UI-hoz |
| `get_failed_documents()` | Hibás PDF-ek UI-hoz |
| `set_ignored(variant_ids, document_ids)` | Elemek ignored státuszba helyezése |
| `reset_in_progress()` | Beragadt in_progress rekordok visszaállítása |

### `streamlit_app/pipeline_runner.py` – Pipeline háttérszál
Thread-safe wrapper a Pipeline futtatásához Streamlit-ből.  
A logokat egy `queue.Queue`-ba gyűjti, az UI 3 másodpercenként olvassa.

### `streamlit_app/db_reader.py` – Read-only lekérdezések
Csak olvasható SQLite kapcsolattal dolgozik (mode=ro). Az UI-hoz optimalizált lekérdezések.

**Fontos függvény:** `get_failed_items()` – human-readable hiba-klasszifikációval adja vissza a failed elemeket.

### `streamlit_app/file_server.py` – Helyi HTTP szerver
A PDF-ek és popup HTML-ek megjelenítéséhez szükséges. Streamlit nem tud közvetlenül helyi fájlokat megjeleníteni iFrame-ben, ezért egy `http.server.HTTPServer` fut háttérben (alapból 8502-es porton).

---

## 3. Adatbázis séma

### `variants` tábla

| Oszlop | Típus | Leírás |
|---|---|---|
| `id` | INTEGER PK | Belső azonosító |
| `name` | TEXT | Termék neve |
| `permit_number` | TEXT | Engedélyszám |
| `permit_type` | TEXT | Típus (alapengedély, párhuzamos, stb.) |
| `permit_validity` | TEXT | Érvényesség dátuma |
| `active_substance` | TEXT | Hatóanyag(ok) |
| `product_type` | TEXT | Termék típusa |
| `purpose` | TEXT | Felhasználás célja |
| `status` | TEXT | Lásd státuszok |
| `variant_key` | TEXT UNIQUE | Egyedi kulcs (engedélyszám + típus + érvényesség) |
| `item_dir` | TEXT | Könyvtár elérési útja |
| `popup_hash` | TEXT | Popup tartalom hash (duplikátum detektáláshoz) |
| `duplicate_of_variant_id` | INTEGER | Ha duplikátum: az eredeti variáns ID-ja |
| `error_count` | INTEGER | Hibás kísérletek száma |
| `last_error` | TEXT | Utolsó hiba szövege |
| `run_id` | INTEGER | Utolsó futás ID-ja |

### `documents` tábla

| Oszlop | Típus | Leírás |
|---|---|---|
| `id` | INTEGER PK | Belső azonosító |
| `variant_id` | INTEGER FK | Kapcsolódó variáns |
| `document_name` | TEXT | Fájlnév |
| `document_url` | TEXT | Letöltési URL |
| `local_path` | TEXT | Helyi fájl elérési útja |
| `status` | TEXT | Lásd státuszok |
| `error_count` | INTEGER | Hibás kísérletek száma |
| `last_error` | TEXT | Utolsó hiba szövege |

### `runs` tábla

Futás naplók: mód, státusz, időpontok, összesített számok.

---

## 4. Státuszok és életciklus

### Variáns státuszok

```
pending ──── (popup_scraper sikeresen fut) ──────────────► done
    │                                                         
    │── (popup_scraper hibát dob) ──────────────────────► failed
    │                                                         │
    │                                             (retry) ◄──┘
    │                                                         
    │── (popup azonos hash-t talál) ────────────► done_duplicate
    │                                                         
    └── (felhasználó "figyelmen kívül hagy") ──► ignored
```

### Dokumentum státuszok

```
pending / retry_pending ──► (letöltés OK) ──► done
                        ──► (letöltés hiba) ──► failed
                        ──► (felhasználó) ──► ignored
```

---

## 5. Pipeline módok

| Mód | Mit dolgoz fel |
|---|---|
| `full_sync` | List scraper + pending + failed variánsok + pending + failed PDF-ek |
| `resume` | CSAK pending variánsok és pending PDF-ek (failed-et kihagyja) |
| `retry` | CSAK failed variánsok és failed PDF-ek (pending-et kihagyja) |

> [!NOTE]
> Mindhárom módban az `ignored` státuszú elemeket kihagyja.

---

## 6. Streamlit UI felépítése

### Routing (`streamlit_app/app.py`)

Az alkalmazás `st.session_state["current_page"]` alapján vált oldalt:
- `"search"` → `search.py`
- `"detail"` → `detail.py`
- `"maintenance"` → `maintenance.py`

### Auto-refresh (karbantartás oldalon)

Pipeline futás közben `time.sleep(3) + st.rerun()` biztosítja az automatikus frissítést.

### File server

A `streamlit_app/file_server.py` egy háttérszálon futó HTTP szerver.  
Alapból 8502-es porton fut, a portot a `PLANTAPP_FILE_SERVER_PORT` env változó felülírhatja.

---

## 7. Fejlesztői környezet

### Virtuális környezet setup (ajánlott)

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
playwright install chromium
```

### Futtatás fejlesztői módban

```bash
python -m streamlit run browser.py
```

### Git ág struktúra

- `dev` – aktív fejlesztési ág (ide dolgozunk)
- `main` – stabil kiadások

> [!IMPORTANT]
> Mindig a `dev` ágon dolgozz! A `main`-re csak egyértelmű utasítással kerül változás.

### .gitignore

A következők nincsenek verziókövetés alatt:
- `Nebih_offline_Tukor/` – letöltött adatok
- `__pycache__/`, `.venv/`
- `*.sqlite`
- `plantapp_port.cfg` – helyi port beállítás

---

## 8. Ismert korlátok

| Korlát | Leírás |
|---|---|
| NÉBIH ASP.NET | A lapozás PostBack alapú, ezért csak Playwright-tal automatizálható (requests nem elég) |
| Playwright timeout | Ha a NÉBIH szerver lassú, a scraper be tud ragadni – globális timeout szükséges |
| Egyszálú pipeline | A pipeline egyetlen szálban fut, parallelizáció nem implementált |
| Helyi only | A file_server és Streamlit csak localhost-on érhető el |
| Windows only | A .bat indítók és path-kezelés Windows-specifikus |

---

## 9. Változásnapló

### 2026-06
- `ignored` státusz implementálva (variánsok és dokumentumok)
- Hibás elemek kezelése dialog (maintenance.py)
- Auto-refresh javítva: `st.rerun()` natív megközelítés
- Retry gomb: nem kér megerősítést (az elemek száma ismert)
- Törzskönyv popup: BeautifulSoup-alapú HTML kinyerés, alkalmazáson belüli dialog
- PlantApp_Indito.bat: port-választás és mentés
- install.bat: teljes telepítő script
- Dokumentáció: README, user_guide, developer_guide
