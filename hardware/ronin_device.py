"""Windows HIDAPI transport for the wired EvoFox Ronin TKL.

The transport is deliberately restricted to the vendor HID collection for
VID 320F / PID 5055. Read operations are used during connection; device writes
are only performed from explicit Apply or Save actions in the UI.
"""

from __future__ import annotations

from dataclasses import dataclass
import threading
import time
from typing import Any

from . import colors, keymap, macros, protocol

VID = 0x320F
PID = 0x5055
USAGE_PAGE = 0xFF1C
USAGE = 0x0092
INTERFACE = 1
REPORT_SIZE = 64
REPLY_TIMEOUT_MS = 1000


class DeviceError(RuntimeError):
    """The keyboard could not be opened or did not answer a HID request."""


@dataclass(frozen=True)
class Candidate:
    path: Any
    product: str
    manufacturer: str
    serial: str
    interface_number: int
    usage_page: int
    usage: int

    @classmethod
    def from_hid_info(cls, info: dict) -> "Candidate":
        return cls(
            path=info["path"],
            product=str(info.get("product_string") or "EvoFox Ronin TKL Wired"),
            manufacturer=str(info.get("manufacturer_string") or "Evision"),
            serial=str(info.get("serial_number") or ""),
            interface_number=int(info.get("interface_number", -1)),
            usage_page=int(info.get("usage_page", 0)),
            usage=int(info.get("usage", 0)),
        )


def enumerate_devices() -> list[Candidate]:
    """Return only the Ronin vendor interface, excluding its typing interface."""
    try:
        import hid
    except ImportError as exc:
        raise DeviceError("HIDAPI is missing. Install the app requirements first.") from exc

    result = []
    for info in hid.enumerate(VID, PID):
        try:
            item = Candidate.from_hid_info(info)
        except (KeyError, TypeError, ValueError):
            continue
        if item.path is None:
            continue
        if item.usage_page != USAGE_PAGE or item.usage != USAGE:
            continue
        if item.interface_number not in (-1, INTERFACE):
            continue
        result.append(item)
    return result


class RoninDevice:
    """A single opened HID interface with serialized request/reply frames."""

    def __init__(self, candidate: Candidate):
        try:
            import hid
            self._hid = hid.device()
            self._hid.open_path(candidate.path)
        except Exception as exc:
            raise DeviceError(f"Could not open the Ronin control interface: {exc}") from exc
        self.candidate = candidate
        self._lock = threading.Lock()
        self._closed = False

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._hid.close()
        except Exception:
            pass

    def __enter__(self) -> "RoninDevice":
        return self

    def __exit__(self, *_args) -> None:
        self.close()

    def transact(self, frame: bytes) -> bytes:
        if self._closed:
            raise DeviceError("The keyboard connection is closed.")
        if len(frame) != REPORT_SIZE:
            raise protocol.ProtocolError("HID frame must be exactly 64 bytes")
        with self._lock:
            try:
                written = self._hid.write(frame)
            except Exception as exc:
                raise DeviceError(f"Could not send a request to the keyboard: {exc}") from exc
            if written <= 0:
                raise DeviceError("Windows did not accept the keyboard request.")

            deadline = time.monotonic() + REPLY_TIMEOUT_MS / 1000
            while time.monotonic() < deadline:
                remaining_ms = max(1, int((deadline - time.monotonic()) * 1000))
                try:
                    reply = self._hid.read(REPORT_SIZE, remaining_ms)
                except Exception as exc:
                    raise DeviceError(f"Could not read the keyboard reply: {exc}") from exc
                if not reply:
                    break
                reply = bytes(reply)
                if protocol.reply_matches(frame, reply):
                    return reply
            raise DeviceError("The keyboard did not answer. Check the USB cable and close other control software.")

    def _read_block(self, requests: list[tuple[bytes, int]]) -> bytes:
        block = bytearray()
        for frame, size in requests:
            reply = self.transact(frame)
            chunk = protocol.reply_payload(reply, size)
            if len(chunk) != size:
                raise DeviceError("The keyboard returned an incomplete settings block.")
            block.extend(chunk)
        return bytes(block)

    def read_settings(self) -> protocol.Settings:
        return protocol.Settings.from_bytes(self._read_block(protocol.read_settings_frames()))

    def read_key_table(self) -> keymap.KeyTable:
        return keymap.KeyTable(self._read_block(keymap.read_frames()))

    def read_key_colors(self) -> colors.KeyColors:
        return colors.KeyColors(self._read_block(colors.read_frames()))

    def apply_settings(self, settings: protocol.Settings) -> None:
        for frame in protocol.write_settings_frames(settings):
            self.transact(frame)

    def apply_key_colors(self, key_colors: colors.KeyColors) -> None:
        for frame in colors.write_frames(key_colors):
            self.transact(frame)

    def apply_key_table(self, table: keymap.KeyTable, macro_list: list[macros.Macro]) -> None:
        if table.macro_slots() and macro_list:
            self.apply_macros(macro_list)
        for frame in keymap.write_frames(table):
            self.transact(frame)

    def apply_macros(self, macro_list: list[macros.Macro]) -> None:
        """Write the local macro block without changing key assignments."""
        for frame in macros.write_frames(macro_list):
            self.transact(frame)

    def read_snapshot(self) -> tuple[protocol.Settings, keymap.KeyTable, colors.KeyColors]:
        """Read current device state without changing it."""
        settings = self.read_settings()
        table = self.read_key_table()
        key_colors = self.read_key_colors()
        return settings, table, key_colors

