"""Felhasználói súgó az offline PlantApp használatához."""
import streamlit as st


def render():
    st.markdown("## ❔ PlantApp súgó")
    st.caption("Helyi adatbázisból és fájlokból működő NÉBIH-növényvédőszer tükör.")

    st.info(
        "A már letöltött lista, adatlapok és PDF-ek internet nélkül is böngészhetők. "
        "A Karbantartás oldalon indított adatfrissítéshez internetkapcsolat szükséges."
    )

    with st.expander("Indítás és adatbázis", expanded=True):
        st.markdown(
            "- Indítsd a programot a projektmappában lévő `start_plantapp.bat` fájllal.\n"
            "- Az alkalmazás a böngészőben a `http://127.0.0.1:8501` címen érhető el.\n"
            "- A tükör mappája a bal oldali sávban ellenőrizhető és átállítható.\n"
            "- Üres adatbázis esetén először a **Karbantartás → Teljes tükrözés** futtatása szükséges."
        )

    with st.expander("Keresés és listaoszlopok"):
        st.markdown(
            "A Keresés oldalon részleges név-, engedélyszám- és hatóanyag-keresés, "
            "valamint típus-, rendeltetés-, drónos kijuttatás- és letöltési státusz szerinti szűrés érhető el. "
            "Az eredmények lapozhatók; egy sor kijelölése megnyitja a részleteket."
        )
        st.markdown(
            "A táblázat a NÉBIH listájának adatait mutatja: szer neve, hatóanyag, típus, rendeltetés, "
            "érvényesség, AKG, AÖP 1 méhveszély, AÖP 4 forgatás nélkül, AÖP 5 biológiai ágens, "
            "ökológiai és drónos kijuttatási jelölés. A `—` olyan mezőt jelent, amely a helyi adatbázisban "
            "nem szerepel vagy a forrás nem adott hozzá értéket."
        )

    with st.expander("Részletek, adatlap és PDF-ek"):
        st.markdown(
            "A részletes nézet bal oldalán az engedélyadatok és dokumentumok státuszai láthatók. "
            "A **Törzskönyv megnyitása** a lementett popup HTML-t jeleníti meg; a jobb oldali PDF-választó "
            "a letöltött dokumentumokat helyben nyitja meg. Az összefűzött nézethez a `pikepdf` opcionális "
            "csomag szükséges."
        )

    with st.expander("Frissítés és futási módok"):
        st.markdown(
            "- **Teljes tükrözés:** újra lekéri a NÉBIH listáját, majd feldolgozza a hiányzó popupokat és PDF-eket.\n"
            "- **Folytatás:** a már rögzített, még függő popupokat és PDF-eket dolgozza fel.\n"
            "- **Hibás elemek újrapróbálása:** újrapróbálja a hibásként jelölt rekordokat.\n"
            "- A teljes lista oldalait a program a találatok végéig követi; védelmi korlátja 2000 oldal.\n"
            "- A letöltés megszakítható, majd később folytatható. Nagy adatállománynál a teljes futás több órát tarthat."
        )
        st.warning(
            "A NÉBIH felületének vagy hozzáférésének változása megszakíthatja a letöltést. "
            "Sikertelen listaolvasásnál a futás hibával áll le; ellenőrizd a Karbantartás oldali naplót."
        )
        st.caption(
            "A már sikeresen letöltött (`done`) popupokat és PDF-eket a teljes tükrözés nem tölti le ismét; "
            "a lista mezői viszont frissülnek."
        )

    with st.expander("Státuszok és hibaelhárítás"):
        st.markdown(
            "- `pending` / `retry_pending`: még feldolgozásra vár.\n"
            "- `done`: sikeresen lementett popup vagy PDF.\n"
            "- `failed`: letöltési vagy feldolgozási hiba történt.\n"
            "- `ignored`: a felhasználó kihagyásra jelölte.\n\n"
            "Ha nincs adatbázis, ellenőrizd a bal oldali tükörmappa-útvonalat. Ha a szerver nem indul, "
            "futtasd az `install.bat` fájlt, majd nézd meg a projekt `logs` mappáját. A szerver leállításához "
            "használd a `stop_plantapp.bat` fájlt."
        )
