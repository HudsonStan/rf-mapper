# RF-mapper

[Repozitář na GitHubu](https://github.com/HudsonStan/rf-mapper) · [Licence MIT](LICENSE) · [Knihovny třetích stran](THIRD_PARTY.md)

Specifikace aplikace verze 2.0.0 pro zpracování měření LTE‑M, NB‑IoT a WiFi. Editor běží lokálně na Windows. Pro každou lokalitu vytvoří interaktivní mapu HTML, protokol PDF a sadu CSV.

## Pro uživatele

Výchozím jazykem je angličtina. V horní liště vyberte **Čeština** nebo **English**.
Volba se uloží pro váš účet ve Windows. PDF a návod uvnitř datového exportu používají
jazyk editoru. V HTML mapě můžete jazyk přepínat samostatně. Formát CSV, hodnoty
v databázi, poznámky a uživatelské názvy zůstávají beze změny.

Na Windows 10/11 x64 rozbal celý **RF-mapper-2.0.0-windows-x64-offline.zip** a spusť **RF-mapper.exe**. Spouštěč zkontroluje Microsoft Visual C++ Redistributable v14 x64 (od verze 14.51). Pokud chybí, nabídne stažení a instalaci nebo výběr místního instalátoru z disku či USB. S nainstalovanými knihovnami funguje i první spuštění offline. Viz [pokyny k vydání](windows/RELEASE.md) a [licence](THIRD_PARTY.md).

Tlačítkem **Data opt-out…** vlevo dole uložíš do ZIP všechna data z databáze bez ohledu na výběr lokality a filtry. Archiv obsahuje i nepřiřazená měření, starší verze zdrojů uložené v databázi, podklady, patra, kalibrace, poznámky, štítky a nastavení. Původní vstupní soubory ze složky data se nepřibalují. Export nic nemaže. ZIP není šifrovaný a obsahuje i GPS, identifikátory a místní cesty.

Pro převod do jiné aplikace začni souborem `README.md` uvnitř ZIP. V `data/` najdeš tabulky JSON v UTF-8 a v `images/` obrázky. Soubor `manifest.json` obsahuje počty záznamů a verzi formátu, `schema.sql` popisuje klíče a vazby.

Sloupec **GPS souřadnice** zobrazuje šířku a délku z měření. U ručně umístěných bodů a spárovaných bodů WiFi se počítají z polohy na podkladu aktuálního patra. Pomlčka znamená, že chybí platná GPS nebo potřebná kalibrace.

Na kartě **V lokalitě** vyber jedno nebo více měření a stiskni v tabulce **Ctrl+V** nebo klikni na **Vložit GPS ze schránky**. Zkopíruj předem dvojici ve formátu 50.1234567N, 15.7654321E nebo 50.1234567, 15.7654321. Pokud souřadnice odpovídají existujícímu bodu na stejném patře, vybraná měření se k němu připojí. Jinak vznikne nový ruční bod. Číslo na značce udává počet měření, která prošla filtrem, a zobrazí se od dvou měření. Dříve překryté body můžeš spojit opětovným vložením souřadnic cílového bodu k přesouvaným měřením. Souřadnice musí ležet uvnitř kalibrovaného podkladu aktuálního patra. Tlačítkem **Použít GPS** se můžeš vrátit k původním souřadnicím měření, pokud jsou dostupné.

Na kartě **V lokalitě** vyber více řádků pomocí **Ctrl** nebo **Shift** a klikni na **Nastavit štítky…**. Zvol **uvnitř** nebo **venku** pro celý výběr. Výchozí volba **Beze změny** zachová prostředí každého měření. Zaškrtnuté doplňkové štítky se přidají a poznámky zůstanou zachovány. Stejný štítek se nepřidá dvakrát.

Tlačítkem **Odebrat štítky…** odebereš pouze doplňkové štítky z vybraných měření. Nabídka obsahuje jen štítky, které má alespoň jedno z vybraných měření. Ostatní štítky i poznámky zůstanou zachované.

Na kartě **V lokalitě** otevři nabídku **Všechny štítky**. Tabulka zobrazí měření s alespoň jedním ze zvolených štítků. Volbou **Zrušit filtr štítků** obnovíš seznam při zachování ostatních filtrů. Filtry na kartě **V lokalitě** platí pro tabulku i mapu. U společného bodu se do počtu a popisku zahrnou jen odpovídající měření. Při zapnutí **Jen bez polohy** zůstane mapa bez bodů. Filtry neovlivní exporty.

Kliknutím na řádek zvýrazníš bod oranžovým kroužkem. Pokud je mimo výřez, mapa se k němu posune při stejném přiblížení. Při výběru více řádků se zvýrazní všechny jejich umístěné body. Kliknutím na bod na kartě **V lokalitě** vybereš jeho viditelná měření a zachováš nastavené filtry.

Karty **Vstupy** a **V lokalitě** mají každá vlastní pořadí. Klikni na záhlaví **Datum a čas**. První kliknutí seřadí měření od nejstarších, druhé od nejnovějších a třetí obnoví původní pořadí. Při řazení podle času zůstávají měření bez platného data a času na konci.

Na obou kartách se sloupce **Datum a čas** a **GPS souřadnice** přizpůsobí nejširšímu údaji v seznamu. Při zúžení tabulky se mohou zkrátit názvy souborů a text ve sloupci **Poloha**. Celý údaj zobrazíš podržením kurzoru nad buňkou. Pokud se sloupce nevejdou ani tak, můžeš tabulku posunout vodorovně.

### Spuštění na Windows

V seznamu lokalit označuje zelená fajfka kalibrovaný hlavní podklad a oranžový vykřičník chybějící kalibraci. Při exportu HTML, PDF i CSV můžeš přejít ke kalibraci nebo pokračovat i bez ní. Nekalibrovaná mapa v HTML obsahuje upozornění a neumožňuje rozšíření heatmapy v metrech.

Spusť `dist/RF-mapper-2.0.0/RF-mapper.exe` z balíčku pro Windows. Při prvním spuštění editor načte podklady ze složky `data/lokality` a nabídne je jako lokality. Pokud je složka s daty jinde, vyber ji tlačítkem **Složka data…**. Nové podklady ze zvolené složky přidáš tlačítkem **Importovat podklady**. Svoje poznámky, přiřazení a kalibrace editor ukládá do `%LOCALAPPDATA%\MereniIoT\lokality.sqlite3`.

Podkladům zadej v dialogu **Kalibrace…** po třech referenčních bodech s GPS. Vyber řádek, klikni na bod v mapě a stiskni **Ctrl+V**. Dvojice jako `50.1234567N, 15.7654321E` se rozdělí do sloupců pro šířku a délku. Ruční umisťování funguje i bez kalibrace. Po přidání měření vyber jeden nebo více řádků v záložce **V lokalitě** a použij **Umístit do mapy**. Jednotlivé měření otevřeš dvojklikem nebo tlačítkem **Poznámka a štítky…**.

### Vstupy

V pravém panelu měření označuje modrý satelit stav **Má GPS** a šedý satelit s červeným přeškrtnutím stav **Bez GPS**. Text stavu se zobrazí po najetí na buňku.

| Složka | Obsah |
| --- | --- |
| `data/IoT/YYYY/MM/DD/` | Soubory `BASIC_NNN.csv` a `OPSEARCH_NNN.csv`. Číslo souboru je jedinečné v rámci složky a typu měření. |
| `data/lokality/` | Podklady PNG nebo JPG, například `mapa_geo.png`. |
| `data/WiFi/` | Projekty NetSpot `.netspu` nebo archivy ZIP, které takové projekty obsahují. Každý vzorek může mít výsledky pro více přístupových bodů. |

Filtr vstupů **BASIC+OPR** zobrazí společně měření BASIC a skeny OPR bez WiFi. **BASIC** zachycuje měření s Vodafone SIM. **OPR** je název režimu v aplikaci pro soubory `OPSEARCH`, které zaznamenávají nalezené buňky operátorů Vodafone, O2 a T‑Mobile. Oba režimy rozlišují LTE‑M a NB‑IoT.

### Práce v editoru

1. **Založ lokalitu a vyber podklad.** Zadej název lokality a vyber obrázek ze složky `data/lokality`. Obrázek lze posouvat a přibližovat.
2. **Přidej měření.** V prohlížeči vstupů vyber složku, typ a číslo souboru. Vybrat lze více souborů najednou. Jedna lokalita může obsahovat měření z více dnů a soubory ze stejného dne mohou patřit do různých lokalit. Editor načítá CSV při startu a na tlačítko **Obnovit data**.
3. **Umísti body.** Po kalibraci podkladu editor předběžně umístí měření s GPS. Měření s chybějící GPS nebo se souřadnicemi `0,0` zůstanou v seznamu **Bez polohy**. Vyber jedno nebo více měření a klikni do obrázku nebo na existující bod. Automatickou polohu lze ručně upravit. Více měření na jednom místě se zobrazí jako jeden bod se seznamem měření.
4. **Doplň poznámku a štítky.** Každé měření má právě jedno prostředí, **uvnitř** nebo **venku**. Nová měření a starší měření bez prostředí mají výchozí hodnotu **venku**. U starších měření s oběma štítky má přednost **uvnitř**. Samostatně lze zaškrtnout `v autě`, `ve skříni` a `externí anténa`. Poznámku vyplň podle podmínek každého měření. Štítky slouží k filtrování.
5. **Exportuj lokalitu.** Zvol oba typy měření, pouze NB-IoT / LTE-M nebo pouze WiFi a ulož soubor `.html`. Export obsahuje umístěná měření vybraných typů s dostupným zdrojem. Před exportem editor ukáže počet zahrnutých měření a počet nezařazených měření podle důvodu. Export zachycuje stav lokality v okamžiku vytvoření. Po změně měření, poloh nebo poznámek vytvoř nový export.

Vybranou lokalitu můžeš odstranit tlačítkem **Smazat lokalitu…**. Po potvrzení se smažou všechna její patra, kalibrace, párování WiFi a přiřazení měření včetně poznámek a štítků. Zdrojové soubory zůstanou dostupné ve vstupech.

### Výběr WiFi sítí pro HTML

Pokud exportuješ WiFi a měření obsahují více sítí, jsou předem zaškrtnutá všechna SSID. Pro jedinou síť klikni na **Zrušit výběr** a zaškrtni požadované SSID. Do HTML se uloží jen výsledky vybraných sítí ze všech pater. Místa bez signálu zůstanou v mapě. Při jediném SSID se otevře rovnou heatmapa WiFi RSSI na prvním podkladu se zachycenou sítí. Na body lze kdykoliv přepnout.

### Plochý export

U lokality s více patry můžeš při výběru typu měření v HTML, PDF i CSV zaškrtnout **Plochý export – sloučit všechna patra na Hlavní podklad**. Výchozí export zachová samostatná patra. Plochý export použije první podklad lokality i v případě, že byl přejmenován. Měření na shodných souřadnicích sdílejí jeden bod. Uložené polohy a patra v editoru zůstanou beze změny.

Pokud jsou oba podklady kalibrované, polohy se přenesou pomocí GPS. Bod mimo hlavní mapu export zastaví. U shodných obrázků bez kalibrace zůstanou zachovány obrazové souřadnice. U rozdílných obrázků bez úplné kalibrace aplikace nabídne přepočet podle poměru rozměrů. Potvrď ho jen u plánků se stejnou orientací a výřezem.

### Automatický protokol PDF

Vyber lokalitu a klikni na **Exportovat PDF…** vedle **Exportovat HTML…**. Vyber technologie, potvrď souhrn a ulož soubor. Protokol se otevře ve výchozím prohlížeči PDF. Zahrnuje všechna patra a stejná umístěná měření s dostupným zdrojem jako HTML. Na úvodní straně najdeš také počty vynechaných měření a důvody.

Každá mapa ukazuje jednu síť na jednom patře. U mobilních sítí je v titulku operátor, technologie a režim měření. Při více WiFi sítích zaškrtni před exportem požadovaná SSID. Předvybraná je nejčastěji zachycená síť. Výběr platí i pro souhrn, tabulky a závěr.

Pro každou síť se z měření vybere nejsilnější buňka nebo přístupový bod daného SSID. Červená označuje místa s mediánem pod orientační mezí −110 dBm pro RSRP nebo −75 dBm pro RSSI. Čísla u slabých míst odpovídají tabulkám, při nedostatku místa se popisek vynechá. Vedle mapy je až sedm nejslabších míst. Oranžová označuje jednotlivé poklesy pod mez, zelená ostatní vyhovující body. Šedá znamená chybějící hodnotu, u WiFi také nezachycené SSID.

### Párování pater od verze 1.7.5

1. Na hlavním podkladu zůstává **Kalibrace…** pro GPS. K zarovnání dalších pater GPS nepotřebuješ.
2. Vyber **Přidat patro z WiFi…** ze šipky u tlačítka **Přidat patro…**. Pro vlastní obrázek přidej patro a zvol **Změnit podklad…**. Po načtení nového půdorysu se otevře párování. U dříve uloženého patra s vlastním obrázkem klikni na **Párovat patro…**.
3. Klikni na roh budovy vlevo a na stejný roh na hlavní mapě vpravo. Vyber celkem tři dvojice mimo jednu přímku. Vpravo zkontroluj polohu půdorysu a měření, uprav ztmavení a ulož. Při zrušení dialogu zůstává původní zobrazení. Spárování lze kdykoli upravit.
4. Pokud má patro stejný obrázek jako hlavní mapa, je již zarovnané. Pro přidání půdorysu z projektu použij **Párovat WiFi…**. U patra s vlastním půdorysem se WiFi vzorky párují s tímto půdorysem.
5. Editor, HTML a PDF zobrazí na hlavní mapě jen půdorys a měření vybraného patra. V CSV odpovídají pixely spárovaného patra hlavní mapě. Plochý export sloučí měření bez překrývání plánů dalších pater.

Výměna hlavního obrázku zruší zarovnání dalších pater. Jejich původní plány a měření zůstanou uložené. Výměna obrázku konkrétního patra zruší jeho párování a polohy měření na tomto patře.

### Párování map WiFi

1. Přidej projekt do `data/WiFi` a klikni na **Obnovit data**. Vyber lokalitu a tlačítkem **Párovat WiFi…** otevři konkrétní projekt a zónu NetSpot.
2. Levý pohled umístí značky podle měřítka uloženého v NetSpotu. Klikni na známý vzorek nebo na společný orientační bod v levém obrázku a pak na odpovídající místo vpravo. Vyber tři dobře rozmístěné dvojice. Vzorek můžeš vybrat také podle čísla a času v nabídce.
3. Po třetí dvojici zkontroluj náhled na pravém podkladu a ulož jej. Při prvním párování můžeš do lokality rovnou přidat všechny vzorky z vybrané zóny. Vzorky mimo obrázek najdeš v seznamu **Jen bez polohy**. K přiřazeným vzorkům lze doplnit poznámky a štítky stejně jako u IoT.

Pro ruční korekci nebo pro projekt s chybějícím měřítkem použij **Kalibrovat levý podklad…** a umísti tři známé vzorky do původního obrázku NetSpot. Kalibrace se uloží společně s párováním. Tlačítko **Použít měřítko NetSpotu** obnoví převod z projektu, pokud je k dispozici.

### Půdorys na hlavním podkladu

Půdorys zůstává samostatnou vrstvou v původním rozlišení i v HTML a PDF. Přiblížením zobrazíš podrobnosti nezávisle na rozlišení venkovní mapy. Dříve uložené párování stačí znovu exportovat.

Venkovní i vnitřní zónu spáruj se stejným hlavním podkladem. U venkovní mapy ponech překrytí vypnuté. U vnitřní zóny zaškrtni **Promítnout půdorys na hlavní podklad**. Po zadání tří dvojic uvidíš výsledek vpravo. Bílá je průhledná, černé čáry ztmaví mapu ve výchozím nastavení o 60 % a šedé čáry úměrně méně. Intenzitu můžeš změnit před uložením. Pokud volba není aktivní, nejprve kalibruj levý podklad.

Každá zóna má vlastní nastavení. Pro změnu nebo vypnutí otevři znovu **Párovat WiFi…**, vyber zónu, uprav volbu a ulož párování. Původní obrázek zůstane zachovaný. Aktivní půdorysy dostupných projektů se zobrazují v editoru a v exportech HTML a PDF zahrnujících WiFi. Do samostatných pater ani do exportu pouze NB-IoT / LTE-M se nepromítají.

### Souhrnný export CSV ve verzi 1.3

V otevřené lokalitě klikni na **Exportovat CSV…**, vyber typy měření a cílovou složku. Editor vytvoří adresář `Název lokality-CSV` se soubory pro vybrané typy. NB-IoT / LTE-M zahrnuje `BASIC.csv` a `OPR.csv`, WiFi zahrnuje `WiFi.csv`. Opakovaný export vytvoří očíslovaný adresář. CSV mají kódování UTF‑8 s BOM, oddělovač středník a desetinnou čárku.

Každý řádek obsahuje zdroj, ID měření a bodu, datum, čas, stav polohy, souřadnice v pixelech podkladu, štítky a poznámku. Sloupec `Patro` rozliší patra a u prvního patra se vyplní po jeho pojmenování. Zeměpisnou šířku a délku u ručních a WiFi poloh dopočítá kalibrace příslušného podkladu. CSV zahrne i přiřazená měření bez polohy a měření ze zdrojů, které byly mezitím odebrány. Stav a dostupnost jsou v samostatných sloupcích. Podrobné výsledky OPR mají jeden řádek na nalezenou buňku a výsledky WiFi jeden řádek na nalezenou síť. Společné `ID_mereni` propojí řádky jednoho skenu nebo vzorku.

### Co umí HTML mapa

- Přepínání **BASIC / OPR**, **LTE‑M / NB‑IoT** a **Body / Heatmapa**. Filtrovat lze také podle pásma a podmínek měření.
- Čtverec označuje NB-IoT, trojúhelník LTE-M a kolečko WiFi. Při společném zobrazení obou mobilních technologií na stejném místě je trojúhelník uvnitř čtverce. Kliknutím otevřeš oba detaily. Heatmapa používá společný souhrn za polohu nebo buňku, značky mají vlastní barvy.
- Barvy postupují od červené přes žlutou po zelenou. U šumu, jitteru, doby měření, TA a ECL je zelený konec u nižších hodnot. TA orientačně vyjadřuje vzdálenost, nikoli kvalitu signálu.
- **Prostředí** má výchozí volbu **Uvnitř i venku**, která zahrnuje všechna prostředí. Volby **Uvnitř** a **Venku** vyžadují odpovídající štítek.
- **V autě**, **Ve skříni** a **Externí anténa** mají každá vlastní volbu. **Zap** vyžaduje příslušný štítek, **Vyp** vyloučí měření s tímto štítkem a výchozí **Nefiltruje** štítek ignoruje. Měření musí splnit všechny zvolené podmínky současně. Filtry platí pro body, heatmapu i detail měření.
- **Výběr veličiny** určuje obarvení bodů i heatmapy. Výchozí veličina je RSRP. Legenda vždy ukazuje název, jednotku nebo původní kód a pravidlo souhrnu. Dostupné veličiny závisejí na režimu.
- V OPR lze vybrat **Vodafone**, **O2**, **T‑Mobile** nebo **Porovnat všechny**. Porovnání zobrazí tři pohledy na stejný obrázek se společným přiblížením, posunem, filtry a stupnicí. V užším okně se pohledy řadí pod sebe. Detail bodu nebo buňky ukáže vedle sebe dostupné hodnoty všech tří operátorů pro zvolenou technologii.
- Pokud export obsahuje **WiFi**, vyber síť v nabídce **Síť (SSID)**. Výchozí volba **Všechny AP** zahrne všechny přístupové body vybrané sítě. Volitelně vyber konkrétní AP podle BSSID. Změna SSID zruší předchozí výběr AP. Pásmo lze filtrovat samostatně. Po výběru SSID zůstanou na mapě i body bez signálu vybrané sítě nebo AP. Jsou šedé a popisek i detail uvádějí nedostupnost místo úrovně signálu. Pokud se na daném místě vybraná síť nebo AP po filtrování nevyskytuje, heatmapa RSSI použije pro výpočet náhradní hodnotu −100 dBm. Do mediánu měření ani do detailu se tato hodnota nepřidává. Pokud je síť zachycena, ale údaj RSSI chybí, zůstane hodnota neznámá. Mapa použije z každého vzorku hodnotu sítě s nejsilnějším RSSI po filtrování. V detailu jsou k dispozici výsledky všech odpovídajících sítí.
- **Po najetí myší** se zobrazí souhrn bodu nebo buňky heatmapy. Kliknutí, klepnutí nebo aktivace klávesnicí otevře vpravo od mapy samostatně posuvný detail s datem a časem, číslem měření, poznámkou, štítky, technologií, pásmem a všemi dostupnými naměřenými hodnotami. V OPR lze rozbalit všechny nalezené buňky odpovídající filtrům.
- **Rozšíření heatmapy** je u plynulých veličin na kalibrovaném podkladu automatické. Dosah odpovídá polovině mediánu vzdáleností k nejbližšímu bodu, nejvýše 2 m uvnitř a 5 m venku. Osamocený bod používá přímo tento limit. U souběhu obou prostředí na jednom místě se použije kratší dosah. Volby 1, 2, 5 a 10 m stanoví jednotnou vzdálenost pro obě prostředí. Volba **Vypnuto** zachová jen původní IDW.
- Vybledlé okraje jsou orientační. Barva vychází z měření nebo z okraje interpolované oblasti. Průhlednost roste se vzdáleností. Výpočet nezohledňuje zdi ani překážky.
- **Heatmapa** pro číselné veličiny ukazuje plynulý místní odhad IDW a nad ním skutečné měřicí body. Po najetí nebo klepnutí mezi body uvidíš odhad a počet přispívajících poloh. Na okrajích velkých mezer barva plynule mizí v posledních 35 % místního dosahu. Mimo dosah měření zůstává podklad viditelný. **ECL** používá barevné kategorie v mřížce. Novou heatmapu získáš při novém exportu do HTML.

### Měřené veličiny

| Veličina | BASIC | OPR | Zobrazení |
| --- | --- | --- | --- |
| RSRP | Ano | Ano | dBm |
| SINR | Ano | | dB |
| RSSI | | Ano | dBm |
| RSRQ | | Ano | dB |
| ECL | Ano | | Barevné kategorie `0`, `1`, `2` a průhledná kategorie `X` |
| TA | Ano | | Hodnota ze zařízení |
| Doba měření (`Meas_Dur`) | Ano | Ano | Čas ve formátu `hh:mm:ss` |

Všechny uvedené veličiny lze zvolit pro mapu a srovnávat v detailu. **SINR lze srovnávat mezi měřeními BASIC. Srovnání mezi operátory v OPR používá RSRP, RSSI, RSRQ a dobu skenu.** Doba skenu OPR je vlastností celého skenu a při porovnání odpovídá stejnému času u všech operátorů nalezených v daném skenu. `CellID`, `PCI`, `TAC`, `EARFCN` a `BAND` se zobrazují v detailu jako údaje o buňce. `BAND` slouží také jako filtr.

## Pro vývojáře

### Spuštění ze zdrojů a sestavení balíčku

Příkazy v PowerShellu spusť z kořene projektu s Pythonem 3.12 nebo novějším:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Volby `--data` a `--database` umožňují vybrat jinou složku vstupů a samostatnou databázi, například při testování.

Pro sestavení použij CPython 3.14.4 x64 (uv 20260414), Node.js, překladač C# z .NET Framework a závislosti z windows/offline-requirements.txt. Z archivu RF-mapper-2.0.0-library-sources.zip vlož všech šest původních archivů do build/offline-input. Pro GitHub použij tři ZIPy a SHA256SUMS.txt ze složky dist/github-offline/RF-mapper-2.0.0. Text vydání je v RELEASE.md.

```powershell
.\sestavit-2.0.0.cmd
```

### Architektura a ukládání

- **Editor** je aplikace v Pythonu s PySide6. Pro rastrový podklad, body a interakce použij `QGraphicsScene` a `QGraphicsView`. Distribuce pro Windows má obsahovat spustitelný `.exe` a potřebné knihovny. Při používání aplikace stačí přístup k lokálním souborům. [Qt for Python – QGraphicsView](https://doc.qt.io/qtforpython-6/PySide6/QtWidgets/QGraphicsView.html) · [Qt for Python – distribuce](https://doc.qt.io/qtforpython-6/deployment/deployment-pyside6-deploy.html)
- **Import, výpočty a export** odděl od Qt. Editační úložiště použije SQLite v lokální složce uživatele. Ulož cestu ke zvolené složce `data`, lokality, pracovní kopie jejich podkladů, kalibrace, přiřazení a poznámky. Při startu nabídni `data` vedle aplikace nebo výběr jiné složky.
- **Prohlížeč výsledků** je HTML, CSS a JavaScript. Exportér sestaví jeden soubor s rastrem jako datovým URL a verzovanými daty v JSON. Výpočty filtrů a agregací probíhají v prohlížeči nad vloženými daty. Stránka se spouští přímo z disku. [MDN – datová URL](https://developer.mozilla.org/en-US/docs/Web/URI/Reference/Schemes/data)

### Import IoT

1. Rekurzivně čti `data/IoT/`. Vzor názvu `BASIC_<číslo>.csv` určuje režim BASIC, `OPSEARCH_<číslo>.csv` určuje OPR. V uživatelském výběru zobraz relativní složku, typ a číslo. Pro identitu zdroje použij celou relativní cestu vůči `data` a otisk obsahu. Číslo souboru se může opakovat v různých dnech i režimech.
2. CSV otevři pro čtení. Použij oddělovač čárku, desetinnou tečku, UTF‑8 s podporou BOM a názvy sloupců z hlavičky. Ořež mezery okolo hodnot. `Date` a `Time` čti jako místní datum a čas z přístroje. `Meas_Dur` normalizuj na sekundy a při zobrazení jej formátuj jako čas. Zobraz skutečně zjištěný `Oper`, `RAT` a `BAND`. Sloupce `Set_*` jsou nastavení přístroje a patří do detailu.
3. Pro BASIC vytvoř jedno měření z každého datového řádku. U OPR seskup řádky v rámci souboru podle `Date`, `Time`, `TesterID`, `Lat` a `Lon`. Každá skupina je jeden sken a každý její řádek je výsledek pro jednu nalezenou buňku. Při výběru CSV s více skeny zobraz v editoru i čas a umožni vybrat konkrétní sken.
4. Mapuj `VFCZ` na Vodafone, `O2CZ` na O2, `TMCZ` na T‑Mobile. U jiného kódu zachovej původní hodnotu. Identifikátory buněk a ICCID načítej jako text. Chybějící nebo nečitelnou veličinu reprezentuj hodnotou `null` a její neplatný formát uveď v přehledu importu. Platné číselné hodnoty ponech v původní podobě i mimo rozsah v legendě.
5. Opakované načtení stejného souboru použije stávající měření a jeho přiřazení. Chybný soubor označ s názvem a důvodem chyby a pokračuj dalšími soubory. Pokud zdroj zmizí nebo se změní jeho obsah, ponech dosavadní poznámky a polohy uložené a označ původní měření jako nedostupné. V seznamu aktuálních vstupů nabízej aktuální obsah složky. Při vytvoření nového exportu zahrň jen dostupná umístěná měření.

### Datový model

| Entita | Obsah |
| --- | --- |
| Zdroj | Relativní cesta v rodině `IoT` nebo `WiFi`, otisk obsahu a stav dostupnosti. |
| Měření | Stabilní ID v rámci zdroje, režim, klíč řádku nebo skenu, datum a čas, přístroj, původní GPS, doba měření a nastavení přístroje. |
| Výsledek | ID měření, operátor, technologie, buňka, pásmo a dostupné veličiny. Skutečné hodnoty výsledků ulož v granularitě vstupních řádků. |
| Lokalita a patra | Lokalita má hlavní podklad a volitelná pojmenovaná patra. Každý podklad má vlastní rastr, rozměry a kalibraci. |
| Bod | ID podkladu, poloha v souřadnicích obrázku a jedno nebo více přiřazených měření. |
| Přiřazení | Vazba měření na podklad, volitelný bod, stav polohy (`bez polohy`, `GPS`, `ruční`, `párování WiFi`), poznámka a štítky. |
| Podklad a párování WiFi | Vložený podklad zóny konkrétního zdroje a transformace mezi zónou a vybraným podkladem. |

Přiřazení je jedinečné pro dvojici podklad a měření. Ruční oprava polohy jednoho měření ve sdíleném bodu umožní oddělit jen vybrané měření. Přesunutí celého bodu naopak přesune všechna jeho přiřazení. Změny bodu a jeho vazeb ulož v jedné transakci.

### Georeference podkladu

Přípona `_geo` sama o sobě nezaručuje georeferenci. Podklad kalibruj pomocí referenčních bodů.

- Souřadnice rastru mají počátek vlevo nahoře, `x` roste doprava a `y` dolů. Počítej v pixelech původního podkladu s desetinnou přesností. Souřadnice kliku převeď z aktuálního pohledu do této soustavy.
- WGS 84 převeď do lokálního metrického souřadnicového systému pomocí `pyproj` a azimutální ekvidistantní projekce se středem v průměru referenčních souřadnic. Nad třemi páry bodů urči afinní transformaci do rastru. Ověř konečné hodnoty a nekolinearitu referenčních bodů v obou soustavách. [PROJ – azimutální ekvidistantní projekce](https://proj.org/en/stable/operations/projections/aeqd.html)
- GPS je použitelná při platné šířce, délce a dvojici různé od `0,0`. Bod mimo obrázek uveď v seznamu **Bez polohy** s důvodem **GPS mimo podklad**. Změna kalibrace přepočte body se zdrojem `GPS`. Ruční souřadnice mají přednost a uživatel může zvolit **Použít GPS** pro návrat k výpočtu. Zachovej původní GPS odděleně od výsledné polohy v rastru.

### Filtry, souhrny a stupnice

1. Nejdřív filtruj měření podle režimu a štítků a výsledky podle technologie a pásma. V OPR pak vyber požadovaného operátora nebo spočítej každého operátora zvlášť. V režimu **Porovnat všechny** zachovej ve všech pohledech stejné polohy bodů z odpovídajících skenů, aby detail mohl zobrazit všechny výsledky pro stejnou polohu.
2. **BASIC** přispívá hodnotou z příslušného měření. **OPR** přispívá pro každého operátora nejvýše jednou hodnotou z každého skenu. Po filtraci vyber buňku s nejvyšším číselným RSRP, například `−80 dBm` před `−100 dBm`. Při shodě rozhodne pořadí ve zdroji. RSSI a RSRQ pro mapu vezmi z téže buňky. Délku skenu vezmi ze společných metadat měření. Detail zachová hodnoty všech vyfiltrovaných buněk a zvýrazní vybranou buňku. Pokud chybí RSRP všech odpovídajících buněk, ponech jejich hodnoty v detailu a pro mapu použij pouze případnou dobu skenu.
3. Pro více výsledků v bodu nebo buňce mřížky použij **maximum pro RSRP, medián pro SINR, RSSI, RSRQ, TA a dobu měření a nejčastější platný kód pro ECL**. Vynech hodnoty `null` a ukaž počet hodnot vstupujících do souhrnu. Bez dostupné hodnoty zobraz bod neutrálně a buňku nech průhlednou. V detailu odliš **Operátor v záznamu nenalezen** od **Veličina chybí**.
4. Pro mřížku ECL vyděl delší rozměr podkladu 40 a výsledek použij jako délku strany buňky v pixelech obrázku. Polohu zařaď podle souřadnic v původním rastru a obarvi buňky se souhrnnou kategorií. Mřížka drží stejnou geometrii při přiblížení.
5. Pro WiFi RSSI použij pevnou stupnici od červené (−80 dBm) přes oranžovou (−70 až −60 dBm) po zelenou (−50 dBm a více). Od −80 do −100 dBm lineárně snižuj krytí červené až na nulu. Slabší hodnoty zůstávají průhledné. Toto zeslabení se uplatní až po interpolaci a násobí se s vytrácením na okrajích. Pro NB-IoT i LTE-M platí stejné pevné škály. RSRP (dBm) má průhlednou hranici -140, červenou -120, tmavě oranžovou -115, oranžovou -110, žlutou -105, žlutozelenou -100, světle zelenou -95 a zelenou od -90. SINR (dB) má průhlednou hranici -10, červenou -5, oranžovou 0, žlutou 5, světle zelenou 10 a zelenou od 15. Mezi barvami přecházej plynule. U obou škál snižuj krytí stejně jako u WiFi. Pokud sken OPR dané technologie bez filtru pásma operátora nezachytil, použij pro interpolaci RSRP náhradních -140 dBm. Chybějící hodnotu zachycené sítě nenahrazuj. Hodnoty za hranicemi použij v souhrnech v původním znění a přiřaď jim krajní barvu. Pro ostatní číselné veličiny stanov rozsah ze souhrnů aktuálního režimu, vrstvy a filtrů. V plynulé heatmapě OPR jej odvoď ze všech tří českých operátorů i při zobrazení jediného z nich. Pokud mají všechny hodnoty stejnou velikost, zobraz v legendě jedinou hodnotu. ECL má pevnou kategoriální legendu.

#### Plynulá heatmapa IDW

- Vytvoř jeden souhrn pro každou kombinaci zobrazené veličiny, operátora a přesné pozice v obrázku. Pro všechny operátory v daném pohledu stanov jednotný vyhledávací poloměr na 2,5násobek mediánu vzdáleností k nejbližší odlišné pozici. Použij společnou geometrii poloh, které po filtrování mají platný souhrn pro alespoň jednoho operátora.
- Pro každého operátora použij jeho vlastní platná místa a jejich konvexní obal. Uvnitř obalu interpoluj i mezi dvěma sousedními místy. Pokud je nejbližší soused nejvýše ve dvojnásobku základního poloměru, zvětši lokální poloměr nejméně na 1,25násobek vzdálenosti k němu. V dosahu jediného takového bodu pokračuje jeho vlastní hodnota. Váhu urči podle vzdálenosti `d` a poloměru `r` vzorcem `(1 − d/r)² / d²`. V poloze měření použij přímo jeho souhrnnou hodnotu. Při zapnutém rozšíření interpoluj i podél spojnice dvou bodů nebo řady v přímce. Do stran nech barvu vytrácet. Při vypnutém rozšíření zůstanou v takové řadě pouze značky.
- Při změně filtrů přepočítej hodnoty a vykresli interpolaci do samostatné průhledné vrstvy. Přiblížení a posun použij na hotovou vrstvu i na podklad. Po najetí nebo klepnutí ukaž buď detail skutečného bodu, nebo odhad a počet přispívajících poloh pro každý zobrazený panel.

#### Heatmapa ECL

| Kód | Výplň buňky |
| --- | --- |
| `0` | Zelená |
| `1` | Oranžová |
| `2` | Červená |
| `X` | Průhledná |

Do kategorie `X` patří prázdná hodnota, vstupní `X` a kódy mimo `0`, `1`, `2`, včetně `-1` z dodaných CSV. Původní hodnota zůstává v detailu. Pro souhrn počítej četnost jen z platných kódů `0`, `1` a `2`. Pokud platný kód chybí, nech buňku průhlednou. Při shodné nejvyšší četnosti více kódů také nech buňku průhlednou a v detailu zobraz **Více kódů** s počty jednotlivých hodnot.

### Smlouva HTML exportu

- Verze formátu 2 obsahuje název lokality a seznam podkladů. Každý podklad má název, vlastní obrázek, rozměry, měřené veličiny a umístěné body s měřeními. U měření export zahrnuje datum, čas, relativní složku, číslo souboru, režim, operátora, technologii, pásmo, měřené veličiny, společná nastavení měření, údaje o buňce, poznámku a štítky. Pro zobrazení polohy stačí souřadnice v obrázku.
- Uložený soubor funguje přes `file://`. HTML, CSS, JavaScript, obrázek a data načti přímo z dokumentu. Všechny názvy a poznámky v HTML zobraz jako text. Při vložení JSON escapuj znaky, které mohou ukončit blok `script`. Export načítá vlastní vložená data jako JSON.
- Mobilní layout dovolí dotykem posouvat mapu, přiblížit ji a klepnutím otevřít detail. V porovnání se při změně výřezu v jednom pohledu použije stejná poloha a měřítko ve všech pohledech. Pro vykreslení mřížky lze použít Canvas a pro ovládání a detaily použij prvky HTML s přístupem z klávesnice.

### Import NetSpot a polohy WiFi

Do složky `data/WiFi/` vlož projekty NetSpot ve formátu `.netspu` nebo ZIP. Projekt obsahuje databázi SQLite `database.db3` a podklad ve složce `Maps/`.

Importér zachovává hierarchii **projekt → zóna → snapshot → vzorek → zachycená síť**. `ScanPoints._id` propojuje výsledky z `WlanNetworks.ScanPointId` s původní pozicí a časem v rámci projektu. `Zones.MapId` odkazuje na vložený podklad. ID vzorku se zachovává i při importu souboru s mezerami v číslování. Data mohou obsahovat RSSI, pásmo, údaje o kanálu, SSID a BSSID. SNR vyžaduje dostupný šum a propustnost vyžaduje aktivní měření v `ActiveScansData`.

Párování používá tři dvojice `NetSpot_X`, `NetSpot_Y` a `X_px`, `Y_px`. NetSpot ukládá souřadnice `ScanPoints.x` a `ScanPoints.y` v metrech a `Zones.Scale` v pixelech na centimetr. Souřadnice na zdrojovém obrázku se proto počítají jako zdrojová souřadnice × `100 × Zones.Scale`. Kliknutí do levé mapy používá inverzní převod. Ruční kalibrace levého podkladu může měřítko z projektu nahradit. Afinní transformace se uloží pro konkrétní lokalitu a revizi zdrojové zóny. Při změně dvojic se přepočtou automaticky přiřazené polohy. Ručně upravené body mají přednost. V HTML se oba typy měření zobrazují na podkladu cílové lokality.

### Smlouva exportu CSV

- Export vychází z přiřazení uložených v SQLite. Zahrne všechny původní výsledky uložené v importu bez agregace, včetně vzorků bez výsledku jako samostatného řádku s prázdnými metrikami. Stav dostupnosti zdroje je v `Zdroj_dostupny`. Pole, které není k dispozici, má prázdnou hodnotu.
- V `Lat_WGS84` a `Lon_WGS84` je výsledná poloha přepočtená kalibrací, případně původní GPS při automatickém umístění s GPS. Původní GPS je samostatně v `Puvodni_Lat` a `Puvodni_Lon`. WiFi zachovává také `NetSpot_X`, `NetSpot_Y`, metadata projektu a parametry každé sítě. Text formulový pro tabulkový procesor je při exportu předznačen apostrofem.

### Přejímací ověření první verze

| Scénář | Očekávaný výsledek |
| --- | --- |
| Výběr ze dvou dnů a rozdělení jednoho dne | Dvě lokality mohou obsahovat různé soubory ze stejné složky. Jedna lokalita může obsahovat soubory ze dvou složek. Soubory se stejným číslem lze přesně rozlišit. |
| Kalibrace a ruční umístění | Tři referenční body se zobrazí na zadaných místech. Platná GPS uvnitř obrázku umístí bod a `0,0` se nabídne k ručnímu přiřazení. Ruční oprava vydrží obnovení dat i opětovné spuštění. |
| Poznámky a štítky | Dvě měření v jednom bodu mohou mít odlišné poznámky a štítky. Filtrování změní souhrny a detail ukáže odpovídající měření. |
| Volba veličiny a porovnání OPR | BASIC umožní obarvení podle SINR. OPR zobrazí jednoho nebo všechny tři operátory nad stejným výřezem. Po přepnutí z RSRP na RSSI nebo RSRQ odpovídá souhrn správné buňce. |
| Plynulá heatmapa | Při výběru číselné veličiny odpovídá v místě měření hodnota souhrnu. Mezi body je odhad označený a zobrazuje počet přispívajících poloh. Prostor mimo obal nebo s méně než třemi sousedy je průhledný. Stejná filtrace dává stejnou stupnici i odhad při zobrazení jednoho nebo všech operátorů. |
| Heatmapa ECL | Samostatné buňky s `0`, `1`, `2` mají zelenou, oranžovou a červenou výplň. `X`, prázdná hodnota a `-1` jsou průhledné.
| Opakované načtení dat | Nové CSV přibude v seznamu, dosavadní měření se nezdvojí a jejich přiřazení zůstane dostupné. Chybný vstup je viditelný v přehledu importu. |
| Import a párování WiFi | Tři potvrzené dvojice určují polohy ostatních vzorků. V HTML jsou dostupné vrstvy zvoleného přístupového bodu. |
| Souhrnný export CSV | Vzniknou `BASIC.csv`, `OPR.csv` a `WiFi.csv`. Polohy a anotace se vztahují k původním výsledkům. Každý výsledek má vlastní řádek. |
| Otevření exportu bez sítě | Zkopírovaný samotný HTML soubor zobrazí podklad, vrstvy, srovnání, filtry a detaily po otevření z disku v Chromium, Firefoxu a Safari. Ověř také klepnutí a rozložení v úzkém okně. |
