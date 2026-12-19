"""Schneidet den Telemetrie-Stream als JSON Lines mit (eine Zeile pro Frame).

Die Datei kann mit `verse-cockpit mock --replay DATEI` wieder abgespielt werden.
Mitschnitte bleiben lokal (Lizenz §5) – nicht weitergeben, sie enthalten u. a. Spielername und UEC.
"""

import asyncio
import json
import time
from pathlib import Path

from .client import TelemetryClient
from .proto import frame_to_dict


async def record(client: TelemetryClient, out: Path, seconds: float | None) -> int:
    count = 0
    deadline = time.monotonic() + seconds if seconds else None
    out.parent.mkdir(parents=True, exist_ok=True)

    def on_status(state: str, detail: str, code: str = "") -> None:
        print(f"[record] {state}: {detail}")

    with out.open("w", encoding="utf-8") as fh:
        try:
            async for frame in client.frames(on_status=on_status):
                fh.write(json.dumps(frame_to_dict(frame), ensure_ascii=False) + "\n")
                count += 1
                if count % 100 == 0:
                    print(f"[record] {count} Frames")
                if deadline and time.monotonic() >= deadline:
                    break
        except asyncio.CancelledError:
            pass
    print(f"[record] {count} Frames nach {out} geschrieben")
    return count
