"""Import and size boundaries, enforced on the AST (concept §3a "no-bypass"): the rules a reviewer would grep, as a test."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "tiiny_covers"
MODULES = {p.stem: p for p in SRC.glob("*.py")}
STEP_MODULES = ("extract", "research", "ideas", "prompts", "render", "compose", "gallery")
MAX_LINES = 300


def _tree(name: str) -> ast.Module:
    return ast.parse(MODULES[name].read_text(encoding="utf-8"), filename=str(MODULES[name]))


def _imports(tree: ast.Module) -> list[tuple[str, str]]:
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [("import", alias.name) for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            out += [("from", f"{node.module}.{alias.name}") for alias in node.names]
    return out


def test_the_step_modules_exist_and_no_module_is_a_junk_drawer():
    assert set(STEP_MODULES) | {"cli", "pipeline", "config", "paths", "state", "tiiny_client", "verify", "templates"} <= set(MODULES)
    assert not {"utils", "common", "helpers", "misc"} & set(MODULES)


def test_no_module_over_the_line_budget():
    long = {name: len(path.read_text(encoding="utf-8").splitlines()) for name, path in MODULES.items() if len(path.read_text(encoding="utf-8").splitlines()) > MAX_LINES}
    assert long == {}


def test_only_the_device_boundary_imports_subprocess_or_httpx_and_only_research_the_network():
    allowed = {"subprocess": {"tiiny_client", "gallery"}, "httpx": {"tiiny_client"}, "urllib": {"research", "gateway_client"}}  # gallery: the local ui_check gate script; gateway_client: the fleet-gateway boundary (:4000 health probe, calls via fleet_loader)
    for name, path in MODULES.items():
        for kind, target in _imports(_tree(name)):
            root = target.split(".")[0]
            if root in allowed:
                assert name in allowed[root], f"{name}.py imports {target}"
    gallery = ast.unparse(_tree("gallery"))
    assert "tiiny " not in gallery  # the gate runs ui_check.py, never the device binary


def test_only_pipeline_imports_the_run_of_a_step_and_only_cli_imports_pipeline():
    for name in MODULES:
        for kind, target in _imports(_tree(name)):
            module, _, attribute = target.partition(".")
            if module in STEP_MODULES and attribute.split(".")[0] == "run":
                assert name == "pipeline", f"{name}.py imports {target}"
            if module == "pipeline":
                assert name in ("cli", "__main__"), f"{name}.py imports pipeline"


def test_command_builders_never_emit_unload_and_the_binary_name_lives_in_one_place():
    for name in MODULES:
        tree = _tree(name)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("build_"):
                assert "unload" not in ast.unparse(node), f"{name}.{node.name}"
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.strip() == "tiiny":
                assert name == "tiiny_client", f"{name}.py hard-codes the tiiny binary"
            if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) and node.value.attr == "argv":
                pytest.fail(f"{name}.py reads sys.argv")


def test_canvas_width_literal_lives_only_in_config():
    for name, path in MODULES.items():
        if name != "config":
            assert "832" not in path.read_text(encoding="utf-8"), f"{name}.py contains the literal 832"
