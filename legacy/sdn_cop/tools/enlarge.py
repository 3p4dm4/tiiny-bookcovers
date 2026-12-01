"""Ingrandisce l'emblema (zona sotto il titolo che si stacca dal fondo) e lo ricentra con bordi sfumati."""
import sys
from pathlib import Path
from PIL import Image, ImageChops, ImageFilter, ImageStat

TOP = 400  # sopra questa riga c'è il titolo


def enlarge(src, dst, max_w=600, max_h=780, cy=840):
    img = Image.open(src).convert("RGB")
    bg = tuple(int(v) for v in ImageStat.Stat(img.crop((0, 0, 832, 120))).median)
    diff = ImageChops.difference(img, Image.new("RGB", img.size, bg)).convert("L")
    mask = diff.point(lambda v: 255 if v > 38 else 0).filter(ImageFilter.MinFilter(5))
    box = mask.crop((0, TOP, 832, 1280)).getbbox()
    if not box:
        img.save(dst)
        return
    x0, y0, x1, y1 = box[0], box[1] + TOP, box[2], box[3] + TOP
    pad = 30
    x0, y0, x1, y1 = max(0, x0 - pad), max(TOP, y0 - pad), min(832, x1 + pad), min(1280, y1 + pad)
    crop = img.crop((x0, y0, x1, y1))
    k = min(max_w / crop.width, max_h / crop.height, 2.2)
    if k <= 1.05:
        img.save(dst)
        return
    big = crop.resize((int(crop.width * k), int(crop.height * k)), Image.LANCZOS)
    feather = Image.new("L", big.size, 0)
    m = 40
    feather.paste(255, (m, m, big.width - m, big.height - m))
    feather = feather.filter(ImageFilter.GaussianBlur(m / 2))
    canvas = img.copy()
    px = (832 - big.width) // 2
    py = min(1280 - big.height - 20, max(TOP + 10, cy - big.height // 2))
    canvas.paste(big, (px, py), feather)
    canvas.save(dst)


if __name__ == "__main__":
    enlarge(sys.argv[1], sys.argv[2])
