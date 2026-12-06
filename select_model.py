#!/usr/bin/env python3
"""
OASIOS — Select the Ollama Model
============================================================

Lists the models installed in Ollama, lets you choose one, checks that it can
produce structured JSON, and saves the choice so the whole project uses it.

How "the whole project uses it" works: the choice is written to ``OLLAMA_MODEL``
in the project's ``.env`` file. ``ConfigManager`` maps that variable to
``ollama.model``, so every OllamaClient created without an explicit model picks
it up. Precedence, highest first:

    --model on a script          (this run only)
    OASIOS_OLLAMA__MODEL         (shell environment)
    OLLAMA_MODEL                 (shell environment, then the .env file)
    config/ollama.json, then the built-in default

Examples
--------
    python select_model.py               # list, choose, test, save
    python select_model.py --list        # show installed models and the current one
    python select_model.py --set qwen3:8b
    python select_model.py --set qwen3:8b --no-test
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, Optional

# Snapshot of the shell environment BEFORE any project module loads .env, so we
# can tell a shell override from a value that came from the .env file.
SHELL_ENV = dict(os.environ)

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config_manager import ConfigManager  # noqa: E402
from core.ollama_client import OllamaClient, OllamaClientError  # noqa: E402

ENV_KEY = "OLLAMA_MODEL"
OVERRIDING_VARIABLES = ("OASIOS_OLLAMA__MODEL", "OLLAMA_MODEL")
MODEL_NAME = re.compile(r"^[A-Za-z0-9._:/@+-]+$")
SMOKE_TEST_TIMEOUT = 180


# ----------------------------------------------------------------------
# PURE HELPERS (tested without Ollama)
# ----------------------------------------------------------------------


def validate_model_name(name: str) -> str:
    """Reject anything that could not be a model tag (or could inject .env lines)."""
    if not isinstance(name, str) or not MODEL_NAME.match(name):
        raise ValueError(f"Not a valid model name: {name!r}")
    return name


def _assignment(key: str) -> "re.Pattern[str]":
    return re.compile(rf"^\s*(?:export\s+)?{re.escape(key)}\s*=")


def update_env_text(text: str, key: str, value: str) -> str:
    """
    Return .env content with ``key=value`` set exactly once.

    Other lines, comments and their order are kept. The first active assignment
    is replaced; later duplicates are dropped (python-dotenv would otherwise let
    the last one win). The line is appended when the key is absent.
    """
    validate_model_name(value)

    pattern = _assignment(key)
    output: list[str] = []
    replaced = False

    for line in text.splitlines():
        if pattern.match(line):
            if not replaced:
                output.append(f"{key}={value}")
                replaced = True
            continue
        output.append(line)

    if not replaced:
        output.append(f"{key}={value}")

    return "\n".join(output) + "\n"


def env_file_value(text: str, key: str) -> Optional[str]:
    """The value ``key`` has in .env text (last active assignment wins), or None."""
    pattern = _assignment(key)
    found: Optional[str] = None

    for line in text.splitlines():
        if pattern.match(line):
            value = line.split("=", 1)[1].strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            found = value

    return found


def write_env_atomic(path: Path, text: str) -> None:
    """Write the file in one step so an interrupted write cannot truncate it."""
    path = Path(path)
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o600

    handle, temp_name = tempfile.mkstemp(
        dir=str(path.parent), prefix=".env.", suffix=".tmp"
    )
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write(text)
        os.chmod(temp_name, mode)
        os.replace(temp_name, path)
    except BaseException:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
        raise


def resolve_name(names: list[str], requested: str) -> Optional[str]:
    """Match a requested name to an installed one (``qwen3`` -> ``qwen3:latest``)."""
    if requested in names:
        return requested
    if ":" not in requested and f"{requested}:latest" in names:
        return f"{requested}:latest"
    return None


def format_models(
    models: list[tuple[str, Optional[int]]], current: Optional[str]
) -> list[str]:
    """Numbered menu lines for (name, size_in_bytes) pairs."""
    width = max((len(name) for name, _ in models), default=0)
    lines = []
    for number, (name, size) in enumerate(models, start=1):
        size_text = f"{size / 1e9:5.1f} GB" if size else "       ?"
        marker = "  (current)" if name == current else ""
        lines.append(f"  {number:>2}) {name:<{width}}  {size_text}{marker}")
    return lines


def choose_model(
    names: list[str],
    current: Optional[str],
    ask: Callable[[str], str],
    say: Callable[[str], None],
    attempts: int = 3,
) -> Optional[str]:
    """
    Ask for a number or a name. Enter keeps the current model; q quits.
    Returns the chosen name, or None to quit or after too many invalid answers.
    """
    for _ in range(attempts):
        answer = ask(
            "Select a model by number or name (Enter = keep current, q = quit): "
        ).strip()

        if answer.lower() in {"q", "quit", "exit"}:
            return None
        if answer == "":
            if current is not None:
                return current
            say("There is no current model to keep; choose one.")
            continue
        if answer.isdigit() and 1 <= int(answer) <= len(names):
            return names[int(answer) - 1]

        matched = resolve_name(names, answer)
        if matched:
            return matched

        say(f"'{answer}' is not in the list.")

    say("Too many invalid answers; nothing was changed.")
    return None


# ----------------------------------------------------------------------
# I/O WIRING
# ----------------------------------------------------------------------


def default_smoke_test(config: ConfigManager, model: str) -> tuple[bool, str]:
    """Ask the model for a tiny structured answer. Returns (passed, detail)."""
    schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["ok"],
        "properties": {"ok": {"type": "boolean"}},
    }
    client = OllamaClient(config=config, model=model)
    started = time.perf_counter()
    try:
        result = client.generate_json(
            prompt='Return the JSON object {"ok": true}.',
            schema=schema,
            temperature=0,
            timeout=SMOKE_TEST_TIMEOUT,
        )
    except OllamaClientError as error:
        return False, str(error)
    finally:
        client.close()

    elapsed = time.perf_counter() - started
    if result.get("ok") is not True:
        return False, f"unexpected answer: {result!r}"
    return True, f"answered in {elapsed:.1f}s (includes loading the model)"


def verify_in_fresh_process() -> Optional[str]:
    """What a newly started program will see as ``ollama.model``."""
    code = "from core.config_manager import ConfigManager; print(ConfigManager().get('ollama.model'))"
    try:
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(PROJECT_ROOT),
            env=SHELL_ENV,
            capture_output=True,
            text=True,
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    lines = result.stdout.strip().splitlines()
    return lines[-1].strip() if lines else None


def describe_source(env_text: str, shell_env: dict[str, str]) -> str:
    for name in OVERRIDING_VARIABLES:
        if name in shell_env:
            return f"the shell variable {name}"
    if env_file_value(env_text, ENV_KEY) is not None:
        return "the .env file"
    return "config/ollama.json or the built-in default"


def run(
    args: argparse.Namespace,
    *,
    config,
    client,
    ask: Callable[[str], str],
    say: Callable[[str], None],
    smoke_test: Callable[[object, str], tuple[bool, str]],
    verify: Callable[[], Optional[str]],
    env_path: Path,
    shell_env: dict[str, str],
) -> int:
    if not client.check_connection():
        say("Ollama is not reachable. Start it (ollama serve) and try again.")
        return 1

    models = sorted(
        ((m.name, m.size) for m in client.list_models()), key=lambda m: m[0]
    )
    names = [name for name, _ in models]
    if not names:
        say(
            "No models are installed. Install one first, for example: ollama pull qwen2.5:3b"
        )
        return 1

    env_text = env_path.read_text(encoding="utf-8") if env_path.exists() else ""
    current = config.get("ollama.model")

    say("Installed Ollama models:")
    for entry in format_models(models, current):
        say(entry)
    say(f"Current model: {current}  (from {describe_source(env_text, shell_env)})")

    if args.list:
        return 0

    if args.set:
        chosen = resolve_name(names, args.set)
        if chosen is None:
            say(
                f"'{args.set}' is not installed. Install it with: ollama pull {args.set}"
            )
            return 1
        interactive = False
    else:
        chosen = choose_model(names, current, ask, say)
        if chosen is None:
            say("Nothing changed.")
            return 0
        interactive = True

    if not args.no_test:
        say(f"Testing {chosen} with a small structured request ...")
        passed, detail = smoke_test(config, chosen)
        if passed:
            say(f"  passed: {detail}")
        else:
            say(f"  FAILED: {detail}")
            if (
                not interactive
                or ask("Save this model anyway? [y/N]: ").strip().lower() != "y"
            ):
                say("Nothing changed.")
                return 1

    if env_file_value(env_text, ENV_KEY) == chosen:
        say(f"{ENV_KEY}={chosen} is already saved in {env_path}. Nothing to write.")
    else:
        write_env_atomic(env_path, update_env_text(env_text, ENV_KEY, chosen))
        say(f"Saved {ENV_KEY}={chosen} in {env_path}")

    for name in OVERRIDING_VARIABLES:
        if name in shell_env and shell_env[name] != chosen:
            say(
                f"WARNING: the shell variable {name}={shell_env[name]} overrides the .env file. "
                f"Run 'unset {name}' (and remove it from your shell profile) to use {chosen}."
            )

    effective = verify()
    if effective is None:
        say("Could not verify the setting in a fresh process.")
    elif effective == chosen:
        say(f"Verified: new programs will use {effective}.")
    else:
        say(
            f"WARNING: a new program would use {effective}, not {chosen}. "
            f"Something else (an environment variable) is overriding the .env file."
        )
        return 1

    return 0


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("Examples")[0].strip())
    parser.add_argument(
        "--list", action="store_true", help="list installed models and exit"
    )
    parser.add_argument("--set", metavar="NAME", help="choose NAME without prompting")
    parser.add_argument(
        "--no-test", action="store_true", help="skip the test generation"
    )
    parser.add_argument(
        "--env", default=None, help="path to the .env file (default: project .env)"
    )
    args = parser.parse_args(argv)

    config = ConfigManager()
    env_path = Path(args.env) if args.env else PROJECT_ROOT / ".env"
    client = OllamaClient(config=config)

    try:
        return run(
            args,
            config=config,
            client=client,
            ask=input,
            say=print,
            smoke_test=default_smoke_test,
            verify=verify_in_fresh_process,
            env_path=env_path,
            shell_env=SHELL_ENV,
        )
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled; nothing changed.")
        return 130
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(main())
