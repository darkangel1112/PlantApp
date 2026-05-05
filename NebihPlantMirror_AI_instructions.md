# NÉBIH Növényvédőszer Offline Tükör — fejlesztési instrukció kódoló AI asszisztensnek

## Kontextus

A projekt célja egy olyan egyszerű GUI-val rendelkező Python alkalmazás elkészítése, amely a NÉBIH növényvédőszer Engedélykereső oldaláról létrehoz egy strukturált, offline használható tükröt.

Kiinduló projektmappa Windows alatt:

`D:\GPT_Projekt\Növényvédőszerek\PlantApp`

WSL alatt:

`/mnt/d/GPT_Projekt/Növényvédőszerek/PlantApp`

Meglévő fontos fájlok:

- `list_downloader/scrape_full_1_69.py`
- `popup_dump/run.py`
- `PLAN.txt`
- `README.md`
- `popup_dump/README.md`

Fontos: a meglévő scripteket ne vakon másold egymás alá. Elemezd őket, és a működő részeket szervezd át karbantartható modulokba.

---

## Projektcél

Készíts egy egyszerű, GUI-val rendelkező Python alkalmazást, amely egyetlen folyamatban kezeli:

1. a teljes NÉBIH növényvédőszer-lista letöltését,
2. a találati sorokhoz tartozó popupok megnyitását és mentését,
3. az okirati PDF-ek letöltését,
4. a letöltött adatok strukturált célmappába rendezését,
5. a folyamat állapotának nyilvántartását,
6. a GUI-n történő előrehaladás-kijelzést,
7. megszakítás után a folytatható működést.

A cél nem egy egyszeri gyors script, hanem egy később is frissíthető, folytatható, hibákat kezelő offline adatbázis létrehozása.

---

## Javasolt alkalmazásnév

**NebihPlantMirror** vagy **NÉBIH Növényvédőszer Tükör**.

---

## Javasolt technológia

### Nyelv

Python 3.11 vagy újabb.

### Böngészőautomatizálás

Playwright.

Indoklás:

- a jelenlegi lista-letöltő és popup-letöltő is erre épül,
- ASP.NET-es NÉBIH oldalhoz alkalmas,
- popup kezeléshez és PDF generáláshoz is használható.

### GUI

Első verzióhoz egyszerű GUI kell. Javaslat: **Tkinter**.

Indoklás:

- egyszerű,
- kevés extra függőség,
- első verzióhoz elég,
- célmappa választásra, indításra, megszakításra, progress bar-ra és logablakra megfelelő.

Később, ha szebb felület kell, át lehet vinni PySide6-ra.

### Adattárolás

SQLite.

Indoklás:

- egyetlen fájl,
- offline használathoz ideális,
- jó státuszkezeléshez,
- folytatható futást lehet vele csinálni,
- később kereséshez is hasznos.

---

## Fő működési elv

Az alkalmazás ne csak letöltsön, hanem nyilvántartson.

Minden találati sor, popup és PDF kapjon státuszt:

- `pending`,
- `in_progress`,
- `done`,
- `failed`,
- `skipped`,
- `inactive` vagy `removed`.

Így ha a folyamat megszakad, újraindítás után folytatható legyen.

---

## Célmappa struktúra

A GUI-ban a felhasználó kiválaszt egy alap célmappát.

Példa:

`D:\NÉBIH_Offline_Tükör`

Ezen belül az alkalmazás hozzon létre strukturált mappákat:

```text
NÉBIH_Offline_Tükör/
  data/
    nebih_mirror.sqlite
    runs/
      run_YYYYMMDD_HHMMSS_summary.json
    snapshots/
      YYYYMMDD_HHMMSS/
        list.csv
        list.xlsx
  items/
    szer_slug/
      variant_slug/
        popup.html
        popup.pdf
        metadata.json
        pdf/
          okirat_1.pdf
          okirat_2.pdf
  logs/
    app.log
    errors.log
  exports/
    latest_list.xlsx
    failed_downloads.xlsx
```

### Fájlnév- és mappanévkezelés

A mappanevek és fájlnevek legyenek fájlrendszer-biztosak:

- ékezetek kezelése,
- tiltott karakterek eltávolítása,
- túl hosszú nevek rövidítése,
- ütközések kezelése,
- Windows-kompatibilitás.

Példa:

- szer neve: `Adengo`
- variáns kulcs: `6300_2009__forgalombahozatali__2026-05-31`

---

## Adatmodell

### Egy rekord jelentése

Egy rekord ne csak „szer” legyen, hanem **NÉBIH találati sor / variáns**.

Ugyanaz a készítménynév több sorban is szerepelhet, eltérő engedéllyel, érvényességgel vagy típussal.

### Stabil variáns-kulcs

A popupból elérhető mezők alapján a variáns kulcsa lehet:

- engedélyszám,
- engedély típusa,
- érvényesség,
- plusz ha kinyerhető: belső NÉBIH azonosító vagy postback azonosító.

Amíg nincs jobb belső ID, a javasolt kulcs:

**engedélyszám + engedély típusa + érvényesség**

De a listából származó kiválasztási/postback adatot is mentsd el, mert az később nagyon hasznos lehet.

---

## SQLite javasolt táblák

### `runs`

Futások nyilvántartása.

Javasolt mezők:

- `id`,
- `started_at`,
- `finished_at`,
- `mode`,
- `target_dir`,
- `status`,
- `total_list_pages`,
- `total_variants`,
- `processed_variants`,
- `total_documents`,
- `downloaded_documents`,
- `failed_documents`,
- `error_summary`.

### `variants`

A NÉBIH találati lista sorai.

Javasolt mezők:

- `id`,
- `run_id`,
- `source_page`,
- `source_row_index`,
- `name`,
- `active_substance`,
- `product_type`,
- `purpose`,
- `validity`,
- `list_postback_target`,
- `list_postback_argument`,
- `list_select_href`,
- `internal_nebih_id`, ha kinyerhető,
- `permit_number`,
- `permit_type`,
- `permit_validity`,
- `variant_key`,
- `item_dir`,
- `status`,
- `first_seen_at`,
- `last_seen_at`,
- `last_popup_download_at`,
- `popup_hash`,
- `error_count`,
- `last_error`.

### `documents`

PDF okiratok.

Javasolt mezők:

- `id`,
- `variant_id`,
- `document_url`,
- `document_name`,
- `local_path`,
- `mime_type`,
- `file_size`,
- `sha256`,
- `status`,
- `first_seen_at`,
- `downloaded_at`,
- `error_count`,
- `last_error`.

### `changes`

Változáskövetés későbbre.

Javasolt mezők:

- `id`,
- `variant_id`,
- `change_type`,
- `old_value`,
- `new_value`,
- `detected_at`.

Ez első verzióban lehet minimális, de az adatmodellben legyen helye.

---

## Működési pipeline

### 1. GUI indulás

A felhasználó lássa:

- célmappa választó,
- „Teljes letöltés/frissítés indítása” gomb,
- „Folytatás korábbi futásból” gomb,
- „Hibás PDF-ek újrapróbálása” gomb,
- „Megszakítás” gomb,
- progress bar,
- részletes státuszszöveg,
- logablak.

GUI-ban megjelenítendő információk:

- aktuális fázis,
- listaoldal, például `12 / 69`,
- feldolgozott variáns, például `350 / 3439`,
- letöltött PDF, például `840 / 2100`,
- hibák száma,
- aktuális szer neve,
- aktuális dokumentum neve.

---

### 2. Lista-letöltési fázis

Az alkalmazás nyissa meg a NÉBIH Engedélykeresőt:

`https://novenyvedoszer.nebih.gov.hu/Engedelykereso/kereso`

Feladat:

- üres kereséssel töltse le a teljes listát,
- járja végig az összes oldalt,
- mentse minden találati sor látható mezőit:
  - név,
  - hatóanyag,
  - típus,
  - rendeltetés,
  - érvényesség,
- plusz mentse a sorhoz tartozó kiválasztási információt:
  - `href`,
  - `__doPostBack` target,
  - argument,
  - sorindex,
  - oldalindex.

Ez kulcsfontosságú. A jelenlegi lista-letöltő csak a látható adatokat menti, de az integrált rendszerben a kiválasztási/postback adatot is menteni kell, hogy a popup pontosan ugyanabból a sorból nyíljon.

Kimenet:

- SQLite `variants` tábla,
- snapshot CSV,
- snapshot Excel.

---

### 3. Popup-feldolgozási fázis

A popup-feldolgozó ne csak név alapján keressen.

Elsődleges működés:

- a `variants` táblából vegye a következő `pending` variánst,
- a hozzá tartozó postback/select infó alapján nyissa meg pontosan annak a sornak a popupját.

Ha ez valamiért nem működik, fallback lehet:

- keresés név alapján,
- majd szűrés név + típus + érvényesség alapján.

De a név-alapú keresés csak tartalék legyen.

Popupból mentendő:

- popup HTML,
- popup PDF,
- engedélyszám,
- engedély típusa,
- popupban szereplő érvényesség,
- dokumentumlinkek,
- popup tartalom hash.

A popup mentése után frissítse a `variants` táblát.

---

### 4. PDF-letöltési fázis

A popupból kigyűjtött PDF-linkeket a `documents` táblába kell menteni.

Ezután a PDF-letöltő modul:

- vegye a pending dokumentumokat,
- töltse le őket,
- ellenőrizze:
  - HTTP státusz,
  - content-type,
  - minimális fájlméret,
  - PDF fejléc, ha lehetséges,
- számoljon SHA256 hash-t,
- mentse a fájlt a variáns `pdf/` mappájába,
- frissítse a `documents` táblát.

Ha hiba van:

- ne álljon le a teljes folyamat,
- növelje az `error_count` értéket,
- mentse a `last_error` mezőt,
- állítsa `failed` vagy `retry_pending` státuszba.

---

## GUI részletes elvárások

### Minimum GUI első verzióban

Legyen egy ablak ezekkel:

1. **Célmappa mező**
   - szöveges mező,
   - „Tallózás” gomb.

2. **Művelet választás**
   - Teljes letöltés/frissítés,
   - Folytatás megszakított futásból,
   - Csak hibás PDF-ek újrapróbálása.

3. **Indítás gomb**

4. **Megszakítás gomb**

5. **Folyamatjelző**
   - legalább egy progress bar,
   - mellette százalék vagy darabszám.

6. **Státuszszöveg**
   - például:
     - `Lista letöltése: 23/69 oldal`,
     - `Popup feldolgozás: 1240/3439`,
     - `PDF letöltés: 800/2100`,
     - `Aktuális szer: Adengo`.

7. **Logablak**
   - utolsó 100–300 esemény,
   - hibák kiemelve.

8. **Futás végi összefoglaló**
   - összes variáns,
   - sikeres popup,
   - sikertelen popup,
   - PDF-ek száma,
   - letöltött PDF,
   - sikertelen PDF,
   - célmappa helye.

---

## Fontos működési követelmények

### Folytathatóság

A program bármikor megszakadhat:

- hálózati hiba,
- NÉBIH timeout,
- gép újraindítás,
- kézi megszakítás.

Újraindítás után ne kezdjen mindent nulláról, hanem a SQLite státuszok alapján folytassa.

### Kíméletes letöltés

A NÉBIH oldalt nem szabad túl agresszíven terhelni.

Legyen:

- kis várakozás popupok között,
- kis várakozás PDF letöltések között,
- retry/backoff hiba esetén,
- konfigurálható lassítás.

Első verzióban legyen alapból kíméletes.

Később lehet GUI-ban választani:

- gyors,
- normál,
- kíméletes.

### Hibanaplózás

Minden hibát írjon:

- SQLite-ba,
- `logs/errors.log` fájlba,
- GUI logablakba.

Ne csak annyit írjon, hogy „hiba”, hanem:

- melyik szer,
- melyik variáns,
- melyik URL,
- milyen kivétel,
- hányadik próbálkozás.

### Ne álljon meg egy hibánál

Ha egy popup vagy PDF hibázik, a program menjen tovább a következő elemre.

A végén adjon hibajelentést.

---

## Javasolt modulstruktúra

```text
PlantApp/
  app/
    main.py
    gui.py
    config.py
    database.py
    models.py
    list_scraper.py
    popup_scraper.py
    pdf_downloader.py
    pipeline.py
    paths.py
    logging_setup.py
    utils.py
  tests/
    test_paths.py
    test_slugify.py
    test_database.py
    test_document_dedupe.py
  README.md
  requirements.txt
```

### Modulok szerepe

#### `main.py`

Az alkalmazás belépési pontja.

#### `gui.py`

Tkinter GUI:

- célmappa választás,
- indítás,
- megszakítás,
- progress update,
- log megjelenítés.

#### `pipeline.py`

A teljes folyamat vezérlése:

1. lista letöltése,
2. popupok feldolgozása,
3. PDF-ek letöltése,
4. riport generálása.

#### `list_scraper.py`

A NÉBIH listaoldalak feldolgozása.

Feladata:

- oldal megnyitása,
- keresés indítása,
- lapozás,
- sorok kinyerése,
- postback/select adatok mentése.

#### `popup_scraper.py`

Feladata:

- konkrét variáns popupjának megnyitása,
- popup HTML mentése,
- popup PDF generálása,
- engedélyadatok kinyerése,
- PDF linkek kigyűjtése.

#### `pdf_downloader.py`

Feladata:

- dokumentum URL-ek letöltése,
- fájlnév tisztítása,
- PDF validálás,
- hash számítás,
- státuszfrissítés.

#### `database.py`

SQLite kezelés.

Feladata:

- táblák létrehozása,
- rekordok beszúrása/frissítése,
- pending elemek lekérése,
- státuszok kezelése.

#### `paths.py`

Mappanév- és fájlnévképzés.

Feladata:

- slug készítés,
- tiltott karakterek kezelése,
- hosszkorlát,
- ütközések kezelése.

#### `logging_setup.py`

Fájl- és GUI-logolás.

---

## Első verziós funkcióhatár

### Első verzióban legyen benne

- GUI célmappa választással,
- lista letöltése,
- SQLite nyilvántartás,
- popup HTML mentés,
- popup PDF mentés,
- PDF okiratok letöltése,
- folyamatjelzés,
- megszakíthatóság,
- folytathatóság,
- hibalista export.

### Első verzióban még nem szükséges

- szép modern design,
- bonyolult keresőfelület,
- PDF-ekből dózis automatikus kinyerése,
- OCR,
- dokumentumverziók mély összehasonlítása,
- automatikus időzített frissítés.

Ezek későbbi körök.

---

## Elfogadási kritériumok

A fejlesztés akkor tekinthető késznek első körben, ha:

1. A program GUI-ból indítható.
2. Ki lehet választani egy célmappát.
3. A program létrehozza a szükséges mappastruktúrát.
4. A NÉBIH lista letöltődik és bekerül SQLite-ba.
5. A lista snapshotként CSV/Excel formában is mentődik.
6. Legalább egy kisebb tesztfutásban popupok mentődnek.
7. A popupokhoz tartozó PDF-ek letöltődnek.
8. A GUI közben mutatja az aktuális folyamatot.
9. Hiba esetén nem omlik össze az egész program.
10. Megszakítás után újraindítva tudja folytatni.
11. A végén összefoglaló riport készül.
12. A kód moduláris, nem egyetlen óriási fájl.
13. Nincs hardcoded `D:\...` útvonal.
14. Windows alatt is működik.
15. WSL környezetben is értelmezhetőek az útvonalak, ha ott futtatjuk.

---

## Kockázatok

### 1. NÉBIH oldal ASP.NET-es viselkedése

A NÉBIH oldal nem modern API, hanem ASP.NET WebForms jellegű oldal.

Figyelni kell:

- viewstate,
- postback,
- UpdatePanel,
- session állapot,
- lapozás,
- popup nyitás.

Ez a legnagyobb technikai kockázat.

### 2. Duplikált vagy hasonló szernevek

Ezért nem jó kizárólag `Név` alapján dolgozni.

A lista sorának kiválasztási azonosítóját is menteni kell.

### 3. Tömeges letöltés megszakadása

A 3000+ variáns és sok PDF miatt kötelező a checkpoint/resume.

### 4. PDF linkek változása

Lehet, hogy ugyanaz a dokumentum más URL-lel jelenik meg, vagy a link időfüggő.

Ezért nyilván kell tartani:

- dokumentum neve,
- URL,
- hash,
- méret,
- variáns kapcsolat.

---

## Fejlesztési sorrend

### 1. fázis — projektváz

- új modulstruktúra létrehozása,
- requirements,
- config,
- logging,
- célmappa struktúra,
- SQLite inicializálás.

### 2. fázis — lista-letöltő integrálása

- meglévő list_downloader logika átemelése modulba,
- hardcoded utak eltávolítása,
- listaoldalak feldolgozása,
- postback/select infó mentése,
- SQLite + CSV/Excel snapshot.

### 3. fázis — popup modul

- meglévő popup_dump logika átemelése modulba,
- elsődlegesen variáns/postback alapján működjön,
- fallbackként név alapján,
- popup HTML/PDF mentése,
- PDF-linkek mentése adatbázisba.

### 4. fázis — PDF-letöltő

- pending dokumentumok letöltése,
- validálás,
- hash,
- státusz,
- hibakezelés.

### 5. fázis — GUI

- célmappa választás,
- indítás,
- megszakítás,
- progress,
- log,
- végső összefoglaló.

### 6. fázis — tesztfutás kis mintán

Ne rögtön teljes NÉBIH futás legyen.

Először:

- 1–2 listaoldal,
- vagy 10–20 variáns,
- vagy konkrét pár szer.

Ha ez stabil, csak utána teljes futás.

### 7. fázis — teljes futás

Teljes lista + popup + PDF.

Majd:

- hibák újrapróbálása,
- végső riport,
- mappastruktúra ellenőrzése.

---

## Nagyon fontos fejlesztési utasítás

Ne úgy készüljön a program, hogy minden memóriában van.

A pipeline legyen folyamatosan perzisztens:

- listaoldal letöltése után mentés,
- variáns feldolgozása után mentés,
- PDF letöltése után mentés.

Így ha bárhol megszakad, nem veszítjük el az addigi munkát.

---

## Javasolt GUI működés első verzióra

A GUI lehet nagyon egyszerű:

```text
NÉBIH Növényvédőszer Offline Tükör

Célmappa: [ D:\NÉBIH_Offline_Tükör        ] [Tallózás]

Mód:
( ) Teljes frissítés
( ) Folytatás
( ) Hibás PDF-ek újrapróbálása

[Indítás] [Megszakítás]

Fázis: Popup feldolgozás
Listaoldal: 69 / 69
Variáns: 1240 / 3439
PDF: 812 / 2105
Hiba: 7

Aktuális elem:
Adengo / 6300/2009 / forgalombahozatali engedély

[===========              ] 42%

Log:
09:31 Lista letöltés elindult
09:32 1. oldal kész, 50 sor
09:33 2. oldal kész, 50 sor
...
```

Ez első verzióra elegendő.

---

## Stratégiai megjegyzés

Ne két külön scriptet toldozzunk össze, hanem legyen egy integrált alkalmazás.

A legfontosabb pont:

**A lista-letöltőnek variáns-szintű adatot kell adnia a popup-letöltőnek.**

Ha csak szerneveket adunk át, működhet, de hosszú távon pontatlanabb lesz.

Ezért a fejlesztés fő célja:

**a meglévő két script átalakítása egy közös, variáns-alapú pipeline-ná.**

Ez lesz a stabil alap ahhoz, hogy később a PDF-ekből dózisokat, kultúrákat, engedélyezett felhasználásokat és korlátozásokat lehessen kutatni.

---

## Kért munkamódszer

A fejlesztő AI ne kezdjen azonnal teljes, több ezer rekordos futtatásba.

Először készítsen:

1. moduláris alkalmazásvázat,
2. rövid mintafutási lehetőséget,
3. 5–20 variánsos tesztet,
4. teszt után ellenőrizhető kimenetet,
5. csak jóváhagyás után teljes futtatási módot.

A teljes futtatást külön jóváhagyás után kell indítani.

---

## Ellenőrzésre előkészítendő eredmény

A fejlesztő AI a munka végén adja át:

- az elkészült fájlok listáját,
- futtatási parancsot,
- telepítési parancsokat,
- rövid működési leírást,
- egy kis mintafutás eredményét,
- hibalistát, ha volt,
- és jelezze, hogy melyik mappában van a tesztkimenet.

Ezután Nova ellenőrzi a kódot, a mappastruktúrát és a tesztfutást, majd csak utána induljon teljes NÉBIH letöltés.
