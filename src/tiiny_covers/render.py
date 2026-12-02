"""The `render` phase: one PNG per prompt through the Tiiny image model, sequentially, skipping existing renders."""

from __future__ import annotations

import time

from PIL import Image, ImageStat

from tiiny_covers.config import BookConfig
from tiiny_covers.paths import BookPaths
from tiiny_covers.prompts import load
from tiiny_covers.tiiny_client import RunContext, build_image_cmd, format_cmd

STEP = "render"


def pending(paths: BookPaths, names: tuple[str, ...] = ()) -> list[tuple[str, str]]:
    """(name, prompt) pairs still to render: everything not on disk, plus the `names` asked for (redo)."""
    return [(n, e["prompt"]) for n, e in sorted(load(paths).items()) if n in names or not paths.render(n).is_file()]


def plan(paths: BookPaths, config: BookConfig) -> list[str]:
    """The exact image commands a run would execute (prompt text summarised)."""
    return [format_cmd(build_image_cmd(f"<prompt: {len(prompt)} chars>", paths.render(name), config.model("image"),
                                       f"{config.image_size[0]}x{config.image_size[1]}", config.image_steps)) for name, prompt in pending(paths)]


def is_blank(path, min_std: float) -> bool:
    stat = ImageStat.Stat(Image.open(path).convert("L"))
    return stat.stddev[0] < min_std


def run(paths: BookPaths, config: BookConfig, ctx: RunContext, names: tuple[str, ...] = ()) -> str:
    todo = pending(paths, names)
    skipped = len(load(paths)) - len(todo)
    for name, prompt in todo:
        started = time.monotonic()
        ctx.log(f"[render] {name}: {config.model('image')} {config.image_size[0]}x{config.image_size[1]}, {config.image_steps} steps")
        ctx.client.run_image(prompt, paths.render(name), config.model("image"), f"{config.image_size[0]}x{config.image_size[1]}",
                             config.image_steps, config.call_timeout)
        ctx.log(f"[render] {name}: {time.monotonic() - started:.1f}s")
    return f"{len(todo)} renders, {skipped} skipped"


def validate(paths: BookPaths, config: BookConfig) -> list[str]:
    entries = load(paths)
    if not entries:
        return ["no prompts"]
    problems, size = [], f"{config.image_size[0]}x{config.image_size[1]}"
    for name in sorted(entries):
        path = paths.render(name)
        if not path.is_file():
            problems.append(f"render {name}: missing")
            continue
        with Image.open(path) as img:
            if f"{img.width}x{img.height}" != size:
                problems.append(f"render {name}: {img.width}x{img.height}, expected {size}")
            elif is_blank(path, config.min_std):
                problems.append(f"render {name}: blank")
    return problems
