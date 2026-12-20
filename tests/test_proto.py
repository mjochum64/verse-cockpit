"""Umwandlung von Frames in JSON und zurück (Mitschnitt und Replay)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

if not (Path(__file__).parents[1] / "src/verse_cockpit/gen").is_dir():
    pytest.skip("Python-Stubs fehlen: zuerst `python scripts/gen_proto.py` ausführen", allow_module_level=True)

from verse_cockpit import proto  # noqa: E402


def test_replay_accepts_float_max_from_the_game():
    # Im All meldet das Spiel als Radarhöhe den größten float32-Wert; im JSON steht er als 3.4028235e+38.
    f = proto.api_pb2.TelemetryStreamResponse()
    f.vehicle.state.flight.instruments.radar_altitude = 3.4028234663852886e38
    line = json.dumps(proto.frame_to_dict(f))
    assert "3.4028235e+38" in line
    back = proto.dict_to_frame(json.loads(line))
    assert back.vehicle.state.flight.instruments.radar_altitude == pytest.approx(3.4028234663852886e38)
