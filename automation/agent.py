"""One operation per invocation. Only the host operator selects devices and ports."""

from contextlib import closing, contextmanager
from http.client import HTTPConnection
import json
import os
from pathlib import Path
from time import perf_counter_ns

from ._adb import Adb
from ._ios import USBMux

QUESTIONS = Path(__file__).resolve().parents[1] / "dataset" / "exact_match" / "question.jsonl"
TARGETS = ("android", "ios", "host")
MAX_RESPONSE = 1 << 20


class ExperimentError(Exception):
    """A short error code suitable for the caller. Never include device or server text."""


def _questions() -> dict[int, str]:
    """Read only the first user turn of each existing V1 question."""
    prompts = {}
    try:
        with QUESTIONS.open(encoding="utf-8") as rows:
            for line in rows:
                row = json.loads(line)
                key, turns = row["question_id"], row["turns"]
                if (type(key) is not int or key in prompts or not isinstance(turns, list)
                        or not turns or not isinstance(turns[0], str) or not turns[0].strip()):
                    raise ExperimentError("invalid_dataset")
                prompts[key] = turns[0]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ExperimentError("invalid_dataset") from error
    if not prompts:
        raise ExperimentError("invalid_dataset")
    return prompts


def cases() -> dict:
    return {"question_ids": sorted(_questions())}


def _binding(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ExperimentError("missing_device")
    return value


@contextmanager
def _endpoint(target: str):
    """Yield a connection factory. One ADB mapping covers the entire batch."""
    try:
        port = int(os.environ.get("PALMBENCH_PORT", "8080"))
    except ValueError as error:
        raise ExperimentError("invalid_port") from error
    if not 1 <= port <= 65535:
        raise ExperimentError("invalid_port")
    if target == "ios":
        udid = _binding("IOS_UDID")

        def usb():
            connection = HTTPConnection("127.0.0.1", port, timeout=60)
            connection.auto_open = False  # A closed USB stream must never fall back to the host.
            connection.sock = USBMux(timeout_s=5).connect(udid, port)
            return connection

        yield usb
    elif target == "android":
        adb = Adb(_binding("ANDROID_SERIAL"))
        if adb.get_state() != "device":
            raise ExperimentError("device_not_ready")
        local = adb.forward(port)
        try:
            yield lambda: HTTPConnection("127.0.0.1", local, timeout=60)
        except BaseException as error:
            try:
                adb.remove_forward(local, port)
            except BaseException:
                error.add_note("Could not confirm ADB cleanup. Check adb forward --list locally.")
            raise
        else:
            adb.remove_forward(local, port)
    elif target == "host":
        yield lambda: HTTPConnection("127.0.0.1", port, timeout=60)
    else:
        raise ExperimentError("invalid_target")


def _request(connect, payload: bytes | None = None) -> tuple[dict, float]:
    with closing(connect()) as connection:
        if connection.sock is None:
            connection.connect()
        connection.sock.settimeout(connection.timeout)
        start = perf_counter_ns()
        if payload is None:
            connection.request("GET", "/health")
        else:
            connection.request("POST", "/completion", payload, {"Content-Type": "application/json"})
        with connection.getresponse() as response:
            if response.status != 200:
                raise ExperimentError("server_error")
            data = response.read(MAX_RESPONSE + 1)
            elapsed_ms = (perf_counter_ns() - start) / 1_000_000
            if len(data) > MAX_RESPONSE or response.length:
                raise ExperimentError("invalid_response")
    try:
        body = json.loads(data)
    except (ValueError, RecursionError) as error:
        raise ExperimentError("invalid_response") from error
    if not isinstance(body, dict) or "error" in body:
        raise ExperimentError("invalid_response")
    return body, elapsed_ms


def probe(target: str) -> dict:
    """Test the selected server without starting inference."""
    with _endpoint(target) as connect:
        health, _ = _request(connect)
        if health.get("status") != "ok":
            raise ExperimentError("server_not_ready")
    return {"target": target, "ready": True}


def run(target: str, question_id: int, repeat: int = 1, max_tokens: int = 32) -> dict:
    """Run a first-turn diagnostic. Drop partial batches and never return model text."""
    if (type(repeat) is not int or not 1 <= repeat <= 20
            or type(max_tokens) is not int or not 1 <= max_tokens <= 128):
        raise ExperimentError("invalid_limits")
    prompts = _questions()
    if type(question_id) is not int or question_id not in prompts:
        raise ExperimentError("unknown_question")
    payload = json.dumps({
        "prompt": prompts[question_id], "n_predict": max_tokens,
        "stream": False, "cache_prompt": False, "temperature": 0,
    }).encode()
    samples = []
    with _endpoint(target) as connect:
        for _ in range(repeat):
            body, ms = _request(connect, payload)
            count = body.get("tokens_predicted")
            if (body.get("stop") is not True or body.get("truncated") is not False
                    or type(count) is not int or not 1 <= count <= max_tokens
                    or not isinstance(body.get("content"), str)):
                raise ExperimentError("invalid_completion")
            samples.append({"host_round_trip_ms": ms, "reported_tokens": count})
    return {"target": target, "question_id": question_id, "turn": 1,
            "max_tokens": max_tokens, "samples": samples}
