# V1 experiment automation

An agent or a shell script can list V1 question IDs, check a server and repeat a prompt. You select the device, model and inference server. The caller chooses the next experiment. All three commands use the Python standard library.

## Try it locally

Run from the repository root with Python 3.11 or later. Listing questions needs no server or device.

```sh
python3 -m automation cases
```

For a CPU smoke test, start a trusted local `llama-server` with your own model. Set `MODEL` to the model file in your shell. Leave the server running while you run the next commands in another terminal.

```sh
llama-server --host 127.0.0.1 --port 8080 -m "$MODEL" -ngl 0
```

```sh
python3 -m automation probe host
python3 -m automation run host --question-id 81 --repeat 3 --max-tokens 32
```

## Connect a phone

Start a compatible server **on the selected phone** before running the commands. The client does not install an app, deploy a model or start an inference service. A regular chat app without the HTTP endpoints below cannot serve these requests.

| Target | Local setup | Connection |
|---|---|---|
| `android` | Install Android Platform Tools, authorize debugging and set `ANDROID_SERIAL` to the selected device serial. | A temporary ADB forward to the server on the device. |
| `ios` | On macOS, trust the computer, connect the iPhone by USB and set `IOS_UDID` locally. Keep the server app active. | A wired connection through the system usbmuxd service. |
| `host` | Start the server on this computer. | IPv4 loopback for local diagnostics. |

Set `PALMBENCH_PORT` locally if the server uses a port other than 8080. Phone targets require an explicit device binding. They never switch to the host when a phone is missing. If a session is forcibly terminated, inspect `adb forward --list` locally before restarting.

```sh
python3 -m automation probe android
python3 -m automation run android --question-id 81 --repeat 3
```

```sh
python3 -m automation probe ios
python3 -m automation run ios --question-id 81 --repeat 3
```

## Agent interface

Invoke one command at a time. Read one JSON object from standard output. A successful command returns exit code 0 with `version` equal to 1 and `ok` equal to `true`.

| Command | Inputs | Additional reply fields |
|---|---|---|
| `cases` | None | `question_ids` from the existing [V1 question file](../dataset/exact_match/question.jsonl). |
| `probe` | Target | `target` and `ready`. Checks `GET /health` for HTTP 200 and JSON `{"status":"ok"}`. |
| `run` | Target and `--question-id`. Optional `--repeat` from 1 to 20 and `--max-tokens` from 1 to 128. Defaults are 1 and 32. | `target`, `question_id`, `turn`, `max_tokens` and one entry per repetition in `samples`. |

Each repetition sends the first user turn as a fresh prompt to `POST /completion` with temperature zero, streaming off and prompt caching disabled. The server must report a completed, untruncated response with string content and a positive `tokens_predicted` count within the requested limit. The client applies a 60-second socket timeout and a 1 MiB response limit.

A failed operation returns exit code 1 and a short error code. For example, when a phone has not been selected, the reply is

```json
{"version": 1, "ok": false, "error": "missing_device"}
```

Check device selection on `missing_device` or `device_not_ready`. Check the service on `server_error`, `server_not_ready`, `transport_error` or `timeout`. Inspect the service contract locally on `invalid_response` or `invalid_completion`. A failed batch returns no partial samples. The caller can decide whether to retry.

## Interpret the samples

- `host_round_trip_ms` measures elapsed time on the computer from sending the HTTP request through reading its full response. This includes communication, queuing and generation. Connection setup and JSON parsing are excluded.
- `reported_tokens` comes from the server. The requested maximum may exceed the actual length.
- These diagnostics do not establish on-device inference speed, answer quality or a published PalmBench score. Record model, runtime, hardware, cache conditions and warmup policy separately for comparisons.

The CLI omits prompts, answers, device identifiers and raw tool output. The server still receives the selected prompt and may log it. Use a trusted local service and keep its logs and device settings private.

## Verification

Run `python3 -B -m unittest discover -s tests -v` from the repository root. The tests use local HTTP, a simulated ADB forward table and a simulated USB service. The CPU example was checked with llama.cpp b11960. Physical Android and iPhone runs remain unverified for this interface.
