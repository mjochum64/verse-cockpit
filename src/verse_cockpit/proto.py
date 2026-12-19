"""Importiert die generierten Protobuf-/gRPC-Module (siehe scripts/gen_proto.py)."""

import sys
from pathlib import Path

from google.protobuf import json_format

_GEN = Path(__file__).parent / "gen"
if not (_GEN / "sc").is_dir():
    raise ImportError(f"Generierte Stubs fehlen in {_GEN}. Zuerst `python scripts/gen_proto.py` mit dem Python der virtuellen Umgebung ausführen.")
if str(_GEN) not in sys.path:
    sys.path.insert(0, str(_GEN))

from sc.game.telemetry.v1 import api_pb2, api_pb2_grpc, types_pb2  # noqa: E402

__all__ = ["api_pb2", "api_pb2_grpc", "types_pb2", "frame_to_dict", "dict_to_frame"]


def frame_to_dict(msg) -> dict:
    """Protobuf-Nachricht → dict mit Original-Feldnamen; Felder ohne Presence immer enthalten."""
    return json_format.MessageToDict(
        msg,
        preserving_proto_field_name=True,
        always_print_fields_with_no_presence=True,
    )


def dict_to_frame(d: dict) -> "api_pb2.TelemetryStreamResponse":
    return json_format.ParseDict(d, api_pb2.TelemetryStreamResponse(), ignore_unknown_fields=True)
