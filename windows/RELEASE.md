# RF-mapper 2.0.1 · Windows x64

Imported measurements and WiFi maps remain in the local database. You can edit and export them without the original files. Hover over the filename to see if the source was missing at the last refresh. Use **Refresh data** to import new files before exporting.

English is the default. Switch between **English** and **Čeština** in the top toolbar. HTML maps have a separate language selector. PDF reports use the editor language. Your existing database and CSV format are preserved.

Extract the entire **RF-mapper-2.0.1-windows-x64-offline.zip** and start RF-mapper.exe. The launcher checks Microsoft Visual C++ v14 x64 (14.51 or newer). If needed, download the installer or choose a local copy.

Importovaná měření a mapy WiFi zůstávají v databázi. Můžeš je upravovat i exportovat bez původních souborů. Pokud při posledním načtení chyběl zdroj, uvidíš upozornění po najetí na název souboru. Nové soubory před exportem načti tlačítkem **Obnovit data**.

Výchozí angličtinu přepnete na **Češtinu** v horní liště. Volba se uloží automaticky. V HTML mapě lze jazyk změnit nezávisle na editoru. PDF používá jazyk editoru. Databáze i formát CSV zůstávají zachované.

Rozbalte celý **RF-mapper-2.0.1-windows-x64-offline.zip** a spusťte RF-mapper.exe. Na Windows 10/11 x64 spouštěč ověří Microsoft Visual C++ Redistributable v14 x64 (14.51 nebo novější). Pokud je dostupný, aplikace se i poprvé spustí bez sítě. Python ani Qt instalovat nemusíte.

Pokud knihovny chybí nebo nefungují, zvolte **Stáhnout a nainstalovat**. Pro počítač bez internetu si předem přeneste [oficiální instalátor Microsoftu](https://aka.ms/vc14/vc_redist.x64.exe) na USB a použijte **Vybrat instalátor**. Spouštěč ověří digitální podpis Microsoftu a otevře průvodce instalací. Windows mohou vyžádat oprávnění správce. Po dokončení se aplikace spustí automaticky, pokud není potřeba restart. Volbou **Zrušit** aplikaci ukončíte.

Aplikace má licenci MIT. Používá Qt, PySide6 a Shiboken6 6.12.1 pod LGPLv3. Úpravy, výměna knihoven a zpětná analýza při ladění těchto úprav jsou povoleny. Podrobnosti jsou v THIRD_PARTY.md a licenses v balíčku.

Ve stejném vydání jsou zdarma ke stažení oba zdrojové archivy. **RF-mapper-2.0.1-library-sources.zip** obsahuje zdroje Qt, PySide6, Shiboken6 a certifi včetně původních sestavovacích souborů. **RF-mapper-2.0.1-source.zip** obsahuje aplikaci, návody a sestavovací skripty. Kontrolní součty všech tří archivů jsou v SHA256SUMS.txt.

**Source availability** — Download RF-mapper-2.0.1-library-sources.zip and RF-mapper-2.0.1-source.zip from the assets of this same release for the LGPL library sources, MPL sources, application code and build instructions. See THIRD_PARTY.md for replacement and debugging instructions.
