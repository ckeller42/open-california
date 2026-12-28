"""Paint the van model's body textures (side, rear, front) into `out/`. Needs Pillow."""

import math
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).parent / "out"
OUT.mkdir(exist_ok=True)
S = 500
SS = 2
K = S * SS
WHITE = (226, 226, 222)
NAVY = (9, 16, 34)
GLASS = (4, 5, 7)
CH = (170, 172, 175)
GAP = (2, 2, 3)
BELT = 1.14


def canvas(w, h):
    im = Image.new("RGB", (int(w * K), int(h * K)), WHITE)
    d = ImageDraw.Draw(im)

    def f(p):
        return [(x * K, (h - z) * K) for x, z in p]

    d.polygon(f([(0, 0), (w, 0), (w, BELT), (0, BELT)]), fill=NAVY)
    d.polygon(f([(0, BELT - 0.012), (w, BELT - 0.012), (w, BELT + 0.012), (0, BELT + 0.012)]), fill=CH)
    return im, d, f


def save(im, n):
    im.resize((im.width // SS, im.height // SS), Image.LANCZOS).save(OUT / n)


def rpoly(d, f, pts, r, fill):
    # rounded polygon: inset polygon stroked with round joints
    d.polygon(f(pts), fill=fill)
    q = f(pts)
    d.line(q + [q[0], q[1]], fill=fill, width=int(2 * r * K), joint="curve")


H = 2.1
DIM = (16, 18, 22)
RED = (120, 7, 14)
LIT = (205, 210, 215)
SEAM = (150, 150, 148)


def A(x, y, q, a, b):
    return [
        (
            x + q * math.cos(math.radians(a + (b - a) * i / 10)),
            y + q * math.sin(math.radians(a + (b - a) * i / 10)),
        )
        for i in range(11)
    ]


# side, x = 0 front .. 5.2 rear
im, d, f = canvas(5.2, H)
d.polygon(f([(0, 0.99), (0.16, 0.99), (0.95, BELT), (0, BELT + 0.03)]), fill=WHITE)
d.line(f([(0.16, 0.99), (0.95, BELT)]), fill=CH, width=int(0.02 * K))
rpoly(
    d,
    f,
    [
        (1.06, 1.335),
        *A(4.47, 1.505, 0.17, -90, 0),
        *A(4.56, 1.655, 0.08, 0, 90),
        (2.40, 1.75),
        (2.20, 1.735),
        (1.96, 1.67),
    ],
    0.02,
    GLASS,
)
d.line(f([(1.50, 1.335), (1.98, 1.655)]), fill=DIM, width=int(0.045 * K))
for x in (2.42, 3.60):
    d.line(f([(x, 1.335), (x, 1.735)]), fill=DIM, width=int(0.02 * K))
d.rounded_rectangle(
    [2.62 * K, (H - 1.68) * K, 2.98 * K, (H - 1.40) * K], int(0.04 * K), outline=DIM, width=int(0.008 * K)
)
for a in (
    [(2.42, 0.34), (2.42, 1.32)],
    [(3.60, 0.75), (3.60, 1.32)],
    [(1.45, 0.34), (1.45, 1.30)],
    [(4.72, 1.20), (4.72, 1.80)],
):
    d.line(f(a), fill=GAP if a[0][0] != 4.72 else SEAM, width=int(0.009 * K))
d.line(f([(4.40, 0.72), (4.92, 0.90)]), fill=GAP, width=int(0.008 * K))
d.line(f([(1.40, 0.30), (3.58, 0.30)]), fill=CH, width=int(0.022 * K))
for x in (2.16, 2.53):
    d.rounded_rectangle(
        [x * K, (H - 1.245) * K, (x + 0.2) * K, (H - 1.205) * K],
        int(0.02 * K),
        fill=(200, 200, 197),
        outline=SEAM,
        width=int(0.004 * K),
    )
d.rounded_rectangle(
    [3.74 * K, (H - 1.04) * K, 4.02 * K, (H - 0.87) * K], int(0.05 * K), outline=GAP, width=int(0.008 * K)
)
d.polygon(f([(4.72, 1.12), (5.2, 1.10), (5.2, 0.97), (4.86, 0.97)]), fill=RED)
d.line(f([(4.72, 1.125), (5.2, 1.115)]), fill=(200, 90, 95), width=int(0.012 * K))
save(im, "side.png")
# rear / front, y = -1.0 .. 1.0 -> 0..2
im, d, f = canvas(2.0, H)
rpoly(d, f, [(0.21, 1.32), (1.79, 1.32), (1.70, 1.80), (0.30, 1.80)], 0.015, GLASS)
rpoly(d, f, [(0.31, 1.36), (1.69, 1.36), (1.62, 1.70), (0.38, 1.70)], 0.02, DIM)
d.line(f([(1.0, 1.385), (1.36, 1.40)]), fill=GAP, width=int(0.02 * K))
for m in (lambda x: x, lambda x: 2 - x):
    d.polygon(f([(m(0), 0.97), (m(0.42), 0.98), (m(0.52), 1.06), (m(0.46), 1.10), (m(0), 1.11)]), fill=RED)
    d.line(f([(m(0), 1.115), (m(0.46), 1.105)]), fill=(200, 90, 95), width=int(0.012 * K))
    d.line(f([(m(0.12), 0.33), (m(0.46), 0.31)]), fill=RED, width=int(0.02 * K))
    d.line(f([(m(0.20), 0.97), (m(0.21), 0.62)]), fill=GAP, width=int(0.009 * K))
d.line(f([(0.22, 0.615), (1.78, 0.615)]), fill=CH, width=int(0.028 * K))
d.rounded_rectangle([0.70 * K, (H - 0.90) * K, 1.30 * K, (H - 0.76) * K], int(0.02 * K), fill=(6, 10, 22))
save(im, "rear.png")
im, d, f = canvas(2.0, H)
d.rectangle([0, (H - 1.2) * K, 2 * K, (H - 0.99) * K], fill=WHITE)
rpoly(d, f, [(0.16, 1.36), (1.84, 1.36), (1.68, 1.78), (0.32, 1.78)], 0.03, GLASS)
d.rectangle([0.3 * K, (H - 0.955) * K, 1.7 * K, (H - 0.90) * K], fill=CH)
for m in (lambda x: x, lambda x: 2 - x):
    d.polygon(f([(m(0.02), 1.0), (m(0.10), 0.86), (m(0.50), 0.86), (m(0.62), 0.96)]), fill=LIT)
d.polygon(f([(0.12, 0.68), (1.88, 0.68), (1.80, 0.56), (0.20, 0.56)]), fill=GAP)
d.polygon(f([(0.16, 0.46), (1.84, 0.46), (1.70, 0.32), (0.30, 0.32)]), fill=GAP)
save(im, "front.png")
