"""Importiert die generierten Protobuf-/gRPC-Module (siehe scripts/gen_proto.py)."""

import sys
from pathlib import Path

from google.protobuf import json_format

_GEN = Path(__file__).parent / "gen"
if _GEN.is_dir() and str(_GEN) not in sys.path:
    sys.path.insert(0, str(_GEN))

try:  # im gepackten Programm sind die Stubs bereits eingebaut, ein gen-Ordner fehlt dort
    from sc.game.telemetry.v1 import api_pb2, api_pb2_grpc, types_pb2  # noqa: E402
except ImportError as err:
    raise ImportError(f"Generierte Stubs fehlen in {_GEN}. Zuerst `python scripts/gen_proto.py` mit dem Python der "
                      "virtuellen Umgebung ausführen.") from err

__all__ = ["api_pb2", "api_pb2_grpc", "types_pb2", "frame_to_dict", "dict_to_frame"]


def frame_to_dict(msg) -> dict:
    """Protobuf-Nachricht → dict mit Original-Feldnamen; Felder ohne Presence immer enthalten."""
    return json_format.MessageToDict(
        msg,
        preserving_proto_field_name=True,
        always_print_fields_with_no_presence=True,
    )


FLOAT_MAX = 3.4028234663852886e38


def _clamp_floats(o):
    """Der größte float32-Wert (z. B. Radarhöhe im All) steht als 3.4028235e+38 im JSON und liegt damit knapp über
    dem Bereich, den ParseDict annimmt. Solche Werte auf den Maximalwert begrenzen."""
    if isinstance(o, dict):
        return {k: _clamp_floats(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_clamp_floats(v) for v in o]
    if isinstance(o, float) and abs(o) > FLOAT_MAX:
        return FLOAT_MAX if o > 0 else -FLOAT_MAX
    return o


def dict_to_frame(d: dict) -> "api_pb2.TelemetryStreamResponse":
    return json_format.ParseDict(_clamp_floats(d), api_pb2.TelemetryStreamResponse(), ignore_unknown_fields=True)
