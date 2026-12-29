"""Package RF-mapper 2.0.0 for Windows with a system-provided MS runtime."""
import argparse
import hashlib
from importlib.metadata import distribution, version
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

import pefile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from package_notices import collect
from iotmap import __version__

NAME = 'RF-mapper-2.0.0'
MS = re.compile(r'(api-ms-win-.*|ucrtbase|vcruntime140(_1)?|msvcp140(_[12]|-[a-f0-9]{32})?)\.dll', re.I)
LOCK = ROOT / 'windows/offline-sources.sha256'


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def sources(folder):
    result = []
    for line in LOCK.read_text(encoding='ascii').splitlines():
        digest, filename = line.split()
        path = folder / filename
        if not path.is_file() or sha(path) != digest:
            raise ValueError(f'Missing or incorrect source: {path}')
        result.append(path)
    return result


def system_runtime(root):
    # delvewheel renames the C++ runtime imported by PROJ. Restore the
    # standard import without changing the layout of its PE sections.
    libs = root / '_internal/pyproj.libs'
    old, = libs.glob('msvcp140-*.dll')
    proj, = libs.glob('proj_9-*.dll')
    with pefile.PE(str(proj)) as pe:
        entry, = [e for e in pe.DIRECTORY_ENTRY_IMPORT if e.dll == old.name.encode()]
        offset = pe.get_offset_from_rva(entry.struct.Name)
        patched = bytearray(proj.read_bytes())
        if patched[offset:offset+len(entry.dll)] != entry.dll:
            raise ValueError('Unexpected PROJ import table')
        patched[offset:offset+len(entry.dll)] = b'msvcp140.dll'.ljust(len(entry.dll), b'\0')
    with pefile.PE(data=bytes(patched)) as pe:
        if b'msvcp140.dll' not in [e.dll for e in pe.DIRECTORY_ENTRY_IMPORT]:
            raise ValueError('PROJ import check failed')
        pe.OPTIONAL_HEADER.CheckSum = pe.generate_checksum()
        data = pe.write()
    with pefile.PE(data=data) as pe:
        if not pe.verify_checksum():
            raise ValueError('Invalid PE checksum')
    proj.write_bytes(data)
    for dll in (root / '_internal').rglob('*.dll'):
        if MS.fullmatch(dll.name):
            dll.unlink()
        elif old.name.encode() in dll.read_bytes().lower():
            raise ValueError(f'Remaining private CRT import in {dll}')


def add_launcher(app):
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    options = [compiler, "/nologo", "/codepage:65001", "/optimize+", "/platform:x64"]
    launcher = Path("windows/RuntimeLauncher.cs")
    test = app.parent / "RuntimeCheck.exe"
    subprocess.run([*options, "/main:RuntimeCheck", f"/out:{test}", launcher,
                    Path("windows/RuntimeCheck.cs")], check=True)
    subprocess.run([test], check=True, timeout=30)
    entry = app / "RF-mapper.exe"
    entry.rename(app / "RF-mapper-editor.exe")
    subprocess.run([*options, "/target:winexe", r"/win32icon:iotmap\icon.ico",
                    f"/out:{entry}", launcher], check=True)


def archive(path, files):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        for file, dest in files:
            z.write(file, NAME / dest)
    with zipfile.ZipFile(path) as z:
        if z.testzip() or len(set(z.namelist())) != len(z.namelist()):
            raise ValueError(path)


def main():
    os.chdir(ROOT)
    parser = argparse.ArgumentParser()
    parser.add_argument('--sources', type=Path, default=Path('build/offline-input'))
    parser.add_argument('--prepared', type=Path, help='Existing clean PyInstaller onedir output')
    parser.add_argument('--local-full', action='store_true', help='Keep original Microsoft DLLs for private use only')
    args = parser.parse_args()
    if NAME != 'RF-mapper-' + __version__ or sys.version_info[:3] != (3, 14, 4):
        raise ValueError('Review the runtime license inventory for this build')
    for line in Path('windows/offline-requirements.txt').read_text().splitlines():
        package, expected = line.split('==')
        if version(package) != expected:
            raise ValueError(line)
    deps = sources(args.sources)
    work = Path('build/offline')
    if not args.prepared:
        subprocess.run([sys.executable, '-m', 'PyInstaller', '--name', 'RF-mapper',
                        '--onedir', '--windowed', '--noupx', '--icon', str(ROOT/'iotmap/icon.ico'),
                        '--add-data', str(ROOT/'iotmap/icon.ico')+':iotmap',
                        '--add-data', str(ROOT/'iotmap/web')+':iotmap/web',
                        '--specpath', str(work), '--workpath', str(work/'work'),
                        '--distpath', str(work/'dist'), '--noconfirm', 'main.py'], check=True)
    raw = args.prepared or work/'dist/RF-mapper'
    variant = 'local-full' if args.local_full else 'offline'
    target = Path('dist') / ('private' if args.local_full else 'github-offline') / NAME
    stage = work / (variant + '-' + os.urandom(4).hex())
    app = stage / NAME
    shutil.copytree(raw, app)
    collect(app)
    if args.local_full:
        shutil.copyfile('windows/PRIVATE.txt', app/'PRIVATE.txt')
    else:
        system_runtime(app)
        add_launcher(app)
    actual = {p.relative_to(app).as_posix(): sha(p) for p in app.rglob('*') if p.is_file()}
    if not args.local_full:
        expected = dict(line.split('  ',1)[::-1] for line in Path('windows/runtime-files.sha256').read_text().splitlines())
        native = {n:h for n,h in actual.items() if n.lower().endswith(('.dll','.pyd'))}
        if native != expected:
            raise ValueError('Native dependencies changed. Review licenses before distribution.')
    (app/'licenses/files.sha256').write_text(''.join(f'{h}  {n}\n' for n,h in sorted(actual.items())),encoding='utf8')
    binary = stage / f'{NAME}-windows-x64-{variant}.zip'
    archive(binary, ((app/n, Path(n)) for n in sorted([*actual,'licenses/files.sha256'])))
    if args.local_full:
        target.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(binary,target/binary.name)
        print(target)
        return
    code = [Path(n) for n in ('LICENSE','THIRD_PARTY.md','README.md','README.cs.md','main.py',
            'requirements.txt','package_notices.py','sestavit-2.0.0.cmd','iotmap/icon.ico','iotmap/icon.svg',
            'windows/offline.py','windows/offline-sources.sha256','windows/offline-requirements.txt',
            'windows/RuntimeLauncher.cs','windows/RuntimeCheck.cs',
            'windows/PRIVATE.txt','windows/runtime-files.sha256','windows/RELEASE.md')]
    for pattern in ['iotmap/*.py','iotmap/web/*.js','iotmap/web/map.html','tests/test_*.py','tests/*.test.cjs','licenses/**/*']:
        code.extend(sorted(p for p in Path('.').glob(pattern) if p.is_file()))
    src = stage / f'{NAME}-source.zip'
    archive(src, ((p,p) for p in code))
    libraries = stage / f'{NAME}-library-sources.zip'
    libfiles = [(p, Path(p.name)) for p in deps + [LOCK, Path('THIRD_PARTY.md')]]
    for package, module in [('PySide6-Essentials', 'PySide6'), ('shiboken6', 'shiboken6')]:
        init = Path(module) / '__init__.py'
        libfiles.append((distribution(package).locate_file(init), Path('wheel-sources') / init))
    archive(libraries, libfiles)
    sums = stage/'SHA256SUMS.txt'
    assets = [binary,src,libraries]
    sums.write_text(''.join(f'{sha(p)}  {p.name}\n' for p in assets),encoding='ascii')
    target.mkdir(parents=True,exist_ok=True)
    for p in [*assets, sums, Path('windows/RELEASE.md')]:
        shutil.copyfile(p,target/p.name)
    print(target)


if __name__ == '__main__':
    main()
