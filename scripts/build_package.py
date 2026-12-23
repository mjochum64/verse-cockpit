"""Baut das Programm als Ordner mit allem Nötigen (Python, gRPC, Stubs, Panel) und packt ihn als Archiv.

    python scripts/build_package.py

Braucht grpcio-tools und pyinstaller (pip install -e ".[package]"). Ergebnis in dist/:
verse-cockpit-<Version>-windows-x64.zip bzw. verse-cockpit-<Version>-linux-x64.tar.gz
"""

import platform
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "verse_cockpit"
DIST = ROOT / "dist"
SEP = ";" if sys.platform == "win32" else ":"  # Trennzeichen von --add-data


def main() -> int:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    subprocess.run([sys.executable, str(ROOT / "scripts" / "gen_proto.py")], check=True)
    shutil.rmtree(DIST / "verse-cockpit", ignore_errors=True)
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--console",
        "--name", "verse-cockpit",
        "--distpath", str(DIST), "--workpath", str(ROOT / "build"), "--specpath", str(ROOT / "build"),
        "--paths", str(SRC / "gen"),  # die Stubs werden so als normale Module eingebaut
        "--hidden-import", "sc.game.telemetry.v1.api_pb2",
        "--hidden-import", "sc.game.telemetry.v1.api_pb2_grpc",
        "--hidden-import", "sc.game.telemetry.v1.types_pb2",
        "--add-data", f"{SRC / 'panel' / 'static'}{SEP}verse_cockpit/panel/static",
        "--add-data", f"{ROOT / 'config' / 'panel.toml'}{SEP}config",
        "--add-data", f"{ROOT / 'LICENSE'}{SEP}.",
        str(ROOT / "packaging" / "entry.py"),
    ], check=True, cwd=ROOT)
    system = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    if system == "linux":
        # Starter für den Dateimanager: öffnet das Programm in einem Terminal, damit PIN und Meldungen sichtbar sind
        launcher = DIST / "verse-cockpit" / "verse-cockpit.desktop"
        shutil.copyfile(ROOT / "packaging" / "verse-cockpit.desktop", launcher)
        launcher.chmod(0o755)  # KDE startet nur ausführbare .desktop-Dateien ohne Rückfrage
    machine = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine().lower(), platform.machine().lower())
    name = f"verse-cockpit-{version}-{system}-{machine}"
    fmt = "zip" if system == "windows" else "gztar"
    archive = shutil.make_archive(str(DIST / name), fmt, root_dir=DIST, base_dir="verse-cockpit")
    print(f"Paket: {archive}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
