# RF-mapper 2.0.0 — Windows x64 offline

RF-mapper and its offline viewer are distributed under [MIT](LICENSE).
This license does not relicense third-party software or survey data.
For the exact file list see licenses/files.sha256 in the Windows package.
Keep this notice, LICENSE and the entire licenses directory with the program.

## Source access and LGPL rights

Qt, Qt for Python (PySide6) and Shiboken6 6.12.1 are used under the GNU LGPL
version 3. Copyright The Qt Company Ltd. and contributors. See
[LGPLv3](licenses/LGPL-3.0.txt) and [GPLv3](licenses/GPL-3.0.txt).
You may modify and replace these libraries and reverse engineer the combined
work to debug your modifications. No activation, signature or integrity check
restricts replacement at run time.

Download **RF-mapper-2.0.0-library-sources.zip** and **RF-mapper-2.0.0-source.zip**
at no charge from the same [GitHub release](https://github.com/HudsonStan/rf-mapper/releases)
as the binary. The former contains complete upstream archives, including build scripts,
for qtbase (Core, Gui, Widgets, Network, platform and other plugins), qtsvg,
qtimageformats, qttranslations, pyside-setup (PySide6 and Shiboken6) and certifi.
The installed PySide6 and shiboken6 Python initializers are also included under
wheel-sources in the library source ZIP. No RF-mapper patches were applied to these libraries. The application source
archive includes the packaging code and version constraints. See windows/offline-sources.sha256
for checksums. Upstream mirrors for [Qt](https://download.qt.io/official_releases/qt/6.12/6.12.1/submodules/)
and [Qt for Python](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.12.1-src/)
provide additional copies.

### Replacing the libraries

1. Close RF-mapper and make a backup of the extracted program. Keep the directory layout.
2. Replace the relevant DLLs, .pyd files, plugins and translations in _internal/PySide6
   and _internal/shiboken6 with compatible release builds for Windows x64 and CPython 3.14.
   Use a compatible MSVC ABI. Start RF-mapper.exe again.
3. For a source build, extract the component archives. From an x64 MSVC developer prompt
   with CMake and Ninja, configure qtbase in a separate build directory with
   `configure.bat -opensource -confirm-license -release -shared -prefix C:\QtCustom -nomake tests -nomake examples`
   using the full path to qtbase's configure.bat. Run `cmake --build .` and
   `cmake --install .`. For qtsvg and qtimageformats, use a separate build
   directory per module and run `C:\QtCustom\bin\qt-configure-module.bat <module-source>`,
   then the same build and install commands. Translation sources are in qttranslations.
   Follow pyside-setup's build instructions with the matching Qt and libclang.
   For example run `python setup.py build --qtpaths=C:\QtCustom\bin\qtpaths.exe --module-subset=Core,Gui,Network,Widgets`.
4. The Python package initializers are frozen in the EXE. For changes to Python code
   install the modified bindings in your own environment and run `python main.py`
   from the application sources. To freeze them, run the PyInstaller command in
   windows/offline.py (the subprocess call in main) with that interpreter and use
   build/offline/dist/RF-mapper. The publisher's hash list is for release auditing only.
   It is not needed to build, debug or run a modified copy.

## Component notices

Paths below refer to licenses in the binary archive. Additional notices are in
licenses/offline. The *-notices.zip files preserve upstream attribution metadata,
copyright statements and license texts. They also document optional upstream
components that may not be enabled. See the accompanying sources for individual headers.

* Qt and bindings — qtbase, qtsvg, qtimageformats, qttranslations and pyside-setup
  notices. These cover Qt's bundled code including text, fonts, Unicode, hashing,
  compression, PNG, JPEG, TIFF, WebP and regular expressions. Portions of this
  software are copyright © The FreeType Project (www.freetype.org). All rights reserved.
  This software is based in part on the work of the Independent JPEG Group.
* The software OpenGL fallback opengl32sw.dll includes Mesa 11.2.2 and LLVM 3.6.2.
  See mesa-docs-license.html and llvm-* for the applicable notices.
* CPython 3.14.4 — Python.txt, Python-3.14.4-* and mpdecimal-* cover the PSF terms,
  standard library and related components including bzip2, Zstandard and decimal.
  SQLite is public domain. libffi uses the MIT-style terms in libffi-LICENSE.txt.
  OpenSSL 3.5.6 (libssl and libcrypto), copyright The OpenSSL Project Authors,
  uses Apache-2.0.txt. XZ/liblzma notices are in xz-utils-*.
* PyInstaller 6.22.3 — pyinstaller-COPYING.txt includes the GPL bootloader
  exception. Runtime hooks and utilities use Apache-2.0.txt. See pyi_rth_* and
  pyinstaller-hooks-contrib.txt for the 2026.11 community hooks.
* pyproj 3.8.0 and PROJ 9.8.1 — pyproj-LICENSE, pyproj-LICENSE_proj and
  _internal/pyproj/proj_dir/share/proj/copyright. See also the nlohmann JSON
  notice (Copyright © 2013–2026 Niels Lohmann and contributors, MIT), curl-COPYING.txt (curl 8.19.0),
  tiff-LICENSE.md (libtiff 4.7.1), libjpeg-turbo-* (3.1.4.1), zlib-LICENSE.txt
  (1.3.1), xz-utils-* (liblzma 5.8.3) and SQLite 3.53.0 (public domain).
  RF-mapper restores the PROJ DLL import of msvcp140.dll to its standard system name
  and updates the PE checksum. No PROJ algorithm changes were made.
* certifi 2026.11.20 — Mozilla certificate bundle, MPL 2.0. See certifi-LICENSE
  and MPL-2.0.txt. The unmodified source is included in the library source archive.
* The MIT-licensed Windows launcher uses the system .NET Framework to check
  Microsoft Visual C++ v14 x64 before starting the editor. If necessary, users
  can obtain the installer directly from Microsoft or supply a local copy. Microsoft
  runtime binaries are excluded from the public offline ZIP. The private local-full
  build is excluded from publication. See PRIVATE.txt in that build.

## Maintaining the release

Publish all three ZIPs and SHA256SUMS.txt together, with windows/RELEASE.md
as the release description. Keep both source downloads freely available for
as long as the executable is offered. Do not upload the private build or an
older ZIP that includes Microsoft binaries. Recheck notices and corresponding
sources whenever dependency versions or the native inventory change.
