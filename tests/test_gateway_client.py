"""gateway_client.py: text calls through an injected gateway callable, routing, readiness, dry-run lines.

The gateway layer is the only mocked boundary: `call(model, messages, timeout)` stands for
`fleet_loader.gateway_call`; everything above it (inlining, routing, readiness, validation) is real.
"""

from __future__ import annotations

import pytest

from tiiny_covers import gateway_client as gc, pipeline
from tiiny_covers.config import BookConfig, merge_defaults, validate
from tiiny_covers.gateway_client import (GatewayClient, GatewayError, RouterClient, describe_call,
                                         fleet_model, is_gateway)
from tiiny_covers.pipeline import RUNNING, UNREACHABLE, readiness

GATEWAY_MODEL = "gateway:qwen4-35b-a3b"


def _call(answer: str):
    """A fake gateway call returning `answer`; records (model, messages, timeout)."""
    calls: list = []

    def call(model, messages, timeout):
        calls.append((model, messages, timeout))
        return answer

    return call, calls


def test_is_gateway_and_fleet_model_split_the_route():
    assert is_gateway(GATEWAY_MODEL) and not is_gateway("huihui-ai/Huihui")
    assert fleet_model(GATEWAY_MODEL) == "qwen4-35b-a3b"


def test_run_text_sends_system_and_user_and_returns_the_answer():
    call, calls = _call("  ### Proposal 1 — «X» ")
    answer = GatewayClient(call=call).run_text("prompt text", "qwen4-35b-a3b", 120, system="sys")
    assert answer == "### Proposal 1 — «X»"
    model, messages, timeout = calls[0]
    assert (model, timeout) == ("qwen4-35b-a3b", 120)
    assert messages == [{"role": "system", "content": "sys"}, {"role": "user", "content": "prompt text"}]


def test_attachments_are_inlined_as_sections(tmp_path):
    book = tmp_path / "text.txt"
    book.write_text("C'era una volta il libro.", encoding="utf-8")
    call, calls = _call("ok")
    GatewayClient(call=call).run_text("p", "m", 10, files=[book])
    assert "## text.txt\n\nC'era una volta il libro." in calls[0][1][-1]["content"]


def test_binary_attachment_is_refused_with_the_device_hint(tmp_path):
    png = tmp_path / "provino.png"
    png.write_bytes(b"\x89PNG\r\n")
    with pytest.raises(GatewayError, match="text-only.*tiiny run -f"):
        GatewayClient(call=_call("ok")[0]).run_text("p", "m", 10, files=[png])


def test_an_empty_answer_is_an_error_not_a_silent_empty_file():
    with pytest.raises(GatewayError, match="no content"):
        GatewayClient(call=_call("   ")[0]).run_text("p", "m", 10)


def test_a_failing_call_is_wrapped_with_its_reason():
    def boom(model, messages, timeout):
        raise RuntimeError("gateway 503: backend queue full")

    with pytest.raises(GatewayError, match="gateway 503: backend queue full"):
        GatewayClient(call=boom).run_text("p", "m", 10)


class _Device:
    """Stands in for TiinyClient: records run_text models, answers device ops."""

    def __init__(self) -> None:
        self.text_models: list[str] = []

    def run_text(self, prompt, model, timeout, **flags):
        self.text_models.append(model)
        return "from device"

    def model_state(self, model_id):
        return f"device-state:{model_id}"


def test_router_sends_gateway_models_to_the_gateway_and_the_rest_to_the_device():
    device = _Device()
    call, gw_calls = _call("from gateway")
    router = RouterClient(device, GatewayClient(call=call))
    assert router.run_text("p", GATEWAY_MODEL, 5) == "from gateway"
    assert router.run_text("p", "huihui-ai/Huihui", 5) == "from device"
    assert [c[0] for c in gw_calls] == ["qwen4-35b-a3b"] and device.text_models == ["huihui-ai/Huihui"]


def test_router_delegates_device_operations():
    router = RouterClient(_Device(), GatewayClient(call=_call("x")[0]))
    assert router.model_state("m") == "device-state:m"


def _config_with_vlm(model: str) -> BookConfig:
    return BookConfig(merge_defaults({"book": {"title": "T", "author": "A"}, "models": {"vlm": model}}))


def test_readiness_of_a_gateway_model_never_touches_the_device(monkeypatch):
    monkeypatch.setattr(pipeline, "gateway_health", lambda timeout=3: True)
    rd = readiness(pipeline.STEPS["ideas"], _config_with_vlm(GATEWAY_MODEL), None, False)
    assert rd.state == RUNNING and is_gateway(rd.model)


def test_readiness_reports_the_gateway_when_it_does_not_answer(monkeypatch):
    monkeypatch.setattr(pipeline, "gateway_health", lambda timeout=3: False)
    rd = pipeline.readiness(pipeline.STEPS["ideas"], _config_with_vlm(GATEWAY_MODEL), None, False)
    assert rd.state == UNREACHABLE and "/health" in rd.action


def test_gateway_models_are_valid_ids_and_broken_ones_are_not():
    assert not any("models.vlm" in m for m in validate(merge_defaults({"book": {"title": "T", "author": "A"}, "models": {"vlm": GATEWAY_MODEL}})))
    assert any("models.vlm" in m for m in validate(merge_defaults({"book": {"title": "T", "author": "A"}, "models": {"vlm": "gateway:"}})))


def test_describe_call_shows_the_route_in_dry_runs():
    assert describe_call(GATEWAY_MODEL, "prompt: 10 chars") == "gateway call qwen4-35b-a3b · <prompt: 10 chars>"
    line = describe_call("huihui-ai/Huihui", "prompt: 10 chars")
    assert line.startswith("tiiny run") and "huihui-ai/Huihui" in line


def test_fleet_key_prefers_the_env_then_the_proxy_config_files(monkeypatch, tmp_path):
    monkeypatch.setenv("FLEET_API_KEY", "env-key")
    assert gc._fleet_key() == "env-key"
    monkeypatch.delenv("FLEET_API_KEY")
    home = tmp_path / "home"
    (home / ".config" / "fleet-gateway").mkdir(parents=True)
    (home / ".config" / "fleet-gateway" / "proxy.env").write_text("FLEET_API_KEY=file-key\nOTHER=1\n", encoding="utf-8")
    monkeypatch.setattr("pathlib.Path.home", lambda: home)
    assert gc._fleet_key() == "file-key"


def test_fleet_key_is_empty_when_nothing_is_configured(monkeypatch, tmp_path):
    monkeypatch.delenv("FLEET_API_KEY", raising=False)
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path / "nohome")
    assert gc._fleet_key() == ""
