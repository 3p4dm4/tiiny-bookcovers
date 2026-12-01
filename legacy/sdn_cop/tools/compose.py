"""Aggiunge titolo, sottotitolo e autore alle illustrazioni e crea il foglio di confronto."""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageStat

F = "/usr/share/fonts/truetype/noto/"
TITLE = ImageFont.truetype(F + "NotoSerifDisplay-Regular.ttf", 112)
SUB = ImageFont.truetype(F + "NotoSerif-Italic.ttf", 27)
AUTH = ImageFont.truetype("~/.fonts/Montserrat-SemiBold.ttf", 34)
SUBTITLE = ["Un viaggio interiore per cambiare prospettiva", "e ritrovare la propria luce"]


def centered(d, y, text, font, fill):
    w = d.textlength(text, font=font)
    d.text(((832 - w) / 2, y), text, font=font, fill=fill)


def compose(src, dst):
    img = Image.open(src).convert("RGB")
    top_lum = ImageStat.Stat(img.crop((0, 0, 832, 360)).convert("L")).mean[0]
    dark_bg = top_lum < 140
    ink, soft = ((250, 240, 220), (235, 220, 190)) if dark_bg else ((25, 25, 40), (60, 55, 60))
    shade = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    for y in range(380):  # velo graduale sotto il testo per leggibilità
        a = int(150 * (1 - y / 380)) if dark_bg else int(110 * (1 - y / 380))
        sd.line([(0, y), (832, y)], fill=(0, 0, 0, a) if dark_bg else (255, 250, 240, a))
    for y in range(1120, 1280):
        a = int(150 * (y - 1120) / 160) if dark_bg else int(110 * (y - 1120) / 160)
        sd.line([(0, y), (832, y)], fill=(0, 0, 0, a) if dark_bg else (255, 250, 240, a))
    img = Image.alpha_composite(img.convert("RGBA"), shade)
    d = ImageDraw.Draw(img)
    centered(d, 70, "Cenere e sole", TITLE, ink)
    for i, line in enumerate(SUBTITLE):
        centered(d, 228 + i * 38, line, SUB, soft)
    centered(d, 1196, "A. N. OTHER", AUTH, ink)
    img.convert("RGB").save(dst)


def sheet(files, dst, cols=4, w=400):
    h = int(w * 1280 / 832)
    label = ImageFont.truetype("~/.fonts/Montserrat-Regular.ttf", 20)
    rows = (len(files) + cols - 1) // cols
    out = Image.new("RGB", (cols * (w + 20) + 20, rows * (h + 60) + 20), (245, 245, 245))
    d = ImageDraw.Draw(out)
    for i, f in enumerate(files):
        x, y = 20 + (i % cols) * (w + 20), 20 + (i // cols) * (h + 60)
        out.paste(Image.open(f).resize((w, h)), (x, y))
        d.text((x, y + h + 8), f.stem.replace("_", " "), font=label, fill=(30, 30, 30))
    out.save(dst)


if __name__ == "__main__":
    src_dir, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    out_dir.mkdir(exist_ok=True)
    done = []
    for f in sorted(src_dir.glob("0*.png")):
        compose(f, out_dir / f.name)
        done.append(out_dir / f.name)
    sheet(done, out_dir / "CONFRONTO.png")
    sheet(done, out_dir / "MINIATURE_160px.png", cols=8, w=160)
    print(len(done), "copertine")
