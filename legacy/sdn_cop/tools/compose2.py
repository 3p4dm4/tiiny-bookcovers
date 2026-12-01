"""Impagina le copertine v2: autore in alto, titolo grande nello spazio vuoto, sottotitolo piccolo."""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageStat
sys.path.insert(0, str(Path(__file__).parent))
from compose import sheet
from enlarge import enlarge

F = "/usr/share/fonts/truetype/noto/"
TITLE = ImageFont.truetype(F + "NotoSerifDisplay-Regular.ttf", 124)
SUB = ImageFont.truetype(F + "NotoSerif-Italic.ttf", 26)
AUTH = ImageFont.truetype("~/.fonts/Montserrat-Regular.ttf", 30)
SUBTITLE = ["Un viaggio interiore per cambiare prospettiva", "e ritrovare la propria luce"]


def spaced(d, y, text, font, fill, track=6):
    w = sum(d.textlength(c, font=font) for c in text) + track * (len(text) - 1)
    x = (832 - w) / 2
    for c in text:
        d.text((x, y), c, font=font, fill=fill)
        x += d.textlength(c, font=font) + track


def compose(src, dst):
    img = Image.open(src).convert("RGB")
    dark = ImageStat.Stat(img.crop((0, 0, 832, 400)).convert("L")).mean[0] < 120
    if dark:
        sole, rest, auth, sub = (244, 190, 92), (246, 236, 214), (230, 220, 200), (214, 200, 175)
    else:
        sole, rest, auth, sub = (196, 120, 38), (28, 40, 78), (60, 60, 70), (70, 70, 85)
    d = ImageDraw.Draw(img)
    spaced(d, 58, "A. N. OTHER", AUTH, auth)
    parts = [("Cenere ", sole), ("e sole", rest)]
    w = sum(d.textlength(t, font=TITLE) for t, _ in parts)
    x = (832 - w) / 2
    for t, c in parts:
        d.text((x, 105), t, font=TITLE, fill=c)
        x += d.textlength(t, font=TITLE)
    for i, line in enumerate(SUBTITLE):
        lw = d.textlength(line, font=SUB)
        d.text(((832 - lw) / 2, 270 + i * 36), line, font=SUB, fill=sub)
    img.save(dst)


if __name__ == "__main__":
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(exist_ok=True)
    done = []
    for f in sorted(src.glob("[LD]*.png")):
        enlarge(f, out / f.name)
        compose(out / f.name, out / f.name)
        done.append(out / f.name)
    sheet(done, out / "CONFRONTO.png", cols=3)
    sheet(done, out / "MINIATURE_160px.png", cols=6, w=160)
    print(len(done), "copertine")
