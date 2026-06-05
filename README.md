# 🌿 PlantApp – NÉBIH Offline Növényvédőszer Böngésző

Offline, helyi alkalmazás a [NÉBIH Engedélykeresőjének](https://novenyvedoszer.nebih.gov.hu/Engedelykereso/Engedelykereso.aspx) tartalmának letükrözésére és böngészésére.  
A Streamlit alapú webes felület lehetővé teszi a növényvédő szerek keresését, részleteik megtekintését (Törzskönyv) és az engedélyokiratok (PDF) offline olvasását.

---

## ⚡ Gyors indítás

### 1. Telepítés (csak egyszer szükséges)
```
install.bat
```
Ellenőrzi a Python-t, telepíti a csomagokat és a Playwright böngészőt.

### 2. Indítás
```
PlantApp_Indito.bat
```
Elindítja a szervert és megnyitja a böngészőt. Asztalra is ki lehet tenni parancsikonként.

> [!IMPORTANT]
> **Első indításkor:** Az adatbázis üres. A Karbantartás oldalon el kell indítani a **Teljes tükrözést**.  
> Ez az első letükrözés **4–8 óra** is lehet – ajánlott éjszakára hagyni futni.

---

## 📋 Funkciók

| Funkció | Leírás |
|---|---|
| 🔍 Keresés | Szűrés névre, hatóanyagra, típusra, felhasználási célra |
| 📄 Részletes nézet | Engedélyokirat adatok, PDF-ek listája |
| 🌿 Törzskönyv | Popup HTML megjelenítés az alkalmazáson belül |
| 📑 PDF viewer | Offline PDF megtekintés, több PDF összefűzve |
| 🛠️ Karbantartás | Pipeline vezérlés, napló, hibás elemek kezelése |
| ♊ Duplikátum szűrés | Azonos tartalmú variánsok elrejtése |

---

## 🖥️ Rendszerkövetelmények

- **Windows 10/11** (64-bit)
- **Python 3.9 vagy újabb** – [python.org](https://www.python.org/downloads/)
- Internetkapcsolat a telepítéshez és az adatok letükrözéséhez
- ~5–15 GB szabad lemezterület (az összes PDF-hez)

---

## 📁 Projekt struktúra

```
PlantApp/
├── install.bat              # Egyszeri telepítő
├── PlantApp_Indito.bat      # Napi indító (asztalra tehető)
├── browser.py               # Streamlit belépési pont
├── requirements.txt         # Python csomagok
├── .streamlit/config.toml   # Streamlit beállítások
│
├── app/                     # Scraper és pipeline logika
│   ├── pipeline.py          # Orchestrator (full_sync / resume / retry)
│   ├── list_scraper.py      # NÉBIH listaoldalak letöltése
│   ├── popup_scraper.py     # Törzskönyv popup HTML mentése
│   ├── pdf_downloader.py    # PDF letöltő
│   └── database.py          # SQLite adatbázis-kezelő
│
├── streamlit_app/           # Streamlit UI modulok
│   ├── app.py               # Fő app és routing
│   ├── db_reader.py         # Read-only lekérdezések az UI-hoz
│   ├── pipeline_runner.py   # Pipeline háttérszálon
│   ├── file_server.py       # Helyi HTTP szerver PDF/HTML-hez
│   └── pages/
│       ├── search.py        # Keresési oldal
│       ├── detail.py        # Részletes nézet
│       └── maintenance.py   # Karbantartás oldal
│
└── Nebih_offline_Tukor/     # Adatok (nem verziókövetett)
    ├── data/
    │   └── nebih_mirror.sqlite
    └── items/               # Letöltött fájlok (popup HTML, PDF)
```

---

## 📚 Dokumentáció

- [Felhasználói kézikönyv](docs/user_guide.md)
- [Fejlesztői dokumentáció](docs/developer_guide.md)

---

## ⚠️ Megjegyzések

- A letükrözött adatok a **NÉBIH nyilvánosan elérhető** engedélykeresőjéből származnak
- Az adatok frissítéséhez internetkapcsolat szükséges
- A rendszer kizárólag helyi (localhost) használatra készült
- A NÉBIH oldala ASP.NET WebForms technológiára épül, ezért a scraping Playwright (Chromium) segítségével történik
