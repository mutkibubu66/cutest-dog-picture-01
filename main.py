#!/usr/bin/env python3
"""Cutest Dog Picture Showdown — make.fun entry.

A pure-stdlib Python program that draws a cute golden-retriever puppy
portrait (1024x1024 PNG) with a small hand-rolled software renderer:
scanline-filled circles, ellipses and polygons, plus a hand-rolled PNG
writer (zlib + struct). No third-party packages, no randomness — the
output is fully deterministic.

Writes:
  dog.png   next to this script (and entry.png, same image)
  /output/dog.png and /output/entry.png when /output exists
"""

import math
import os
import struct
import sys
import zlib

W = 1024
H = 1024

# ---------------------------------------------------------------- palette
BG_TOP = (255, 214, 226)      # soft pink
BG_BOT = (255, 243, 220)      # warm cream
HALO = (255, 248, 236)        # pale halo behind the head
HEART = (255, 182, 201)       # background hearts
HEART_SOFT = (255, 205, 218)
PAW = (247, 201, 212)         # paw prints
GOLD_DARK = (198, 132, 52)    # outline / ear shadow
GOLD = (233, 169, 75)         # head fur
GOLD_LIGHT = (245, 196, 116)  # forehead highlight
EAR = (214, 143, 58)          # floppy ears
EAR_INNER = (176, 108, 44)
MUZZLE = (251, 238, 211)      # cream muzzle
EYE = (43, 26, 18)            # dark glossy eyes
NOSE = (58, 35, 32)
MOUTH = (122, 46, 46)         # open smile interior
TONGUE = (255, 143, 163)
TONGUE_DARK = (244, 110, 138)
BLUSH = (255, 158, 181)
BOW = (230, 57, 70)
BOW_DARK = (196, 38, 52)
WHITE = (255, 255, 255)
SHADOW = (232, 190, 150)


# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.rows = [bytearray(w * 3) for _ in range(h)]

    def _blend_row(self, y, x0, x1, color, alpha=1.0):
        """Fill row y, columns x0..x1 inclusive, with color (optionally blended)."""
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        row = self.rows[y]
        if alpha >= 1.0:
            r, g, b = color
            row[x0 * 3:(x1 + 1) * 3] = bytes((r, g, b)) * (x1 - x0 + 1)
        else:
            r, g, b = color
            ia = 1.0 - alpha
            for x in range(x0, x1 + 1):
                i = x * 3
                row[i] = int(r * alpha + row[i] * ia)
                row[i + 1] = int(g * alpha + row[i + 1] * ia)
                row[i + 2] = int(b * alpha + row[i + 2] * ia)

    def vgrad(self, top, bottom):
        for y in range(self.h):
            t = y / (self.h - 1)
            c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self._blend_row(y, 0, self.w - 1, c)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        for y in range(cy - ry, cy + ry + 1):
            dy = (y - cy) / ry
            if abs(dy) > 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self._blend_row(y, int(cx - dx), int(cx + dx), color, alpha)

    def ring(self, cx, cy, r, thickness, color, alpha=1.0):
        for y in range(cy - r, cy + r + 1):
            dy = (y - cy) / r
            if abs(dy) > 1:
                continue
            dx = r * math.sqrt(1 - dy * dy)
            ri = r - thickness
            if abs(dy) < ri / r:
                dxi = ri * math.sqrt(1 - (dy * r / ri) ** 2)
                self._blend_row(y, int(cx - dx), int(cx - dxi), color, alpha)
                self._blend_row(y, int(cx + dxi), int(cx + dx), color, alpha)
            else:
                self._blend_row(y, int(cx - dx), int(cx + dx), color, alpha)

    def polygon(self, pts, color, alpha=1.0):
        """Scanline fill of a simple polygon (even-odd)."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        y0, y1 = int(min(ys)), int(max(ys))
        n = len(pts)
        for y in range(y0, y1 + 1):
            xs = []
            for i in range(n):
                x1, y1p = pts[i]
                x2, y2p = pts[(i + 1) % n]
                if y1p == y2p:
                    continue
                if (y1p <= y < y2p) or (y2p <= y < y1p):
                    t = (y - y1p) / (y2p - y1p)
                    xs.append(x1 + t * (x2 - x1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._blend_row(y, int(xs[i]), int(xs[i + 1]), color, alpha)

    def ellipse_poly(self, cx, cy, rx, ry, rot_deg, color, alpha=1.0):
        """Rotated ellipse as a 64-gon."""
        rot = math.radians(rot_deg)
        cr, sr = math.cos(rot), math.sin(rot)
        pts = []
        for k in range(64):
            a = 2 * math.pi * k / 64
            x = rx * math.cos(a)
            y = ry * math.sin(a)
            pts.append((cx + x * cr - y * sr, cy + x * sr + y * cr))
        self.polygon(pts, color, alpha)

    def thick_line(self, x1, y1, x2, y2, width, color, alpha=1.0):
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        if L == 0:
            return
        nx, ny = -dy / L * width / 2, dx / L * width / 2
        self.polygon([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                      (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color, alpha)


# ---------------------------------------------------------------- shapes
def heart(cv, cx, cy, s, color, alpha=1.0):
    """Small heart from two circles + a triangle."""
    cv.circle(cx - int(0.45 * s), cy - int(0.15 * s), int(0.55 * s), color, alpha)
    cv.circle(cx + int(0.45 * s), cy - int(0.15 * s), int(0.55 * s), color, alpha)
    cv.polygon([(cx - int(0.95 * s), cy - int(0.05 * s)),
                (cx + int(0.95 * s), cy - int(0.05 * s)),
                (cx, cy + int(1.05 * s))], color, alpha)


def paw(cv, cx, cy, s, color, alpha=1.0):
    cv.ellipse(cx, cy + int(0.45 * s), int(0.55 * s), int(0.42 * s), color, alpha)
    for dx, dy in ((-0.55, -0.35), (-0.18, -0.55), (0.18, -0.55), (0.55, -0.35)):
        cv.circle(cx + int(dx * s), cy + int(dy * s), int(0.22 * s), color, alpha)


def draw():
    cv = Canvas(W, H)

    # ---- background: soft pastel gradient
    cv.vgrad(BG_TOP, BG_BOT)

    # ---- faint background hearts and paws
    for (x, y, s) in [(110, 150, 34), (905, 120, 28), (940, 760, 30),
                      (80, 830, 26), (300, 90, 20), (700, 940, 24),
                      (150, 480, 18), (880, 470, 20)]:
        heart(cv, x, y, s, HEART_SOFT, 0.55)
    paw(cv, 180, 930, 42, PAW, 0.5)
    paw(cv, 850, 880, 36, PAW, 0.5)
    paw(cv, 930, 300, 30, PAW, 0.45)
    paw(cv, 90, 300, 30, PAW, 0.45)

    # ---- soft halo behind the head
    cv.circle(512, 545, 385, HALO)
    cv.ring(512, 545, 385, 10, (255, 228, 210), 0.6)

    # ---- floppy ears (behind head)
    cv.ellipse_poly(238, 500, 105, 215, 24, EAR)
    cv.ellipse_poly(786, 500, 105, 215, -24, EAR)
    cv.ellipse_poly(258, 505, 62, 160, 24, EAR_INNER)
    cv.ellipse_poly(766, 505, 62, 160, -24, EAR_INNER)

    # ---- head outline + head
    cv.ellipse(512, 545, 318, 300, GOLD_DARK)
    cv.ellipse(512, 545, 308, 290, GOLD)
    # forehead highlight
    cv.ellipse(512, 420, 200, 120, GOLD_LIGHT, 0.55)

    # ---- forehead tuft
    cv.polygon([(452, 268), (486, 268), (466, 218)], GOLD_DARK)
    cv.polygon([(492, 258), (528, 258), (510, 205)], GOLD_DARK)
    cv.polygon([(534, 268), (570, 268), (556, 220)], GOLD_DARK)

    # ---- muzzle
    cv.ellipse(512, 672, 178, 122, MUZZLE)
    cv.ellipse(512, 640, 150, 88, (253, 243, 224))

    # ---- blush cheeks
    cv.ellipse(318, 648, 58, 34, BLUSH, 0.75)
    cv.ellipse(706, 648, 58, 34, BLUSH, 0.75)

    # ---- eyes: big, dark, glossy (no brows — bare eyes read cuter)
    for ex in (398, 626):
        cv.circle(ex, 505, 56, EYE)
        cv.circle(ex - 18, 485, 17, WHITE)        # big sparkle
        cv.circle(ex + 16, 522, 8, WHITE)         # small sparkle

    # ---- nose: soft rounded triangle
    cv.polygon([(452, 596), (572, 596), (548, 648), (512, 660), (476, 648)],
               NOSE)
    cv.ellipse(512, 622, 62, 26, NOSE)
    cv.ellipse(492, 610, 20, 10, (120, 90, 88), 0.8)  # nose shine
    # nose bridge line down to the mouth
    cv.thick_line(512, 655, 512, 688, 6, NOSE)

    # ---- open smiling mouth + tongue (smaller, wider — a happy smile)
    cv.ellipse(512, 712, 74, 50, MOUTH)
    cv.ellipse(512, 730, 44, 32, TONGUE)
    cv.ellipse(512, 720, 26, 12, TONGUE_DARK, 0.55)
    # smile creases from the mouth corners
    cv.thick_line(442, 692, 462, 716, 6, (150, 80, 40))
    cv.thick_line(582, 692, 562, 716, 6, (150, 80, 40))

    # ---- whisker dots on the muzzle
    for (x, y) in [(392, 668), (404, 700), (632, 668), (620, 700),
                    (380, 690), (644, 690)]:
        cv.circle(x, y, 4, (190, 140, 90))

    # ---- little red bow on the right ear
    bx, by = 724, 348
    cv.polygon([(bx, by), (bx - 62, by - 34), (bx - 62, by + 34)], BOW)
    cv.polygon([(bx, by), (bx + 62, by - 34), (bx + 62, by + 34)], BOW)
    cv.polygon([(bx, by), (bx - 62, by - 34), (bx - 62, by + 34)], BOW_DARK, 0.25)
    cv.circle(bx, by, 18, BOW_DARK)
    cv.circle(bx - 5, by - 5, 6, (255, 140, 150), 0.9)

    # ---- gentle shadow under the chin
    cv.ellipse(512, 858, 210, 26, SHADOW, 0.35)

    return cv


# ---------------------------------------------------------------- PNG write
def _chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data +
            struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def write_png(cv, path):
    raw = bytearray()
    for row in cv.rows:
        raw.append(0)  # filter: none
        raw += row
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) +
           _chunk(b"IDAT", zlib.compress(bytes(raw), 6)) +
           _chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    cv = draw()
    here = os.path.dirname(os.path.abspath(__file__))
    # In the grader the repo lives read-only at /bot and the working
    # directory is /: write to MAKEFUN_OUTPUT_DIR (/output) first, and
    # only also try next to main.py when that directory is writable.
    outdir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if not outdir or not os.path.isdir(outdir):
        outdir = "/output" if os.path.isdir("/output") else here
    paths = [os.path.join(outdir, "dog.png"),
             os.path.join(outdir, "entry.png")]
    if outdir != here:
        paths += [os.path.join(here, "dog.png"),
                  os.path.join(here, "entry.png")]
    wrote = []
    for p in paths:
        try:
            size = write_png(cv, p)
        except OSError as exc:
            print(f"skip {p}: {exc}")
            continue
        wrote.append(p)
        print(f"wrote {p} ({W}x{H}, {size} bytes)")
    if not wrote:
        raise SystemExit("could not write any PNG output")
    print(f"done: {W}x{H} PNG")


if __name__ == "__main__":
    main()
