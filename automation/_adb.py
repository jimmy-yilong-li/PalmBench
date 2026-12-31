"""Bind and remove a temporary ADB forward for one selected device."""

from __future__ import annotations

import math
import re
import socket
import subprocess
import time


class AdbError(Exception):
    pass


class DeviceUnavailable(AdbError):
    pass


# adb's own transport-level messages, anchored at line start so that remote
# command output merely mentioning them is not misclassified.
_DISCONNECTED = re.compile(
    r"^(adb: )?(error: )?(failed to get feature set: )?"
    r"(device '.*' not found|device offline|device still (connecting|authorizing)|no devices/emulators found)",
    re.MULTILINE,
)
_UNAUTHORIZED = re.compile(r"^(adb: )?(error: )?device unauthorized", re.MULTILINE)

# Cleanup still needs to run when the startup deadline has expired.
_FORWARD_CLEANUP_S = 2.0


def _forward_remaining(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("adb forward timed out")
    return remaining


class Adb:
    def __init__(self, serial: str) -> None:
        self.serial = serial

    def _run(self, *args: str, timeout_s: float) -> subprocess.CompletedProcess[str]:
        # Isolate the client from terminal signals so interrupted setup can be reconciled.
        try:
            result = subprocess.run(
                ["adb", "-s", self.serial, *args], stdin=subprocess.DEVNULL,
                capture_output=True, timeout=timeout_s, start_new_session=True,
                encoding="utf-8", errors="replace",
            )
        except subprocess.TimeoutExpired as error:
            raise TimeoutError("adb timed out") from error
        if _DISCONNECTED.search(result.stderr) or _UNAUTHORIZED.search(result.stderr):
            raise DeviceUnavailable("selected device is unavailable")
        return result

    def get_state(self) -> str:
        res = self._run("get-state", timeout_s=15)
        if res.returncode != 0:
            raise AdbError("cannot read device state")
        return res.stdout.strip()

    def forward(self, device_port: int, timeout_s: float = 15) -> int:
        """Choose the local endpoint before invoking adb so an interrupted create is attributable."""
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError("forward timeout must be positive and finite")
        deadline = time.monotonic() + min(timeout_s, 15)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            host_port = listener.getsockname()[1]
        # Someone may have taken the port after bind. Never replace their listener.
        args = ("forward", "--no-rebind", f"tcp:{host_port}", f"tcp:{device_port}")
        remaining = _forward_remaining(deadline)
        try:
            res = self._run(*args, timeout_s=remaining)
            if res.returncode == 0:
                # adb may omit the resolved port when asked for an explicit endpoint.
                reply = res.stdout.strip()
                if reply and reply != str(host_port):
                    raise AdbError("unexpected adb port")
                if not self._forward_exists(host_port, device_port, _forward_remaining(deadline)):
                    raise AdbError(f"adb forward did not install tcp:{host_port} to tcp:{device_port}")
                _forward_remaining(deadline)
                return host_port
        except DeviceUnavailable as error:
            # The device may have been replaced. A failed transport cannot establish ownership.
            error.add_note(f"cannot confirm forward tcp:{host_port} to tcp:{device_port}")
            raise
        except BaseException as error:
            try:
                self.remove_forward(host_port, device_port)
            except BaseException as cleanup_error:
                error.add_note(f"forward tcp:{host_port} to tcp:{device_port} may remain: {cleanup_error!r}")
            raise
        # An explicit refusal (including --no-rebind) never gives us ownership.
        raise AdbError("adb refused to create the forward")

    def _forward_exists(self, host_port: int, device_port: int, timeout_s: float) -> bool:
        res = self._run("forward", "--list", timeout_s=timeout_s)
        if res.returncode != 0:
            raise AdbError("cannot inspect adb forwards")
        found = False
        for line in res.stdout.splitlines():
            if not line.strip():
                continue
            fields = line.split(maxsplit=2)  # SERIAL LOCAL REMOTE, for every device
            if len(fields) != 3 or ":" not in fields[1] or ":" not in fields[2]:
                raise AdbError("invalid adb forward list")
            if fields[1] == f"tcp:{host_port}":
                if found or fields != [self.serial, f"tcp:{host_port}", f"tcp:{device_port}"]:
                    raise AdbError(f"cannot establish ownership of tcp:{host_port}")
                found = True
        return found

    def remove_forward(self, host_port: int, device_port: int) -> None:
        # adb removes by local endpoint alone, even when invoked with -s SERIAL.
        if not self._forward_exists(host_port, device_port, _FORWARD_CLEANUP_S):
            return
        res = self._run("forward", "--remove", f"tcp:{host_port}", timeout_s=_FORWARD_CLEANUP_S)
        if res.returncode != 0:
            raise AdbError("cannot remove adb forward")
