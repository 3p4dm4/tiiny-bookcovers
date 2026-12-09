"""The gateway backend: text calls to the fleet gateway instead of the Tiiny device.

A model value of the form `gateway:<fleet-model>` (book.toml `[models]`) routes `run_text` to the
fleet gateway at `FLOWSTATE_GATEWAY` (default http://127.0.0.1:4000) through `fleet_loader.gateway_call`
— the only authorized path to fleet models (AGENTS.md): queue, circuit breaker and token floors/caps
stay server-side. Image generation always stays on the device.

`RouterClient` is the object phases receive: it dispatches `run_text` on the model name and delegates
every device operation (reads, load, run_image) to the `TiinyClient` it wraps.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Callable

GATEWAY_PREFIX = "gateway:"
CALLER_ID = "tiiny-covers"
MAX_TOKENS = 4096  # gateway floors/caps this; ideas answers are five proposals with five fields each


class GatewayError(Exception):
    """A gateway call failed or returned nothing usable."""


def is_gateway(model: str) -> bool:
    return str(model).startswith(GATEWAY_PREFIX)


def fleet_model(model: str) -> str:
    """`gateway:qwen4-35b-a3b` -> `qwen4-35b-a3b` (the id the gateway routes)."""
    return str(model)[len(GATEWAY_PREFIX):]


def describe_call(model: str, summary: str, system: str | None = None, files: list[Path] | None = None) -> str:
    """One-line dry-run description of a text call: the gateway route, or the exact `tiiny run` command."""
    if is_gateway(model):
        return f"gateway call {fleet_model(model)} · <{summary}>"
    from tiiny_covers.tiiny_client import build_run_cmd, format_cmd
    return format_cmd(build_run_cmd(f"<{summary}>", model, system, files))


def gateway_url() -> str:
    return os.environ.get("FLOWSTATE_GATEWAY", "http://127.0.0.1:4000").rstrip("/")


def gateway_health(timeout: int = 3) -> bool:
    """True when the gateway answers /health — the readiness probe for `gateway:` models."""
    try:
        with urllib.request.urlopen(f"{gateway_url()}/health", timeout=timeout) as response:
            return response.status == 200
    except Exception:
        return False


def _fleet_loader():
    """Import fleet_loader, adding the monorepo `_SHARED` root when it is not on the path."""
    try:
        import fleet_loader
        return fleet_loader
    except ImportError:
        shared = Path(os.environ.get("FLOWSTATE_SHARED", "~/Files/Data/P/Progetti/_SHARED")).expanduser()
        sys.path.insert(0, str(shared))
        import fleet_loader
        return fleet_loader


def _fleet_key() -> str:
    """`FLEET_API_KEY` from the env, else the proxy's 0600 config files (same loader as `_SHARED/scripts/gateway_smoke.sh`). Never logged."""
    key = os.environ.get("FLEET_API_KEY", "").strip()
    if key:
        return key
    for name in ("client.env", "proxy.env"):
        try:
            for line in (Path.home() / ".config" / "fleet-gateway" / name).read_text(encoding="utf-8").splitlines():
                if line.startswith("FLEET_API_KEY="):
                    return line.split("=", 1)[1].strip()
        except OSError:
            continue
    return ""


def _gateway_call(model: str, messages: list[dict], timeout: int) -> str:
    loader = _fleet_loader()
    if not os.environ.get("FLEET_API_KEY", "").strip():
        os.environ["FLEET_API_KEY"] = _fleet_key()
    answer = loader.gateway_call(model, messages, max_tokens=MAX_TOKENS, timeout=timeout,
                                 caller_id=CALLER_ID, strict=True)
    return answer or ""


class GatewayClient:
    """Text inference through the fleet gateway; same call shape as `TiinyClient.run_text`.

    `call(model, messages, timeout) -> str` is injectable for tests; the default goes to the gateway.
    Attachments (the device's `-f` files) are inlined as `## <name>` sections: the gateway carries text only.
    """

    def __init__(self, call: Callable[[str, list[dict], int], str] | None = None) -> None:
        self._call = call or _gateway_call

    def run_text(self, prompt: str, model: str, timeout: int, system: str | None = None,
                 files: list[Path] | None = None, **ignored) -> str:
        binary = [p.name for p in files or [] if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".gif", ".webp")]
        if binary:
            raise GatewayError(f"gateway backend is text-only: {', '.join(binary)} need the device (`tiiny run -f`)")
        text = prompt + "".join(f"\n\n## {path.name}\n\n" + path.read_text(encoding="utf-8") for path in files or [])
        messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": text}]
        try:
            answer = self._call(model, messages, timeout)
        except GatewayError:
            raise
        except Exception as exc:
            raise GatewayError(f"gateway call to {model} failed: {type(exc).__name__}: {exc}") from exc
        if not answer or not answer.strip():
            raise GatewayError(f"gateway call to {model} returned no content")
        return answer.strip()


class RouterClient:
    """What phases get as `ctx.client` when models may live on either backend.

    `run_text` dispatches on the model name (`gateway:` → gateway, anything else → device);
    every other attribute (device reads, `ensure_loaded`, `run_image`) belongs to the device and
    is delegated untouched.
    """

    def __init__(self, device, gateway: GatewayClient) -> None:
        self.device, self.gateway = device, gateway

    def run_text(self, prompt: str, model: str, timeout: int, **flags) -> str:
        if is_gateway(model):
            return self.gateway.run_text(prompt, fleet_model(model), timeout, **flags)
        return self.device.run_text(prompt, model, timeout, **flags)

    def __getattr__(self, name):
        return getattr(self.device, name)
