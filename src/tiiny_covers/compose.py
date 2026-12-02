"""Cover composition with Pillow: enlarge the emblem, typeset the title block, build the contact sheets.

Port of legacy/sdn_cop/tools/{enlarge,compose2,compose}.py. Every number comes from the book config
(`[emblem]`, `[typography]`, `[sheets]`); nothing about the canvas is hard-coded here.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Mapping

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageStat

from tiiny_covers.config import BookConfig
from tiiny_covers.paths import BookPaths
from tiiny_covers.tiiny_client import RunContext

STEP = "compose"
CELL_GAP = 20
LABEL_HEIGHT = 40


def load_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(os.path.expanduser(path), size)


def _canvas(img: Image.Image, width: int, height: int) -> None:
    if img.size != (width, height):
        raise ValueError(f"render is {img.size[0]}x{img.size[1]}, configured canvas is {width}x{height}")


def _median_background(img: Image.Image, width: int, band_h: int) -> tuple[int, int, int]:
    return tuple(int(v) for v in ImageStat.Stat(img.crop((0, 0, width, band_h))).median)


def enlarge_emblem(src: Path, dst: Path, emblem: Mapping[str, Any], width: int, height: int) -> bool:
    """Find the motif below the title band by background difference and paste it enlarged; True when enlarged."""
    img = Image.open(src).convert("RGB")
    _canvas(img, width, height)
    top = int(emblem["top"])
    diff = ImageChops.difference(img, Image.new("RGB", img.size, _median_background(img, width, int(emblem["band_h"])))).convert("L")
    mask = diff.point(lambda v: 255 if v > emblem["threshold"] else 0).filter(ImageFilter.MinFilter(5))
    box = mask.crop((0, top, width, height)).getbbox()
    if box is None:
        img.save(dst)
        return False
    pad = int(emblem["pad"])
    x0, y0, x1, y1 = max(0, box[0] - pad), max(top, box[1] + top - pad), min(width, box[2] + pad), min(height, box[3] + top + pad)
    crop = img.crop((x0, y0, x1, y1))
    k = min(emblem["max_w"] / crop.width, emblem["max_h"] / crop.height, emblem["max_scale"])
    if k <= emblem["min_scale"]:
        img.save(dst)
        return False
    big = crop.resize((int(crop.width * k), int(crop.height * k)), Image.LANCZOS)
    m = int(emblem["feather"])
    feather = Image.new("L", big.size, 0)
    feather.paste(255, (m, m, big.width - m, big.height - m))
    feather = feather.filter(ImageFilter.GaussianBlur(m / 2))
    px = (width - big.width) // 2
    py = min(height - big.height - int(emblem["bottom_margin"]), max(top + 10, int(emblem["cy"]) - big.height // 2))
    canvas = img.copy()
    canvas.paste(big, (max(0, px), max(0, py)), feather)
    canvas.save(dst)
    return True


def is_dark(img: Image.Image, width: int, top: int, threshold: int) -> bool:
    return ImageStat.Stat(img.crop((0, 0, width, top)).convert("L")).mean[0] < threshold


def _draw_tracked(d: ImageDraw.ImageDraw, y: float, text: str, font: ImageFont.FreeTypeFont, fill: tuple, width: int, track: int) -> None:
    total = sum(d.textlength(c, font=font) for c in text) + track * (len(text) - 1)
    x = (width - total) / 2
    for ch in text:
        d.text((x, y), ch, font=font, fill=fill)
        x += d.textlength(ch, font=font) + track


def typeset(img: Image.Image, typo: Mapping[str, Any], title_parts: tuple[str, ...], subtitle: tuple[str, ...],
            author: str, width: int) -> Image.Image:
    """Author on top, bicolor title, subtitle lines; the palette follows the ground (in place)."""
    palette = typo["palette_dark"] if is_dark(img, width, int(typo["title_y"]), int(typo["dark_threshold"])) else typo["palette_light"]
    d = ImageDraw.Draw(img)
    _draw_tracked(d, typo["author_y"], author.upper(), load_font(typo["author_font"], typo["author_size"]),
                  tuple(palette["author"]), width, int(typo["author_tracking"]))
    title_font = load_font(typo["title_font"], typo["title_size"])
    parts = list(title_parts)
    widths = [d.textlength(t, font=title_font) for t in parts]
    x = (width - sum(widths)) / 2
    for i, (text, w) in enumerate(zip(parts, widths)):
        d.text((x, typo["title_y"]), text, font=title_font, fill=tuple(palette["sole"] if i == 0 else palette["rest"]))
        x += w
    sub_font = load_font(typo["subtitle_font"], typo["subtitle_size"])
    for i, line in enumerate(subtitle):
        d.text(((width - d.textlength(line, font=sub_font)) / 2, typo["subtitle_y"] + i * typo["subtitle_leading"]), line,
               font=sub_font, fill=tuple(palette["subtitle"]))
    return img


def compose_cover(src: Path, dst: Path, config: BookConfig) -> bool:
    width, height = config.image_size
    enlarged = enlarge_emblem(src, dst, config.emblem, width, height)
    img = Image.open(dst).convert("RGB")
    typeset(img, config.typography, config.title_parts, config.subtitle, config.author, width)
    img.save(dst)
    return enlarged


def sheet_size(count: int, cols: int, width: int, cover_w: int, cover_h: int) -> tuple[int, int]:
    rows = (count + cols - 1) // cols
    return cols * (width + CELL_GAP) + CELL_GAP, rows * (int(width * cover_h / cover_w) + LABEL_HEIGHT + CELL_GAP) + CELL_GAP


def sheet(files: list[Path], dst: Path, sheet_cfg: Mapping[str, Any], label_font: str, label_size: int,
          cover_w: int, cover_h: int) -> Path:
    cols, w = int(sheet_cfg["cols"]), int(sheet_cfg["width"])
    h = int(w * cover_h / cover_w)
    out = Image.new("RGB", sheet_size(len(files), cols, w, cover_w, cover_h), (245, 245, 245))
    d = ImageDraw.Draw(out)
    font = load_font(label_font, label_size)
    for i, f in enumerate(files):
        x, y = CELL_GAP + (i % cols) * (w + CELL_GAP), CELL_GAP + (i // cols) * (h + LABEL_HEIGHT + CELL_GAP)
        out.paste(Image.open(f).convert("RGB").resize((w, h)), (x, y))
        d.text((x, y + h + 8), f.stem.replace("_", " "), font=font, fill=(30, 30, 30))
    out.save(dst)
    return dst


def run(paths: BookPaths, config: BookConfig, ctx: RunContext) -> str:
    width, height = config.image_size
    renders = sorted(paths.renders.glob("*.png"))
    if not renders:
        raise FileNotFoundError(f"no renders in {paths.renders}")
    paths.covers.mkdir(parents=True, exist_ok=True)
    covers = []
    for render in renders:
        cover = paths.cover(render.stem)
        if compose_cover(render, cover, config):
            ctx.log(f"  {render.stem}: emblem enlarged")
        covers.append(cover)
    sheets = config.sheets
    sheet(covers, paths.confronto, sheets["confronto"], sheets["label_font"], sheets["label_size"], width, height)
    sheet(covers, paths.miniature, sheets["miniature"], sheets["label_font"], sheets["label_size"], width, height)
    return f"{len(covers)} covers"


def validate(paths: BookPaths, config: BookConfig) -> list[str]:
    width, height = config.image_size
    renders = sorted(paths.renders.glob("*.png"))
    if not renders:
        return ["no renders"]
    problems = []
    for render in renders:
        cover = paths.cover(render.stem)
        if not cover.is_file():
            problems.append(f"missing cover for {render.stem}")
        elif Image.open(cover).size != (width, height):
            problems.append(f"cover {cover.name} is not {width}x{height}")
    expected = {
        paths.confronto: sheet_size(len(renders), config.sheets["confronto"]["cols"], config.sheets["confronto"]["width"], width, height),
        paths.miniature: sheet_size(len(renders), config.sheets["miniature"]["cols"], config.sheets["miniature"]["width"], width, height),
    }
    for path, size in expected.items():
        if not path.is_file():
            problems.append(f"missing {path.name}")
        elif Image.open(path).size != size:
            problems.append(f"{path.name} is {Image.open(path).size}, expected {size}")
    return problems
