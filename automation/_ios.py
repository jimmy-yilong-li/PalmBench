"""Connect only to the selected USB device via the local Apple usbmuxd service."""

from __future__ import annotations

import math
import plistlib
import re
import socket
import struct
import time
from typing import Any

_USBMUXD = "/var/run/usbmuxd"
_HEADER = struct.Struct("<4I")
_MAX_PACKET = 1024 * 1024
_CONNECTION_REFUSED = 3


def _udid(serial: str) -> str:
    # libusbmuxd's sanitize_udid inserts the separator on recent phones.
    if re.fullmatch(r"[0-9A-Fa-f]{24}", serial):
        return serial[:8] + "-" + serial[8:]
    return serial


class USBMux:
    """One budget for discovery, mux requests and waiting for the app to listen."""

    def __init__(self, timeout_s: float) -> None:
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError("timeout must be positive and finite")
        self.deadline = time.monotonic() + timeout_s

    def remaining(self) -> float:
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("timed out connecting to the iOS app or usbmuxd")
        return left

    def _read(self, stream: socket.socket, count: int) -> bytes:
        # Never read past the Connect acknowledgement into the application stream.
        data = bytearray()
        while len(data) < count:
            stream.settimeout(min(self.remaining(), 0.1))
            try:
                chunk = stream.recv(count - len(data))
            except TimeoutError:
                continue
            if not chunk:
                raise RuntimeError("usbmuxd closed an incomplete reply")
            data.extend(chunk)
        return bytes(data)

    def _request(self, stream: socket.socket, command: str, **fields: int) -> dict[str, Any]:
        # See libimobiledevice/libusbmuxd, include/usbmuxd-proto.h and
        # src/libusbmuxd.c (create_plist_message and send_connect_packet).
        # There is one request per connection, hence a fixed tag.
        body = plistlib.dumps({
            "MessageType": command, "ProgName": "PalmBench",
            "ClientVersionString": "PalmBench", "kLibUSBMuxVersion": 3, **fields,
        })
        stream.settimeout(self.remaining())
        stream.connect(_USBMUXD)
        stream.settimeout(self.remaining())
        stream.sendall(_HEADER.pack(_HEADER.size + len(body), 1, 8, 1) + body)
        size, version, kind, tag = _HEADER.unpack(self._read(stream, _HEADER.size))
        if (version, kind, tag) != (1, 8, 1) or not _HEADER.size < size <= _MAX_PACKET:
            raise RuntimeError(f"invalid usbmuxd {command} reply header")
        payload = self._read(stream, size - _HEADER.size)
        try:
            reply = plistlib.loads(payload)
        except Exception as error:
            raise RuntimeError(f"invalid usbmuxd {command} property list") from error
        if not isinstance(reply, dict):
            raise RuntimeError(f"invalid usbmuxd {command} reply")
        return reply

    def devices(self) -> dict[str, int]:
        with socket.socket(socket.AF_UNIX) as stream:
            reply = self._request(stream, "ListDevices")
        if not isinstance(reply.get("DeviceList"), list) or "Number" in reply:
            raise RuntimeError("usbmuxd did not return a device list")
        devices: dict[str, int] = {}
        device_ids: set[int] = set()
        for item in reply["DeviceList"]:
            if not isinstance(item, dict) or not isinstance(item.get("Properties"), dict):
                raise RuntimeError("invalid usbmuxd device record")
            props = item["Properties"]
            if not isinstance(props.get("ConnectionType"), str):
                raise RuntimeError("invalid usbmuxd connection type")
            if props.get("ConnectionType") != "USB":
                continue
            serial = props.get("SerialNumber")
            device_id = item.get("DeviceID", props.get("DeviceID"))
            reported_id = props.get("DeviceID", device_id)
            if (not isinstance(serial, str) or not serial.strip()
                    or type(device_id) is not int or not 0 < device_id <= 0xFFFFFFFF
                    or type(reported_id) is not int or reported_id != device_id):
                raise RuntimeError("invalid usbmuxd USB device identity")
            serial = _udid(serial)
            if serial in devices or device_id in device_ids:
                raise RuntimeError("ambiguous usbmuxd USB device identity")
            devices[serial] = device_id
            device_ids.add(device_id)
        self.remaining()
        return devices

    def _try_connect(self, stream: socket.socket, device_id: int, port: int) -> bool:
        reply = self._request(stream, "Connect", DeviceID=device_id, PortNumber=socket.htons(port))
        code = reply.get("Number")
        if reply.get("MessageType") != "Result" or type(code) is not int:
            raise RuntimeError("invalid usbmuxd Connect result")
        if code == _CONNECTION_REFUSED:
            return False
        if code:
            raise RuntimeError(f"usbmuxd Connect failed (status {code})")
        return True

    def connect(self, serial: str, port: int) -> socket.socket:
        if type(port) is not int or not 1 <= port <= 65535:
            raise ValueError("iOS listener port must be in 1..65535")
        while True:
            device_id = self.devices().get(_udid(serial))
            if device_id is None:
                raise RuntimeError("selected USB device is not attached")
            stream = socket.socket(socket.AF_UNIX)
            try:
                if self._try_connect(stream, device_id, port):
                    self.remaining()
                    return stream
            except BaseException:
                stream.close()
                raise
            stream.close()
            time.sleep(min(self.remaining(), 0.05))
