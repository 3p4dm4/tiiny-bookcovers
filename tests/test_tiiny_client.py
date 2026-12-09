"""tiiny_client.py: parsers on captured output, the four states, command builders, ensure_loaded (fake runner)."""

from __future__ import annotations

from pathlib import Path

import pytest

from tiiny_covers import tiiny_client as tc
from tiiny_covers.tiiny_client import CANNOT_LOAD, MISSING, NOT_RUNNING, RUNNING, DeviceStatus, ModelInfo, TiinyClient, TiinyError

from tiiny_covers.tiiny_client import strip_reasoning

FIXTURES = Path(__file__).parent / "fixtures" / "tiiny"
HUIHUI = "huihui-ai/Huihui-Ornith-1.5-35B-A3B-abliterated-Turbo"
MINIMAX = "lightx2v/MiniMax-H3-Turbo"
ZIMAGE = "Tongyi-MAI/Z-Image-Turbo"


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class FakeTiiny:
    """Scripted device: answers from the fixtures; `load` makes the model appear in `top`."""

    def __init__(self, top_after_load: str | None = None, status_after_load: str | None = None, initial_status: str | None = None) -> None:
        self.calls: list[list[str]] = []
        self.top_after_load = top_after_load
        self.status_after_load = status_after_load
        self.initial_status = initial_status
        self.loaded_once = False

    def __call__(self, argv: list[str], timeout: int) -> tuple[int, str]:
        self.calls.append(argv)
        args = argv[1:]
        if args == ["top"]:
            return 0, self.top_after_load if self.loaded_once and self.top_after_load else _fixture("top.txt")
        if args == ["ls", "-d"]:
            return 0, _fixture("ls_downloaded.txt")
        if args == ["status"]:
            return 0, self.status_after_load if self.loaded_once and self.status_after_load else (self.initial_status or _fixture("status.txt"))
        if args[0] == "load":
            self.loaded_once = True
            return 0, "loaded"
        if args[0] == "run":
            if args[1] == "image":
                Path(args[args.index("-o") + 1]).write_bytes(b"png")
                return 0, "done"
            return 0, "MODEL ANSWER"
        return 1, f"unknown {args}"


def _loaded(text: str) -> list[ModelInfo]:
    return tc.parse_top(text)


def _status(text: str = "status.txt") -> DeviceStatus:
    return tc.parse_status(_fixture(text))


# ---------------------------------------------------------------- parsers
def test_parse_top_reads_loaded_models():
    models = tc.parse_top(_fixture("top.txt"))
    assert [m.id for m in models] == [MINIMAX, "openbmb/VoxCPM2", "openai/Whisper-large-v3-turbo", ZIMAGE]
    assert models[0].npu_usage == 49 and models[0].type == "Text-to-Video" and models[-1].npu_usage == 23


def test_parse_ls_survives_an_overflowing_name_column():
    models = tc.parse_ls(_fixture("ls_downloaded.txt"))
    assert len(models) == 27  # 27 models downloaded on 2026-12-02 (the 28 '|'-lines include the header)
    huihui = next(m for m in models if m.id == HUIHUI)
    assert huihui.name == "Huihui-Ornith-1.5-35B-A3B-abliterated-Turbo" and huihui.npu_usage == 48 and huihui.source == "Store"


@pytest.mark.parametrize("fixture, count", [("ls.txt", 27), ("ls_downloaded.txt", 27), ("ls_loaded.txt", 4)])
def test_parse_ls_handles_every_variant(fixture, count):
    assert len(tc.parse_ls(_fixture(fixture))) == count


def test_parse_status_reads_device_and_resources():
    s = _status()
    assert s.device == "192.168.2.114" and s.connected and s.activated and s.service_version == "0.1.58"
    assert s.npu_compute == 84.0 and s.disk == 52.0


def test_parse_status_tolerates_missing_keys():
    s = tc.parse_status("Device: 10.0.0.1\nConnected: False\n")
    assert s.device == "10.0.0.1" and not s.connected and s.npu_compute is None


# ---------------------------------------------------------------- the four states
def test_model_state_running():
    assert tc.model_state(ZIMAGE, tc.parse_ls(_fixture("ls_downloaded.txt")), _loaded(_fixture("top.txt")), _status()).state == RUNNING


def test_model_state_cannot_load_today_suggests_the_unload():
    st = tc.model_state(HUIHUI, tc.parse_ls(_fixture("ls_downloaded.txt")), _loaded(_fixture("top.txt")), _status())
    assert st.state == CANNOT_LOAD and st.need == 48 and st.free == 16
    assert st.suggestions[0] == f"tiiny unload {MINIMAX} (49%)"


def test_model_state_missing():
    st = tc.model_state("acme/not-here", [], [], _status())
    assert st.state == MISSING and st.need is None


def test_model_state_not_running_when_headroom_allows():
    downloaded = [ModelInfo("acme/small", "small", "Text-to-Image", 10, "Store")]
    loaded = _loaded(_fixture("top.txt"))
    status = DeviceStatus("d", True, True, "0.1.58", 50.0, None, None, None, None)
    assert tc.model_state("acme/small", downloaded, loaded, status).state == NOT_RUNNING


def test_unload_suggestions_pairs_when_no_single_model_suffices():
    loaded = [ModelInfo("a/x", "x", "T", 20), ModelInfo("a/y", "y", "T", 20), ModelInfo("a/z", "z", "T", 5)]
    assert tc.unload_suggestions(loaded, 35) == ("tiiny unload a/x && tiiny unload a/y (frees 40%)",)
    assert tc.unload_suggestions(loaded, 5)[0] == "tiiny unload a/x (20%)"
    assert tc.unload_suggestions([], 35) == ()


# ---------------------------------------------------------------- builders
def test_builders_emit_the_observed_cli_flags():
    image = tc.build_image_cmd("a cup", Path("renders/x.png"), ZIMAGE, "832:1280", 9)
    assert image == ["tiiny", "run", "image", "-p", "a cup", "-m", ZIMAGE, "-o", "renders/x.png", "--size", "832:1280", "--steps", "9"]
    # book.toml carries the human "832x1280"; the device CLI only speaks "832:1280" (real-run failure 2026-12-09)
    assert tc.build_image_cmd("a cup", Path("r.png"), ZIMAGE, "832x1280", 9)[-4:] == ["--size", "832:1280", "--steps", "9"]
    run = tc.build_run_cmd("q", HUIHUI, system="s", files=[Path("text.txt")], thinking=True, thinking_depth="high")
    assert run == ["tiiny", "run", "-p", "q", "-m", HUIHUI, "-s", "s", "-f", "text.txt", "-t", "--thinking-depth", "high"]
    assert tc.build_load_cmd(HUIHUI) == ["tiiny", "load", HUIHUI] and tc.build_download_cmd(HUIHUI)[1] == "download"


def test_format_cmd_quotes_prompts():
    assert tc.format_cmd(["tiiny", "run", "-p", "a 'cup', large"]) == "tiiny run -p 'a '\\''cup'\\'', large'"


# ---------------------------------------------------------------- client through the fake
def _top_with_huihui() -> str:
    text = _fixture("top.txt").replace("NPU Used: 84.00%", "NPU Used: 90.00%")
    return text.rsplit("+", 1)[0].rstrip() + f"\n|Huihui-Ornith|huihui-ai/Huihui-Ornith-1.5-35B-A3B-abliterated-Turbo|Image-Text-to-Text|6%|\n+---+\n"


def test_client_reads_the_three_views():
    fake = FakeTiiny()
    client = TiinyClient(fake)
    assert len(client.downloaded()) == 27 and len(client.loaded()) == 4 and client.status().npu_compute == 84.0
    assert [c[1:] for c in fake.calls] == [["ls", "-d"], ["top"], ["status"]]


def test_ensure_loaded_is_a_no_op_when_running():
    fake = FakeTiiny()
    result = TiinyClient(fake).ensure_loaded(ZIMAGE)
    assert result.state.state == RUNNING and result.action == "already running"
    assert not any("load" in c for c in fake.calls)


def test_ensure_loaded_loads_a_downloadable_model_and_reports_before_after():
    fake = FakeTiiny(top_after_load=_top_with_huihui(), status_after_load=_fixture("status.txt").replace("84.0%", "90.0%"))
    result = TiinyClient(fake).ensure_loaded(HUIHUI)
    assert result.state.state == CANNOT_LOAD and result.action.startswith("cannot load")  # today's NPU is full


def test_ensure_loaded_when_headroom_exists():
    light_status = _fixture("status.txt").replace("84.0%", "30.0%")
    fake = FakeTiiny(top_after_load=_top_with_huihui(), status_after_load=light_status.replace("30.0%", "78.0%"), initial_status=light_status)
    result = TiinyClient(fake).ensure_loaded(HUIHUI)
    assert result.state.state == NOT_RUNNING and result.action.startswith("loaded (70% free -> 22% free)")
    assert ["tiiny", "load", HUIHUI] in fake.calls and result.after is not None and result.after.state == RUNNING


def test_ensure_loaded_dry_run_and_missing_never_touch_the_device():
    fake = FakeTiiny()
    dry = TiinyClient(fake).ensure_loaded(HUIHUI, dry_run=True)
    assert dry.action.startswith("cannot load") and not any("load" in c for c in fake.calls)
    missing = TiinyClient(fake).ensure_loaded("acme/none")
    assert missing.action == "missing: tiiny download acme/none"


def test_ensure_loaded_never_unloads_in_any_scenario():
    fake = FakeTiiny()
    client = TiinyClient(fake)
    results = {model: client.ensure_loaded(model) for model in (ZIMAGE, HUIHUI, "acme/none")}
    assert results[ZIMAGE].state.state == RUNNING and results[ZIMAGE].action == "already running"
    assert results[HUIHUI].state.state == CANNOT_LOAD and results[HUIHUI].action.startswith("cannot load: NPU 84% used, need 48%")
    assert results["acme/none"].state.state == MISSING and results["acme/none"].action == "missing: tiiny download acme/none"
    assert not any("unload" in " ".join(c) for c in fake.calls)


def test_run_image_writes_the_file_and_run_text_returns_the_answer(tmp_path: Path):
    fake = FakeTiiny()
    client = TiinyClient(fake)
    out = tmp_path / "renders" / "x.png"
    out.parent.mkdir()
    assert client.run_image("a cup", out, ZIMAGE, "832:1280", 9, timeout=5) == out and out.stat().st_size > 0
    assert client.run_text("q", HUIHUI, timeout=5, thinking=True) == "MODEL ANSWER"
    assert fake.calls[-1][1:] == ["run", "-p", "q", "-m", HUIHUI, "-t"]


def test_failed_command_raises_with_the_output_tail():
    def failing(argv: list[str], timeout: int) -> tuple[int, str]:
        return 3, "x" * 500 + " ERROR: device busy"
    with pytest.raises(TiinyError, match="device busy"):
        TiinyClient(failing).loaded()


def test_run_text_returns_the_answer_only_when_the_model_reasons():
    """Real `tiiny run` outputs (2026-12-02, Huihui-Ornith): reasoning between banners, then the answer."""
    raw = (FIXTURES / "run_text.txt").read_text(encoding="utf-8")
    client = TiinyClient(lambda argv, timeout: (0, raw))
    assert client.run_text("Reply with the single word OK.", HUIHUI, timeout=5) == "OK"
    marked = (FIXTURES / "run_attach_txt.txt").read_text(encoding="utf-8")  # -f text.txt keeps the page markers
    assert strip_reasoning(marked) == "\u27e6p.1\u27e7, \u27e6p.2\u27e7"
    assert strip_reasoning("plain answer\n") == "plain answer"


def test_live_tables_with_the_vlm_loaded_parse_like_the_fixtures():
    """Captured 2026-12-03 (S002 T2): Huihui-Ornith loaded, MiniMax gone, NPU 84 % = 48+7+5+1+23."""
    loaded = tc.parse_top(_fixture("top_vlm_loaded.txt"))
    by_name = {m.id.split("/")[1]: m.npu_usage for m in loaded}
    assert by_name == {"VoxCPM2": 7, "Whisper-large-v3-turbo": 5, "Qwen3-Embedding-0.6B": 1, "Z-Image-Turbo": 23, HUIHUI.split("/")[1]: 48}
    status = tc.parse_status(_fixture("status_vlm_loaded.txt"))
    assert status.npu_compute == 84.0 and status.connected is True
    tables = {"ls": "ls.txt", "top": "top_vlm_loaded.txt", "status": "status_vlm_loaded.txt"}
    client = TiinyClient(lambda argv, timeout: (0, _fixture(tables[argv[1]])))
    assert client.model_state(HUIHUI).state == RUNNING and client.model_state(MINIMAX).state == CANNOT_LOAD  # 84 % + 49 % > 100 %
