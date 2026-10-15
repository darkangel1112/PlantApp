# PlantApp – fejlesztői dokumentáció

## Cél és architektúra

A program Windows alatt futó, helyi Streamlit-felület. A letöltési réteg Playwrighttal kezeli a NÉBIH ASP.NET WebForms keresőt, a metadata és státusz mezők a SQLite-adatbázisba kerülnek, a HTML/PDF tartalom pedig változatonkénti fájlokba. A böngészőfelület a helyi DB-t és fájlokat használja; csak a pipeline hívja a külső NÉBIH szolgáltatást.

```text
NÉBIH kereső → app/list_scraper.py → SQLite + lista snapshot
             → app/popup_scraper.py → popup.html + dokumentumrekordok
             → app/pdf_downloader.py → helyi PDF-ek
                                   ↓
                         streamlit_app/ (offline UI)
```

## Könyvtárak és felelősségek

| Útvonal | Szerep |
|---|---|
| `browser.py` | Streamlit alkalmazás belépési pontja; kerüli az `app` csomagnév-ütközést. |
| `app/config.py` | NÉBIH URL, alapértelmezett tükörkönyvtár, timeoutok és letöltési szünetek. |
| `app/list_scraper.py` | Keresési lista, WebForms-lapozás, státuszikonok, CSV/XLSX snapshot. |
| `app/popup_scraper.py` | Termék találati sorának azonosítása, adatlap HTML és dokumentumhivatkozások kinyerése. |
| `app/pdf_downloader.py` | Hivatkozott dokumentumok letöltése és PDF-ellenőrzése. |
| `app/database.py` | SQLite-séma, migrációk és futás-/termék-/dokumentum rekordok. |
| `app/pipeline.py` | Lista → popup → PDF lépések koordinálása, folytatás és újrapróbálás. |
| `streamlit_app/app.py` | Navigáció, helyi adatkönyvtár felismerése, offline stílus és oldalak útválasztása. |
| `streamlit_app/db_reader.py` | Csak olvasható UI-lekérdezések; a frissen hozzáadott listamezők régi DB esetén is biztonságosan hiányozhatnak. |
| `streamlit_app/pipeline_runner.py` | Pipeline indítása Streamlittől független háttérszálon, állapot és naplósorok átadása. |
| `streamlit_app/pages/` | Keresés, részletes nézet, karbantartás és felhasználói súgó. |
| `start_plantapp.ps1`, `stop_plantapp.ps1` | Háttérszerver indítása/ellenőrzése és biztonságos leállítása; a `.bat` fájlok ezeket hívják. |

## NÉBIH listaolvasás és felületkompatibilitás

Az aktuális találati rács az `ContentPlaceHolder1_NovszerGridView` azonosítót használja. A sor műveleti linkje a `Select$...` postback; a megjelenített felirat lehet `Adatok` vagy `Kiválaszt`, ezért a parser nem a feliratot, hanem a postbacket keresi.

A scraper a táblázat fejlécéből normalizálja és társítja a mezőket, ismeretlen/hiányzó fejlécnél pedig ismert oszlopsorrendi fallbacket használ. A dátumhoz és jelölőikonokhoz `Igen`, `Nem` vagy `Lejárt` értéket képez. Az újabb `Drón` oszlopot is tárolja. Az adatlap-popup kiválasztásakor a program a teljes listamezők és az azonos rekordok forrásbeli előfordulási sorrendje alapján keresi meg a megfelelő sort. A listarekord stabil azonosítója a külön tárolt `list_variant_key`: a normalizált listaadatokat és azok előfordulási sorszámát használja, ezért az oldal- vagy sorlapozás változása nem okoz duplikált bejegyzéseket. A popupfeldolgozás közben a `variant_key` engedélyszámra vált, ezért a két célú kulcsot külön kell tartani.

Az üres feltételekkel indított keresést a lista scraper név szerint rendezi, majd `Page$N` WebForms postbackkel folytatja. A letöltés az első üres oldalnál áll meg; 2000 oldalas védelmi korlát, ismétlődő lap felismerése és üres/hibás válasznál fail-fast hiba akadályozza meg a hamis sikerjelzést. A lista-pillanatkép `data/snapshots/<időbélyeg>/list.csv` és `list.xlsx` fájlba kerül.

**Felületi ellenőrzés (2026-10-15):** az új NÉBIH oldalon a rács és az `Adatok` művelet továbbra is megőrizte a `Select$...` postbacket; megjelent a drónos kijuttatás oszlop. A felület azonban külső szolgáltatás, ezért a működést minden jelentős NÉBIH-változás után élő próbával kell ellenőrizni.

## SQLite és fájlrendszer

Alapértelmezett gyökér: `%USERPROFILE%\NÉBIH_Offline_Tükör`; `NEBIH_TARGET_DIR` környezeti változóval módosítható. Az alkalmazás meglévő adatbázist a beállított és ismert projektmappákban keres. A kereső/részletező lekérdezései csak olvashatók; a karbantartás műveletei és a pipeline módosíthatják az adatbázist. A pipeline `DatabaseManager` inicializálásakor futó migrációk új, opcionális oszlopokat adnak hozzá.

Fontos táblák:

- `runs`: futásmód, dátumok, lista/popup/PDF számlálók és eredmény.
- `variants`: forráslista mezői, AKG/AÖP/öko/drón állapotok, NÉBIH postback-azonosítók, engedélyadatok, popup állapot, hibák és duplikáció.
- `documents`: PDF-hivatkozás, helyi fájl, hash, letöltési állapot és hibaadatok.
- `changes`: sémában fenntartott változásnapló.

A séma migrációja a `validity_status`, `akg`, `aop_1_bee_risk`, `aop_4_rotation`, `aop_5_biological_agent`, `organic`, `drone_application` és `list_variant_key` mezőket adja a régi adatbázisokhoz. A régi rekordok stabil listakulcsa a meglévő listamezőkből és forrásbeli sorrendjükből épül fel, így a következő listaolvasás nem duplikálja a már letöltött rekordokat. A UI a hiányzó státuszmezőket NULL-ként jeleníti meg; a teljes listafrissítés tölti fel az új értékeket. A helyi adatok a Gitből ki vannak zárva.

## Pipeline viselkedés

- `run_all`: friss lista, függő popupok, majd függő PDF-ek.
- `resume_interrupted`: függő popupok és PDF-ek folytatása lista-letöltés nélkül.
- `retry_failed`: a hibás popupok és PDF-ek újrapróbálása.

A listaolvasás kivételt dob, ha a forrás szerkezete nem értelmezhető vagy a lista nem lapozható tovább. A pipeline hibás futásra állítja a DB-bejegyzést, majd továbbdobja a kivételt, így a Streamlit runner állapota is `failed` lesz. A megszakítás felhasználói kérésként `cancelled`; a már mentett fájlokat nem törli.

## Indítás és beállítás

Az `install.bat` a `.venv` környezetbe telepíti a `requirements.txt` csomagjait és a Playwright Chromiumot. A `start_plantapp.bat` a szervert `127.0.0.1` címen indítja, a `/_stcore/health` végponttal ellenőrzi, majd megnyitja a böngészőt. Szervernaplók a `logs/` mappába kerülnek, PID azonosító a projektgyökérbe. A `stop_plantapp.bat` csak a projekt saját Streamlit folyamatát állítja le. Egyedi port: `PLANTAPP_PORT` környezeti változó.

Kézi fejlesztői indítás a projektgyökérből: `.venv\Scripts\python.exe -m streamlit run browser.py --server.address 127.0.0.1 --server.port 8501`.

## Ellenőrzések

A projektben nincs külön automatizált tesztcsomag. Fejlesztés után legalább az alábbiakat ellenőrizd:

1. `python -m compileall app streamlit_app browser.py` – szintaxisellenőrzés.
2. Lista parser próbája régi és új (Drón oszlopos) táblázatmintával; minden új mező és postback ellenőrzése.
3. Ideiglenes SQLite-adatbázisban új adatbázis és régi sémáról migráció próbája; variánsok upsertje és ismétlődő találatok sorrendje.
4. Élő NÉBIH-próba korlátozott oldalszámmal; ellenőrizd a CSV/XLSX snapshotot és a naplót. Teljes futást csak külön engedéllyel indíts, mert jelentős hálózati forgalmat és tárhelyet használ.
5. Launcher smoke test: health végpont, böngésző megnyitása, leállító fájl és logok.

## Ismert korlátok

- A NÉBIH HTML- és postback-szerkezete változhat; a fejléc-alapú feldolgozás csökkenti, de nem szünteti meg a törés kockázatát.
- A scraper 2000 oldalas fail-safe korlátja nem a NÉBIH által közölt oldalszám; elérésekor a naplót ellenőrizni kell.
- A listából eltűnt rekordokat a program nem törli, és az offline adat nem feltétlenül a legfrissebb hatósági állapot.
- A `pikepdf` opcionális; nélküle az egyedi PDF-ek továbbra is megnyithatók.
- A PDF-forráslinkek és a NÉBIH hivatkozásai az internet elérhetőségétől függenek; a már letöltött fájlok megnyitása nem.
