# RF-mapper

[GitHub repository](https://github.com/HudsonStan/rf-mapper)

Map LTE-M, NB-IoT and Wi-Fi coverage on floor plans and outdoor maps. RF-mapper is a Windows desktop application with English and Czech interfaces. It runs locally and exports interactive HTML maps that work offline, PDF reports and CSV tables.

[Česká dokumentace](README.cs.md) · [MIT license](LICENSE) · [Third-party notices](THIRD_PARTY.md)

## Language

English is the default. Choose **English** or **Čeština** on the top toolbar.
The preference is saved for your Windows account. PDF reports and the data
export guide use the selected language. HTML maps also have an independent
language selector. The CSV schema, database values and user content are preserved.

## Windows x64

Extract **RF-mapper-2.0.1-windows-x64-offline.zip** and start **RF-mapper.exe**.
The launcher checks the Microsoft Visual C++ v14 x64 runtime (14.51 or newer)
on Windows 10/11 x64. If needed, choose to download the installer from Microsoft
or select a local copy for offline setup. The launcher checks its signature before
opening the Microsoft wizard. See [release notes](windows/RELEASE.md).

## Run from source

Use Python 3.12 or later. In PowerShell, from the project directory, run

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Select your survey folder with **Data folder** or pass it with `--data`. Store BASIC and OPSEARCH CSV files in `IoT/`, PNG or JPEG maps in `lokality/`, and NetSpot projects in `WiFi/` inside that folder. Use **Calibrate** to match three reference points on a map to GPS coordinates.

Imported measurements and WiFi maps remain in the local database. You can edit and export them without the original files. Hover over the filename to see if the source was missing at the last refresh. Use **Refresh data** to import new files before exporting.

The default database remains at `%LOCALAPPDATA%\MereniIoT\lokality.sqlite3` for compatibility. Pass `--database` to choose another file. Keep measurements, maps, exports and database backups private. Offline HTML files contain embedded survey data.

## Test and build

Use CPython 3.14.4 x64 in .venv and Node.js, plus the Windows .NET Framework C# compiler. Install the pinned packages
with `.venv\Scripts\python.exe -m pip install -r windows/offline-requirements.txt`.
Copy the six original .tar.xz and .tar.gz files from RF-mapper-2.0.1-library-sources.zip
into build/offline-input. Run `sestavit-2.0.1.cmd`. The build verifies the sources
and native files. The reviewed interpreter is the uv Windows x64 build dated 20260414.
For modified builds see [THIRD_PARTY.md](THIRD_PARTY.md).

Publish the three ZIPs and SHA256SUMS.txt in dist/github-offline/RF-mapper-2.0.1
together. Use RELEASE.md as the release description.

## License

Copyright © 2026 Stanislav Hodaň. RF-mapper is available under the [MIT License](LICENSE). The license covers the software, including the offline viewer. Maps and survey data retain their own rights.
