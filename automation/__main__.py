"""Expose V1 diagnostics to a local agent through a single JSON reply."""

import argparse
from http.client import HTTPException
import json

from . import agent
from ._adb import AdbError, DeviceUnavailable


class Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse normally includes rejected arguments, which may contain identifiers.
        raise agent.ExperimentError("invalid_arguments")


def dispatch():
    cli = Parser(prog="python -m automation", description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    commands.add_parser("cases", help="List available V1 question IDs")
    probe = commands.add_parser("probe", help="Check a server without sending a prompt")
    run = commands.add_parser("run", help="Repeat the first turn of one V1 question")
    for command in (probe, run):
        command.add_argument("target", choices=agent.TARGETS)
    run.add_argument("--question-id", type=int, required=True)
    run.add_argument("--repeat", type=int, default=1)
    run.add_argument("--max-tokens", type=int, default=32)
    args = cli.parse_args()
    if args.action == "cases":
        return agent.cases()
    if args.action == "probe":
        return agent.probe(args.target)
    return agent.run(args.target, args.question_id, args.repeat, args.max_tokens)


def main() -> int:
    try:
        result = dispatch()
    except agent.ExperimentError as error:
        code = str(error)
    except TimeoutError:
        code = "timeout"
    except DeviceUnavailable:
        code = "device_not_ready"
    except (AdbError, RuntimeError, OSError, HTTPException):
        code = "transport_error"
    except KeyboardInterrupt:
        code = "interrupted"
    else:
        print(json.dumps({"version": 1, "ok": True, **result}))
        return 0
    print(json.dumps({"version": 1, "ok": False, "error": code}))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
