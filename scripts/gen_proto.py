"""Erzeugt die Python-Stubs aus proto/ nach src/verse_cockpit/gen/.

Läuft unter Linux, macOS und Windows mit dem Python der virtuellen Umgebung:
    .venv/bin/python scripts/gen_proto.py          (Linux/macOS)
    .venv\\Scripts\\python scripts\\gen_proto.py      (Windows)
Braucht grpcio-tools (pip install grpcio-tools).
"""

import os
import shutil
import sys
from importlib import resources
from pathlib import Path

try:
    from grpc_tools import protoc
except ImportError:
    sys.exit("grpcio-tools fehlt: zuerst `pip install grpcio-tools` in der virtuellen Umgebung ausführen.")

ROOT = Path(__file__).resolve().parents[1]
PROTO = ROOT / "proto"
OUT = ROOT / "src" / "verse_cockpit" / "gen"
FILES = ["sc/game/telemetry/v1/api.proto", "sc/game/telemetry/v1/types.proto"]


def main() -> int:
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    well_known = resources.files("grpc_tools") / "_proto"  # google/protobuf/*.proto, wie bei `python -m grpc_tools.protoc`
    # Relative Pfade ab proto/: protoc ordnet die Dateien dann auch unter Windows sicher dem Include-Pfad zu
    os.chdir(PROTO)
    args = [
        "protoc",
        "-I.",
        f"-I{well_known}",
        f"--python_out={OUT}",
        f"--pyi_out={OUT}",
        f"--grpc_python_out={OUT}",
        *FILES,
    ]
    code = protoc.main(args)
    if code != 0:
        print(f"protoc ist mit Code {code} fehlgeschlagen", file=sys.stderr)
        return code
    print(f"Stubs erzeugt in {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
