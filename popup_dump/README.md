# NĂ‰BIH popup mentĂ©s + PDF letĂ¶ltĂ©s (ĂˇltalĂˇnos)

Ez a script a NĂ‰BIH NĂ¶vĂ©nyvĂ©dĹ‘szer EngedĂ©lykeresĹ‘ talĂˇlati tĂˇblĂˇjĂˇbĂłl megnyitja a kivĂˇlasztott kĂ©szĂ­tmĂ©ny(ek) felugrĂł (modal) ablakĂˇt, majd:
- elmenti a felugrĂł ablak tartalmĂˇt `popup.html` Ă©s `popup.pdf` fĂˇjlba
- letĂ¶lti az ablakban szereplĹ‘ Ă¶sszes PDF dokumentumot

## FuttatĂˇs

1) FĂĽggĹ‘sĂ©gek:
`python -m pip install --upgrade playwright requests`

2) Chromium telepĂ­tĂ©s Playwrighthoz:
`python -m playwright install chromium`

3) FuttatĂˇs:
`python D:\GPT_Projekt\NĂ¶vĂ©nyvĂ©dĹ‘szerek\NebihPopupDump\run.py --name "Fox" --name "Proman"`

## Kimenet

Kimenetek szerinti mappĂˇk:
- `D:\GPT_Projekt\NĂ¶vĂ©nyvĂ©dĹ‘szerek\NebihPopupDump\out\<SzerNĂ©v>\...`
- Ha egy nĂ©vhez tĂ¶bb talĂˇlat van, akkor: `...\<SzerNĂ©v>\<EngSzĂˇm__TĂ­pus__Ă‰rvĂ©nyessĂ©g>\...`


