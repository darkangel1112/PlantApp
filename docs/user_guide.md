# 📖 Felhasználói kézikönyv – PlantApp

## Tartalomjegyzék
1. [Telepítés](#1-telepítés)
2. [Első indítás és adatbázis feltöltés](#2-első-indítás)
3. [Keresés és szűrés](#3-keresés-és-szűrés)
4. [Termék részletek](#4-termék-részletek)
5. [Törzskönyv megtekintése](#5-törzskönyv-megtekintése)
6. [PDF megjelenítő](#6-pdf-megjelenítő)
7. [Karbantartás oldal](#7-karbantartás-oldal)
8. [Hibás elemek kezelése](#8-hibás-elemek-kezelése)
9. [Gyakori kérdések](#9-gyakori-kérdések)

---

## 1. Telepítés

### Előfeltételek
- Windows 10 vagy 11 (64-bit)
- [Python 3.9 vagy újabb](https://www.python.org/downloads/) – **telepítéskor pipáld be az "Add Python to PATH" lehetőséget!**
- Internetkapcsolat

### Lépések

**1.** Töltsd le / másold a PlantApp mappát a kívánt helyre.

**2.** Futtasd az `install.bat` fájlt (dupla kattintás):
- Ellenőrzi a Python telepítést
- Telepíti a szükséges Python csomagokat
- Telepíti a Playwright Chromium böngészőt (a NÉBIH scraping-hez)

**3.** A telepítő végén megjelenik egy figyelmeztetés az első adatbázis-letükrözésről – olvasd el!

---

## 2. Első indítás

### Az alkalmazás elindítása

Kattints duplán a **`PlantApp_Indito.bat`** fájlra (asztalra is elhelyezheted parancsikonként).

Az alkalmazás megnyílik a böngészőben: `http://localhost:8501`

### ⚠️ Fontos: Az adatbázis első feltöltése

**Első indításkor az adatbázis üres.** Mielőtt keresnél, le kell tükrözni a NÉBIH adatait.

> [!CAUTION]
> **Az első teljes letükrözés 4–8 óra is lehet!**  
> Ajánlott éjszakára hagyni futni, miközben a számítógép bekapcsolva marad.

**Lépések az első feltöltéshez:**
1. Nyisd meg a **Karbantartás** menüpontot (bal oldali sávban)
2. Kattints a **🔄 Frissítés / Teljes tükrözés** gombra
3. Erősítsd meg a megerősítő dialógban
4. Hagyd futni – a Pipeline napló mutatja az előrehaladást

---

## 3. Keresés és szűrés

A **Keresés** oldalon (bal oldali menü) szűrhetsz:

| Szűrő | Leírás |
|---|---|
| Szer neve | Részleges egyezés (pl. "solo" megtalálja a "480-Solo"-t) |
| Engedélyszám | Részleges egyezés |
| Hatóanyag | Részleges egyezés |
| Termék típusa | Legördülő lista |
| Felhasználás célja | Legördülő lista |
| Popup státusz | pending / done / failed / ignored |
| Duplikátok elrejtése | Azonos tartalmú variánsokat elrejti |
| Csak duplikátok | Csak a duplikátumokat mutatja |

### Eredmény lista

Az eredmény egy táblázatban jelenik meg, oldalanként 50 sorral.  
A **Státusz** oszlop mutatja hogy a Törzskönyv popup letöltve-e:
- ✅ `done` – letöltve, megtekinthető
- ⏳ `pending` – még nem töltötte le
- ❌ `failed` – hiba lépett fel
- 🚫 `ignored` – figyelmen kívül hagyva

### Termék megnyitása

Kattints bármelyik sorra a táblázatban – megnyílik a részletes nézet.

---

## 4. Termék részletek

A részletes nézet két hasábra osztott:

**Bal hasáb:**
- Engedélyokirat adatok (szám, típus, érvényesség, tulajdonos stb.)
- Kapcsolódó dokumentumok listája (PDF-ek) státusszal
- **Törzskönyv megnyitása** gomb (ha elérhető)

**Jobb hasáb:**
- PDF megjelenítő

### Variáns váltás

Ha egy terméknek több variánsa van (pl. különböző hatóanyag-tartalmak), a jobb felső sarokban található legördülőből válthatsz köztük.

---

## 5. Törzskönyv megtekintése

A **🌿 Törzskönyv megnyitása** gombra kattintva az alkalmazáson belül, felugró ablakban jelenik meg a NÉBIH Törzskönyv adatlap:

- Engedély adatok
- Hatóanyag összetétel
- Kultúrák és kártevők
- Várakozási idők
- Forgalmazási kategória

> [!NOTE]
> A Törzskönyv csak akkor érhető el, ha az adatbázisban a popup státusza `done`.  
> Ha `pending`, a Karbantartás oldalon futtatott pipeline tölti le.

---

## 6. PDF megjelenítő

A jobb hasábban a PDF fájlok megjeleníthetők:

- **Egyedi PDF**: a legördülőből válaszd ki
- **Összefűzött nézet**: minden PDF egymás után (ha pikepdf telepítve van)

---

## 7. Karbantartás oldal

A **Karbantartás** menüpont tartalmazza az adatbázis-kezelő eszközöket.

### Adatbázis állapot

A számlálók mutatják az adatbázis aktuális állapotát:
- Variánsok száma / letöltött popup-ok
- PDF-ek száma / letöltöttek

### Pipeline vezérlés

| Gomb | Mit csinál |
|---|---|
| 🔄 Frissítés / Teljes tükrözés | Végigmegy az összes NÉBIH oldalon, letölti az újakat |
| ▶ Folytatás (Resume) | Csak a hiányzó popup-okat és PDF-eket tölti le |
| 🔁 Hibás elemek újrapróbálása | A korábban hibás elemeket próbálja újra |

> [!TIP]
> Ha az adatbázis már feltöltött, a **Folytatás** sokkal gyorsabb mint a teljes frissítés.

### Futási beállítások (tesztlimitek)

Az expander megnyitásával limitálhatod a futást (fejlesztési/tesztelési célra):
- **0 = korlátlan** (éles futásnál mindig 0 legyen)

### Pipeline napló

Futás közben automatikusan frissül (3 másodpercenként). Mutatja:
- Az éppen feldolgozott elemet
- Hibákat
- Befejezési összesítőt

---

## 8. Hibás elemek kezelése

Az **⚠️ Hibás elemek kezelése** gomb akkor aktív, ha van legalább 1 hibás popup vagy PDF.

A megnyíló dialógban:
1. Látod a hibás elemeket hiba típussal (pl. "🚫 Nincs benne a NÉBIH-ben" / "📄 PDF nem elérhető a szerveren")
2. Pipáld be azokat amiket figyelmen kívül akarsz hagyni
3. Kattints a **🚫 Kijelöltek figyelmen kívül hagyása** gombra

Az `ignored` státuszú elemeket a pipeline nem próbálja újra letölteni.

> [!NOTE]
> Az ignored elemeket bármikor visszaállíthatod `failed`-re ha szükséges (fejlesztői funkció, adatbázisból közvetlenül).

---

## 9. Gyakori kérdések

**K: Lassú az indítás – miért?**  
V: A Playwright Chromium böngésző indítása az első kérésnél 10-30 másodpercet vesz igénybe. Ez normális.

**K: A pipeline "fut" de nem csinál semmit 10+ perce.**  
V: Valószínűleg a Playwright beragadt egy NÉBIH oldalbetöltésnél. Kattints a **Leállítás** gombra, majd próbáld újra a **Folytatás**sal.

**K: A PDF nem töltődik be.**  
V: Ellenőrizd hogy a PDF státusza `done` az adatbázisban. Ha `failed`, a NÉBIH szerver lehet hogy már nem szolgálja ki azt a fájlt.

**K: Mi a különbség a "Teljes tükrözés" és a "Folytatás" között?**  
V: A Teljes tükrözés végigmegy az összes NÉBIH oldalon (lassú, órákat vesz igénybe). A Folytatás csak a hiányzó/hibás elemeket dolgozza fel (gyors, percek).

**K: Az alkalmazás csak egy gépen fut?**  
V: Igen, kizárólag localhost használatra tervezett. Más gépről nem érhető el.
