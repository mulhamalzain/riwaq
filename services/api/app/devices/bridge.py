"""Local device bridge protocol and FakeDeviceBridge / FakePrinter for dev & tests."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class BridgeCommandResult:
    ok: bool
    message: str
    bytes_sent: int = 0
    weight_grams: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class DeviceBridge(Protocol):
    """Contract for local hardware bridge (WebSocket 127.0.0.1 / FakeDeviceBridge)."""

    def send_raster(
        self, address: str, escpos_bytes: bytes, *, paper_width_mm: int
    ) -> BridgeCommandResult: ...

    def open_drawer(self, address: str) -> BridgeCommandResult: ...

    def read_scale(self, address: str) -> BridgeCommandResult: ...


@dataclass
class FakeDeviceBridge:
    """In-memory deterministic bridge for local dev and automated tests."""

    offline_addresses: set[str] = field(default_factory=set)
    simulated_weight_grams: int = 1250
    sent_rasters: list[tuple[str, int, bytes]] = field(default_factory=list)
    drawer_kicks: list[str] = field(default_factory=list)
    scale_reads: list[tuple[str, int]] = field(default_factory=list)

    def _is_offline(self, address: str) -> bool:
        return address in self.offline_addresses or "offline" in address.lower()

    def send_raster(
        self, address: str, escpos_bytes: bytes, *, paper_width_mm: int
    ) -> BridgeCommandResult:
        if self._is_offline(address):
            return BridgeCommandResult(ok=False, message="offline")
        self.sent_rasters.append((address, paper_width_mm, escpos_bytes))
        return BridgeCommandResult(
            ok=True,
            message="printed",
            bytes_sent=len(escpos_bytes),
            extra={"paper_width_mm": paper_width_mm},
        )

    def open_drawer(self, address: str) -> BridgeCommandResult:
        if self._is_offline(address):
            return BridgeCommandResult(ok=False, message="offline")
        # Standard ESC/POS drawer kick: ESC p m t1 t2 (0x1B 0x70 0x00 0x19 0xFA)
        kick_cmd = b"\x1b\x70\x00\x19\xfa"
        self.drawer_kicks.append(address)
        return BridgeCommandResult(ok=True, message="drawer_opened", bytes_sent=len(kick_cmd))

    def read_scale(self, address: str) -> BridgeCommandResult:
        if self._is_offline(address):
            return BridgeCommandResult(ok=False, message="offline")
        grams = max(0, int(self.simulated_weight_grams))
        self.scale_reads.append((address, grams))
        return BridgeCommandResult(
            ok=True,
            message="scale_read",
            weight_grams=grams,
            extra={"unit": "g"},
        )


_DEFAULT_BRIDGE = FakeDeviceBridge()


def get_device_bridge() -> FakeDeviceBridge:
    return _DEFAULT_BRIDGE
