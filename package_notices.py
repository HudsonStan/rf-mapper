"""Collect notices from the same Python environment that built the Windows app."""
import platform
import shutil
import sys
from importlib.metadata import distribution, version
from pathlib import Path

from pyproj import proj_version_str
from PySide6.QtCore import qVersion


def collect(root):
    source = Path(__file__).resolve().parent
    for name in ("LICENSE", "THIRD_PARTY.md"):
        shutil.copyfile(source / name, root / name)
    target = root / "licenses"
    shutil.copytree(source / "licenses", target, dirs_exist_ok=True)
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", target / "Python.txt")
    versions = [f"Python {platform.python_version()}", f"Qt {qVersion()}", f"PROJ {proj_version_str}"]
    for package in ("PySide6-Essentials", "shiboken6", "pyproj", "certifi", "pyinstaller"):
        versions.append(f"{package} {version(package)}")
        dist = distribution(package)
        for file in dist.files or ():
            if file.name in {"LICENSE", "LICENSE_proj", "COPYING.txt"}:
                shutil.copyfile(dist.locate_file(file), target / f"{package}-{file.name}")
    (target / "versions.txt").write_text("\n".join(versions) + "\n", encoding="utf-8")


if __name__ == "__main__":
    collect(Path(sys.argv[1]))
