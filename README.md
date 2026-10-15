# PlantApp – NÉBIH növényvédőszer-tükör

A PlantApp a NÉBIH növényvédőszer-engedélykeresőjének adatait tölti le helyi SQLite-adatbázisba és fájlokba, majd Streamlit felületen teszi kereshetővé. A már letöltött lista, adatlap-HTML és PDF internet nélkül is használható; frissítéskor internetkapcsolat kell.

## Gyors indítás

1. Windows 10/11 és Python 3.9+ szükséges. Első alkalommal futtasd az `install.bat` fájlt; ez a projekt saját `.venv` környezetébe telepíti a csomagokat és a Playwright Chromiumot.
2. Indítsd az alkalmazást a `start_plantapp.bat` fájllal. A Streamlit háttérben indul, majd megnyílik a böngésző a `http://127.0.0.1:8501` címen.
3. Állítsd le a szervert a `stop_plantapp.bat` fájllal. A naplók a `logs/` mappába kerülnek.

Üres adatbázisnál a **Karbantartás → Teljes tükrözés** tölti le az aktuális listát, majd feldolgozza a függő popup HTML-eket és dokumentum-PDF-eket. A teljes feldolgozás több órát is igénybe vehet.

## Funkciók

- Keresés név, engedélyszám, hatóanyag, típus és rendeltetés szerint.
- A NÉBIH listaoszlopainak megjelenítése: érvényesség, AKG, AÖP 1/4/5, öko és drónos kijuttatás.
- Helyi popup-adatlapok és PDF-ek megnyitása, opcionálisan PDF-ek összefűzése.
- Teljes frissítés, folytatás, hibás letöltések újrapróbálása és futásnapló.
- Beépített magyar súgó; a fő alkalmazásfelület nem tölt be külső betűkészletet.

## Adatok helye

Alapértelmezett tükörmappa: `%USERPROFILE%\NÉBIH_Offline_Tükör`. A `NEBIH_TARGET_DIR` környezeti változóval más hely adható meg; a bal oldali sávban a futás közbeni elérési út is módosítható. Az adatbázis és az állományok nincsenek a Gitben verziókövetve.

```text
<tükörmappa>/
├── data/nebih_mirror.sqlite
├── data/snapshots/<időbélyeg>/list.csv és list.xlsx
├── data/runs/                         # futásösszefoglalók
└── items/<szer>/<variáns>/
    ├── popup.html
    └── pdf/<letöltött dokumentumok>.pdf
```

## Projektfelépítés

```text
PlantApp/
├── app/                 # NÉBIH lista-, popup- és PDF-letöltés, adatbázis, pipeline
├── streamlit_app/       # offline kereső, részletek, karbantartás és súgó
├── docs/                # felhasználói és fejlesztői útmutató
├── browser.py           # Streamlit belépési pont
├── install.bat          # egyszeri telepítő
├── start_plantapp.bat   # háttérben indító és böngészőt nyitó fájl
└── stop_plantapp.bat    # helyi szerver leállítása
```

Részletek: [Felhasználói kézikönyv](docs/user_guide.md) · [Fejlesztői dokumentáció](docs/developer_guide.md).

## Korlátok

- A letöltő a NÉBIH ASP.NET WebForms felületének postback- és táblázatszerkezetére támaszkodik. Felületváltáskor a naplót és a találatszámot ellenőrizni kell.
- Az üres keresés automatikusan lapoz, amíg újabb terméksorok érkeznek; 2000 oldalnál védelmi korlát állítja le.
- A NÉBIH-ből eltűnt rekordok nem törlődnek automatikusan a helyi adatbázisból; az érvényességi státuszt és dátumot mindig ellenőrizd.
- Alapértelmezés szerint a szerver csak ezen a gépen, `127.0.0.1` címen érhető el.
