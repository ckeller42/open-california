"""Join the overview and the detail render into the labelled docs image. Needs Pillow."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
W = Image.open(OUT / "overview.png").convert("RGB").crop((190, 120, 1470, 920))
D = Image.open(OUT / "detail.png").convert("RGB").resize((800, 800), Image.LANCZOS)
c = Image.new("RGB", (2100, 800), "white")
c.paste(W, (0, 0))
c.paste(D, (1300, 0))
d = ImageDraw.Draw(c)
O = (255, 110, 0)
F = ImageFont.load_default(34)
x, y = 1096 - 190, 357 - 120
r = 34
d.ellipse([x - r, y - r, x + r, y + r], outline=O, width=6)
d.line([(x + r * 0.8, y - r * 0.6), (1300, 60)], fill=O, width=4)
d.line([(x + r * 0.8, y + r * 0.6), (1300, 740)], fill=O, width=4)
d.rectangle([1300, 0, 2099, 799], outline=O, width=6)


def lab(t, p, to=None):
    b = d.textbbox(p, t, font=F)
    b = (b[0] - 12, b[1] - 9, b[2] + 12, b[3] + 9)
    if to:
        d.line([((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), to], fill="white", width=4)
    d.rounded_rectangle(b, 8, fill=(20, 24, 32))
    d.text(p, t, font=F, fill="white")


lab("Thermometer", (1790, 560), (1300 + 490 * 0.8, 535 * 0.8))
lab("Awning, rear end", (1325, 650))
lab("Pop-up roof", (1840, 200))
lab("front", (24, 740))
lab("rear", (1180, 740))
c = c.resize((1600, 610), Image.LANCZOS)
c.save(HERE.parents[1] / "docs/assets/outside-thermometer-position.jpg", quality=88, optimize=True)
