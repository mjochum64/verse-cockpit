"""Async-Client für GameTelemetryService mit Passphrase und automatischem Reconnect."""

import asyncio
from collections.abc import AsyncIterator, Callable

import grpc

from .proto import api_pb2, api_pb2_grpc

StatusCallback = Callable[[str, str, str], None]  # (zustand, detail, code) – code: gRPC-Statusname bzw. STREAM_ENDED


class AuthError(Exception):
    """Passphrase fehlt oder wurde vom Spiel abgelehnt. Ein Retry mit derselben Passphrase ist sinnlos."""


def status_name(status: int) -> str:
    """TRIGGER_GAME_ACTION_STATUS_RATE_LIMITED → rate_limited"""
    name = api_pb2.TriggerGameActionStatus.Name(status)
    return name.removeprefix("TRIGGER_GAME_ACTION_STATUS_").lower()


def describe_rpc_error(err: grpc.aio.AioRpcError) -> str:
    code = err.code()
    hints = {
        grpc.StatusCode.UNAUTHENTICATED: "Passphrase fehlt/falsch – neue Passphrase aus den Spieloptionen eintragen (Einrichtung im Browser am Spiel-PC: /setup)",
        grpc.StatusCode.UNAVAILABLE: "Spiel nicht erreichbar (läuft es? Game Telemetry = Yes?) oder noch keine Passphrase",
        grpc.StatusCode.RESOURCE_EXHAUSTED: "zu viele falsche Passphrasen – Spiel sperrt kurz",
    }
    return f"{code.name}: {hints.get(code, err.details() or '')}"


class TelemetryClient:
    def __init__(self, addr: str, passphrase: str, require_passphrase: bool = True):
        if not passphrase and require_passphrase:
            raise AuthError("Passphrase fehlt: telemetry_passphrase in settings.toml oder SC_TELEMETRY_PASSPHRASE setzen")
        self.addr = addr
        self.set_passphrase(passphrase)
        self._channel = grpc.aio.insecure_channel(addr)
        self._stub = api_pb2_grpc.GameTelemetryServiceStub(self._channel)

    @property
    def has_passphrase(self) -> bool:
        return self._metadata is not None

    def set_passphrase(self, passphrase: str) -> None:
        """Neue Passphrase für alle folgenden Aufrufe (z. B. nach der Einrichtung im Browser)."""
        self._metadata = (("authorization", f"Bearer {passphrase}"),) if passphrase else None

    async def close(self) -> None:
        await self._channel.close()

    async def list_actions(self, timeout: float = 5.0) -> list:
        resp = await self._stub.ListTriggerableActions(
            api_pb2.ListTriggerableActionsRequest(), metadata=self._metadata, timeout=timeout
        )
        return list(resp.actions)

    async def trigger(self, action_name: str, hold_ms: int | None = None, timeout: float = 5.0):
        req = api_pb2.TriggerGameActionRequest(action_name=action_name)
        if hold_ms:
            req.hold_ms = hold_ms
        return await self._stub.TriggerGameAction(req, metadata=self._metadata, timeout=timeout)

    async def frames(
        self, on_status: StatusCallback | None = None, reconnect: bool = True
    ) -> AsyncIterator["api_pb2.TelemetryStreamResponse"]:
        """Liefert Frames; verbindet nach Abbrüchen neu (Backoff 0,5–5 s). Bei UNAUTHENTICATED: AuthError."""

        def report(state: str, detail: str = "", code: str = "") -> None:
            if on_status:
                on_status(state, detail, code)

        if not self.has_passphrase:
            raise AuthError("Passphrase fehlt")

        delay = 0.5
        while True:
            report("connecting", self.addr)
            try:
                call = self._stub.TelemetryStream(api_pb2.TelemetryStreamRequest(), metadata=self._metadata)
                connected = False
                async for frame in call:
                    if not connected:
                        connected = True
                        delay = 0.5
                        report("connected", self.addr)
                    yield frame
                report("disconnected", "Stream vom Spiel beendet", "STREAM_ENDED")
            except grpc.aio.AioRpcError as err:
                if err.code() == grpc.StatusCode.UNAUTHENTICATED:
                    report("auth_error", describe_rpc_error(err), err.code().name)
                    raise AuthError(describe_rpc_error(err)) from err
                if err.code() == grpc.StatusCode.RESOURCE_EXHAUSTED:
                    delay = max(delay, 1.5)
                report("disconnected", describe_rpc_error(err), err.code().name)
                if not reconnect:
                    raise
            if not reconnect:
                return
            await asyncio.sleep(delay)
            delay = min(delay * 2, 5.0)
