"""The only module that talks to the Tiiny device through its CLI: parsing, readiness, command builders.

`tiiny` prints text tables (`--json` is not honoured by `top`/`status`/`run`, observed 2026-12-02), so every
parser works on captured output. `tiiny run` reasons always (no `-t` needed) and prints the reasoning between
two banners before the answer; `run_text` returns the answer only. Command builders are pure and never emit
`unload`: the app loads what a phase needs and stops with a suggestion when the NPU is full (concept §3a).
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

TIINY = "tiiny"
RUNNING = "running"
NOT_RUNNING = "not running"
MISSING = "missing"
CANNOT_LOAD = "cannot load"
LOAD_TIMEOUT_S = 600
DOWNLOAD_TIMEOUT_S = 7200


class TiinyError(Exception):
    """A `tiiny` command failed or returned something unusable."""


@dataclass(frozen=True)
class ModelInfo:
    id: str
    name: str
    type: str
    npu_usage: int | None
    source: str | None = None


@dataclass(frozen=True)
class DeviceStatus:
    device: str | None
    connected: bool
    activated: bool
    service_version: str | None
    npu_compute: float | None
    soc: float | None
    ram: float | None
    disk: float | None
    npu_ram: float | None


@dataclass(frozen=True)
class ModelState:
    model_id: str
    state: str
    need: int | None = None
    free: float | None = None
    suggestions: tuple[str, ...] = ()


@dataclass(frozen=True)
class EnsureResult:
    state: ModelState
    action: str
    after: ModelState | None = None


@dataclass(frozen=True)
class RunContext:
    """What a step gets: the device client (None for offline steps), per-call timeout, dry-run flag, a logger."""

    client: TiinyClient | None
    timeout: int
    dry_run: bool
    log: Callable[[str], None] = print

    def offline(cls=None) -> "RunContext":  # pragma: no cover - convenience
        return RunContext(client=None, timeout=0, dry_run=False)


# ---------------------------------------------------------------- parsing (pure)
def parse_table(text: str) -> list[list[str]]:
    """Rows of a `+---+` bordered table as lists of stripped cells; header included once."""
    rows: list[list[str]] = []
    for line in text.splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not rows or cells != rows[0]:
                rows.append(cells)
    return rows


def _pct(cell: str) -> int | None:
    m = re.match(r"(\d+)%", cell)
    return int(m.group(1)) if m else None


def _models(rows: list[list[str]], usage_col: int, source_col: int | None) -> list[ModelInfo]:
    out = []
    for cells in rows[1:]:
        if len(cells) <= usage_col:
            continue
        out.append(ModelInfo(id=cells[1], name=cells[0], type=cells[2], npu_usage=_pct(cells[usage_col]),
                             source=cells[source_col].strip() if source_col is not None and len(cells) > source_col else None))
    return out


def parse_top(text: str) -> list[ModelInfo]:
    """`tiiny top`: |Model Name|Model ID|Model Type|NPU Usage| — the loaded models."""
    return _models(parse_table(text), usage_col=3, source_col=None)


def parse_ls(text: str) -> list[ModelInfo]:
    """`tiiny ls [-d|-l]`: |Name|Model ID|Type|NPU Usage|Source[|Started|Last Used]|."""
    return _models(parse_table(text), usage_col=3, source_col=4)


_STATUS_RE = {
    "device": re.compile(r"^Device:\s*(\S+)", re.M),
    "connected": re.compile(r"^Connected:\s*(True|False)", re.M),
    "activated": re.compile(r"^Activated:\s*(True|False)", re.M),
    "service_version": re.compile(r"^Service version:\s*(\S+)", re.M),
    "npu_compute": re.compile(r"^NPU-COMPUTE\s+\[[^\]]*\]\s*([\d.]+)%", re.M),
    "soc": re.compile(r"^SOC\s+\[[^\]]*\]\s*([\d.]+)%", re.M),
    "ram": re.compile(r"^RAM\s+\[[^\]]*\]\s*([\d.]+)%", re.M),
    "disk": re.compile(r"^DISK\s+\[[^\]]*\]\s*([\d.]+)%", re.M),
    "npu_ram": re.compile(r"^NPU-RAM\s+\[[^\]]*\]\s*([\d.]+)%", re.M),
}


def parse_status(text: str) -> DeviceStatus:
    def get(key: str) -> str | None:
        m = _STATUS_RE[key].search(text)
        return m.group(1) if m else None

    def pct(key: str) -> float | None:
        v = get(key)
        return float(v) if v is not None else None

    return DeviceStatus(device=get("device"), connected=get("connected") == "True", activated=get("activated") == "True",
                        service_version=get("service_version"), npu_compute=pct("npu_compute"), soc=pct("soc"),
                        ram=pct("ram"), disk=pct("disk"), npu_ram=pct("npu_ram"))


# ---------------------------------------------------------------- readiness (pure)
def unload_suggestions(loaded: list[ModelInfo], shortfall: int) -> tuple[str, ...]:
    """Loaded models whose removal frees at least `shortfall` points: single models first, then pairs."""
    usage = {m.id: m.npu_usage or 0 for m in loaded}
    singles = sorted((m for m in loaded if usage[m.id] >= shortfall), key=lambda m: -usage[m.id])
    if singles:
        return tuple(f"tiiny unload {m.id} ({usage[m.id]}%)" for m in singles[:3])
    pairs = sorted(((a, b) for a in loaded for b in loaded if a.id < b.id and usage[a.id] + usage[b.id] >= shortfall),
                   key=lambda ab: -(usage[ab[0].id] + usage[ab[1].id]))
    return tuple(f"tiiny unload {a.id} && tiiny unload {b.id} (frees {usage[a.id] + usage[b.id]}%)" for a, b in pairs[:3])


def model_state(model_id: str, downloaded: list[ModelInfo], loaded: list[ModelInfo], status: DeviceStatus) -> ModelState:
    """Resolve one of the four states of concept §3a for `model_id`."""
    free = round(100 - status.npu_compute) if status.npu_compute is not None else None
    if any(m.id == model_id for m in loaded):
        return ModelState(model_id, RUNNING, free=free)
    info = next((m for m in downloaded if m.id == model_id), None)
    if info is None:
        return ModelState(model_id, MISSING)
    need = info.npu_usage
    if need is None or free is None or free >= need:
        return ModelState(model_id, NOT_RUNNING, need=need, free=free)
    return ModelState(model_id, CANNOT_LOAD, need=need, free=free, suggestions=unload_suggestions(loaded, need - free))


# ---------------------------------------------------------------- command builders (pure)
def build_load_cmd(model_id: str) -> list[str]:
    return [TIINY, "load", model_id]


def build_download_cmd(model_id: str) -> list[str]:
    return [TIINY, "download", model_id]


def build_image_cmd(prompt: str, output: Path, model: str, size: str, steps: int) -> list[str]:
    # the device CLI wants the W:H colon form; book.toml carries the human WxH form — normalized here, at the only boundary that talks to the device
    return [TIINY, "run", "image", "-p", prompt, "-m", model, "-o", str(output), "--size", size.replace("x", ":"), "--steps", str(steps)]


def build_run_cmd(prompt: str, model: str, system: str | None = None, files: list[Path] | None = None,
                  thinking: bool = False, thinking_depth: str | None = None) -> list[str]:
    cmd = [TIINY, "run", "-p", prompt, "-m", model]
    if system:
        cmd += ["-s", system]
    for path in files or []:
        cmd += ["-f", str(path)]
    if thinking:
        cmd += ["-t"]
    if thinking_depth:
        cmd += ["--thinking-depth", thinking_depth]
    return cmd


# ---------------------------------------------------------------- execution boundary
Runner = Callable[[list[str], int], tuple[int, str]]
ARG_SAFE = 100_000  # Linux caps one argv string at 128 KiB; longer prompts travel as `-f` attachments
REASONING = re.compile(r"^=== Start Reasoning ===\n.*?\n=== End Reasoning ===\n", re.S | re.M)


def strip_reasoning(output: str) -> str:
    """`tiiny run` prints the reasoning between two banners, then the answer (fixtures/tiiny/run_text.txt)."""
    return REASONING.sub("", output.strip(), count=1).strip()


def default_runner(argv: list[str], timeout: int) -> tuple[int, str]:
    """Run `argv`, return (returncode, stdout+stderr). Timeout and OS errors become TiinyError."""
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise TiinyError(f"{argv[0]} {argv[1] if len(argv) > 1 else ''} failed: {exc}") from exc
    return proc.returncode, proc.stdout + proc.stderr


class TiinyClient:
    """Thin object over the CLI; every call goes through `runner` (injected in tests)."""

    def __init__(self, runner: Runner = default_runner, timeout: int = 60, binary: str = TIINY) -> None:
        self._runner = runner
        self.timeout = timeout
        self.binary = binary

    def _run(self, argv: list[str], timeout: int | None = None) -> str:
        code, output = self._runner([self.binary, *argv], timeout or self.timeout)
        if code != 0:
            raise TiinyError(f"tiiny {' '.join(argv[:2])} failed (rc={code}): {output.strip()[-300:]}")
        return output

    # --- reads
    def loaded(self) -> list[ModelInfo]:
        return parse_top(self._run(["top"]))

    def downloaded(self) -> list[ModelInfo]:
        return parse_ls(self._run(["ls", "-d"]))

    def status(self) -> DeviceStatus:
        return parse_status(self._run(["status"]))

    def model_state(self, model_id: str) -> ModelState:
        return model_state(model_id, self.downloaded(), self.loaded(), self.status())

    # --- actions (never `unload`)
    def load(self, model_id: str) -> str:
        return self._run(build_load_cmd(model_id)[1:], timeout=LOAD_TIMEOUT_S)

    def download(self, model_id: str) -> str:
        return self._run(build_download_cmd(model_id)[1:], timeout=DOWNLOAD_TIMEOUT_S)

    def ensure_loaded(self, model_id: str, dry_run: bool = False) -> EnsureResult:
        before = self.model_state(model_id)
        if before.state == RUNNING:
            return EnsureResult(before, "already running")
        if before.state == MISSING:
            return EnsureResult(before, f"missing: {format_cmd(build_download_cmd(model_id))}")
        if before.state == CANNOT_LOAD:
            return EnsureResult(before, f"cannot load: NPU {100 - before.free:.0f}% used, need {before.need}%, free >= {before.need - before.free}%: " + " | ".join(before.suggestions))
        cmd = format_cmd(build_load_cmd(model_id))
        if dry_run:
            return EnsureResult(before, f"would load: {cmd}")
        self.load(model_id)
        after = self.model_state(model_id)
        if after.state != RUNNING:
            raise TiinyError(f"{model_id} still {after.state} after `{cmd}`")
        return EnsureResult(before, f"loaded ({before.free:.0f}% free -> {after.free:.0f}% free): {cmd}", after)

    # --- inference
    def run_text(self, prompt: str, model: str, timeout: int, **flags) -> str:
        return strip_reasoning(self._run(build_run_cmd(prompt, model, **flags)[1:], timeout=timeout))

    def run_image(self, prompt: str, output: Path, model: str, size: str, steps: int, timeout: int) -> Path:
        self._run(build_image_cmd(prompt, output, model, size, steps)[1:], timeout=timeout)
        if not output.is_file() or output.stat().st_size == 0:
            raise TiinyError(f"image not written: {output}")
        return output


def format_cmd(argv: list[str]) -> str:
    return " ".join(_quote(a) for a in argv)


def _quote(arg: str) -> str:
    return arg if re.fullmatch(r"[\w./:=-]+", arg) else "'" + arg.replace("'", "'\\''") + "'"
