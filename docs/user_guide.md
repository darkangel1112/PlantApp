# PlantApp – felhasználói kézikönyv

## 1. Telepítés és indítás

**Előfeltételek:** Windows 10/11, Python 3.9 vagy újabb, valamint internetkapcsolat az egyszeri telepítéshez és az adatfrissítéshez.

1. Másold a teljes projektmappát a gépre.
2. Futtasd az `install.bat` fájlt. A csomagok és a Chromium a projekt `.venv` mappájába kerülnek.
3. Indítsd el a `start_plantapp.bat` fájlt. A szerver rejtetten, háttérben fut, és csak az indítás sikeres ellenőrzése után nyitja meg a böngészőt.
4. A szerver leállításához futtasd a `stop_plantapp.bat` fájlt. Az indítási és hibaüzenetek a `logs/` mappában is megtalálhatók.

Alapértelmezett cím: `http://127.0.0.1:8501`. Ha ez a port foglalt, a `PLANTAPP_PORT` környezeti változóval másik, 1024–65535 közötti port adható meg.

## 2. Tükörmappa és offline használat

Alapértelmezett adatkönyvtár: `%USERPROFILE%\NÉBIH_Offline_Tükör`. A `NEBIH_TARGET_DIR` környezeti változó felülírhatja. A bal oldali **Tükör mappa** mezőben válaszd ki a megfelelő mappát, majd alkalmazd az útvonalat.

Ha a helyi adatbázisban már szerepelnek a termékek, a keresés, a lementett popup-adatlapok és PDF-ek internet nélkül is megnyithatók. A NÉBIH-lista vagy a fájlok frissítéséhez internet kell. Első használatkor üres adatbázisnál végezz teljes tükrözést.

## 3. Keresés

A **Keresés** oldalon a szűrők részleges név-, engedélyszám- és hatóanyag-egyezést, valamint terméktípus-, rendeltetés-, drónos kijuttatás- és popup-letöltési státuszt kínálnak. A duplikátumok külön elrejthetők vagy önállóan megjeleníthetők. Az eredménylista 50 soronként lapozható; egy sor kijelölése megnyitja a részletes adatlapot.

A táblázat oszlopai: szer neve, hatóanyag, típus, rendeltetés, érvényesség, AKG, AÖP 1 méhveszély, AÖP 4 forgatás nélkül, AÖP 5 biológiai ágens, öko, drónos kijuttatás, engedélyszám, letöltési státusz és PDF-állapot.

Az állapotjelzések: `Igen`, `Nem`, `Lejárt`; `—` jelöli a hiányzó vagy a régi adatbázisban még nem rögzített értéket. A NÉBIH-lista állapotjelzése nem helyettesíti az engedély teljes szövegének ellenőrzését.

## 4. Részletek, popup és PDF

A részletes oldal mutatja az engedélyadatokat és a letöltött dokumentumok számlálóit. A **Törzskönyv megnyitása** gomb a mentett popup HTML-ből állítja elő az adatlap nézetét. A PDF-választó a variánshoz mentett fájlokat nyitja meg; ha telepítve van a `pikepdf`, az összefűzött nézet is választható.

Ha a popup vagy valamelyik PDF még nincs letöltve, indíts folytatást a Karbantartás oldalon. A letöltés sikertelenségét az adott rekord `failed` státusza és a futásnapló mutatja.

## 5. Karbantartás és frissítés

- **Teljes tükrözés:** újra lekéri a NÉBIH-terméklistát és annak listaoszlopait, majd feldolgozza a függő popup HTML-eket és dokumentum-PDF-eket. Az üres lista automatikusan lapoz az utolsó találatig. Több órát is tarthat.
- **Folytatás:** a függőben lévő popupokat és PDF-eket dolgozza fel; a listát nem tölti le újra.
- **Hibás elemek újrapróbálása:** megkísérli ismét letölteni a hibás rekordokat.
- **Leállítás:** megszakítási kérést küld a pipeline-nak. A már sikeresen mentett eredmények megmaradnak, a folytatás később indítható.
- **Tesztlimitek:** a listaoldalak, popupok és PDF-ek külön korlátozhatók. A `0` érték korlátlan futást jelent.

A frissítés közben a bal oldali jelző és a Karbantartás oldali napló mutatja a futást. Ne állítsd le a számítógépet, és ne töröld a tükörmappát, amíg letöltés fut.

**Fontos:** a már `done` állapotú popupokat és PDF-eket a teljes tükrözés nem tölti le ismét; a teljes frissítés a lista mezőit frissíti, az új vagy függő anyagokat dolgozza fel. A hibás rekordokhoz használd az újrapróbálást.

## 6. Státuszok és hibás elemek

- `pending`, `retry_pending`: feldolgozásra vár.
- `in_progress`: éppen letöltés alatt áll.
- `done`: sikeresen letöltve.
- `failed`: a letöltés vagy ellenőrzés hibára futott.
- `ignored`: kézi kihagyás; a pipeline nem próbálja újra.

A **Hibás elemek kezelése** ablakban a hibás popupok és PDF-ek kihagyásra jelölhetők. Ha a NÉBIH később ismét elérhetővé tesz egy dokumentumot, használd a hibás elemek újrapróbálását.

## 7. Hibaelhárítás

| Tünet | Teendő |
|---|---|
| Adatbázis nem elérhető | Ellenőrizd a bal oldali tükörmappa-útvonalat; üres adatbázisnál futtass teljes tükrözést. |
| Nem indul a szerver | Futtasd újra az `install.bat` fájlt, majd nézd meg a `logs/` mappa legfrissebb naplóját. |
| Foglalt a 8501-es port | Állíts be másik `PLANTAPP_PORT` értéket, vagy állítsd le a korábbi PlantApp-példányt. |
| Nincs találat / a listaolvasás hibázik | Ellenőrizd az internetet és a Karbantartás naplóját. Ha a NÉBIH felülete változott, a scraper frissítése lehet szükséges. |
| PDF nem jelenik meg | Ellenőrizd a PDF státuszát; hibás állapot esetén indíts újrapróbálást. |
| A drón vagy más új oszlop üres | Régebbi adatbázisnál indíts teljes tükrözést; a már letöltött adatok visszamenőleg nem tartalmaznak új mezőket. |

## 8. Adatmegőrzés

A futás dátummal ellátott lista-pillanatképet ment `CSV` és `XLSX` formátumban. A helyi adatbázisból a NÉBIH-ről eltűnt termékek nem törlődnek automatikusan, ezért a régi soroknál is ellenőrizd az érvényességet. Biztonsági mentéshez állítsd le az alkalmazást, majd másold el a teljes tükörmappát.
