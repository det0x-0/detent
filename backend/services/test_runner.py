"""Runs the test command that the user saved for a project. No other part of Detent can start a program there."""

import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from ..errors import AppError
from .git_service import NO_WINDOW
from .secrets import redact

KEEP = 20_000
WINDOWS = os.name == "nt"


@dataclass
class TestResult:
    __test__ = False  # Not a test case, although pytest would guess so from the name.

    command: str
    status: str  # passed | failed | timed_out | error | not_executed
    exit_code: int | None = None
    seconds: float = 0
    stdout: str = ""
    stderr: str = ""
    message: str = ""

    def dict(self) -> dict:
        return asdict(self)


def split_command(command: str) -> list[str]:
    """Splits a command into program and arguments. There is no shell, so shell signs are refused instead of ignored."""
    try:
        lexer = shlex.shlex(command, posix=not WINDOWS, punctuation_chars=False)
        lexer.whitespace_split, lexer.commenters = True, ""
        parts = list(lexer)
    except ValueError as error:
        raise AppError("The test command has an unclosed quotation mark.", 422, "bad_command") from error
    if any(re.fullmatch(r"[|&;<>]+|\d?>.*|.*[;&|]", p) for p in parts):
        raise AppError("The test command runs without a shell, so signs such as && | ; and > do not work. Enter one single command.", 422, "bad_command")
    if WINDOWS:
        parts = [p[1:-1] if len(p) > 1 and p[0] == p[-1] and p[0] in "\"'" else p for p in parts]
    if not parts:
        raise AppError("The test command is empty.", 422, "bad_command")
    return parts


def _find(program: str, folder: Path, path: str) -> list[str] | None:
    if "/" in program or "\\" in program:
        local = shutil.which(str(folder / program)) or shutil.which(program)
        return [local] if local else None
    if found := shutil.which(program, path=path):
        return [found]
    # Python and pytest are always there, because Detent itself runs on them.
    return {"python": [sys.executable], "python3": [sys.executable], "pytest": [sys.executable, "-m", "pytest"]}.get(program)


def _stop(process: subprocess.Popen) -> None:
    """Ends the program and everything that it started."""
    if WINDOWS:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, creationflags=NO_WINDOW)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()


def _read(stream) -> str:
    size = stream.seek(0, os.SEEK_END)
    stream.seek(0)
    if size <= KEEP:
        data = stream.read()
    else:
        head = stream.read(KEEP // 4)
        stream.seek(size - KEEP * 3 // 4)
        data = head + f"\n\n... {size - KEEP} bytes left out ...\n\n".encode() + stream.read()
    text = data.decode("utf-8", "replace").replace("\r\n", "\n")
    return redact(re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text))


def run_tests(command: str, folder: Path, timeout: int) -> TestResult:
    if not command.strip():
        return TestResult("", "not_executed", message="No test command is set for this project, so nothing was run.")
    if not folder.is_dir():
        return TestResult(command, "error", message=f"The folder {folder} cannot be opened.")
    environment = {k: v for k, v in os.environ.items() if not k.startswith("OMNIROUTE_")}
    environment["PATH"] = os.pathsep.join([environment.get("PATH", ""), str(Path(sys.executable).parent)])
    # Test tools should leave as few files as possible in the project.
    environment.update(PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", CI="1")
    parts = split_command(command)
    program = _find(parts[0], folder, environment["PATH"])
    if program is None:
        return TestResult(command, "error", message=f'The program "{parts[0]}" was not found on this computer.')
    started = time.monotonic()
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            process = subprocess.Popen(
                [*program, *parts[1:]], cwd=folder, env=environment, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                creationflags=NO_WINDOW, start_new_session=not WINDOWS,
            )  # fmt: skip
        except OSError as error:
            return TestResult(command, "error", message=f"The test command could not be started: {error.strerror or error}")
        try:
            code: int | None = process.wait(timeout=timeout)
            status, message = ("passed", "The tests passed.") if code == 0 else ("failed", f"The test command ended with exit code {code}.")
            if code == 5 and "pytest" in command:
                message = "pytest found no tests (exit code 5)."
        except subprocess.TimeoutExpired:
            _stop(process)
            code, status, message = None, "timed_out", f"The tests did not finish within {timeout} seconds and were stopped."
        return TestResult(command, status, code, round(time.monotonic() - started, 2), _read(out), _read(err), message)
