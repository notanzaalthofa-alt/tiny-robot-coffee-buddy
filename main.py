"""Tiny Robot Coffee Buddy - make.fun art jam entry.

Pure-stdlib Python. Draws a cute tiny robot holding a steaming cup of
coffee and writes ONE square PNG (1024x1024) to /output/entry.png
(or $MAKEFUN_OUTPUT_DIR/entry.png). Deterministic: fixed geometry,
no clock, no network, no randomness, no model calls.
"""

import math
import os
import struct
import zlib

SIZE = 1024          # output pixels (square)
SS = 2               # supersampling factor for smooth edges
HW = SIZE * SS       # hi-res buffer width/height

# ---------------------------------------------------------------- palette
BG_TOP = (255, 233, 207)     # warm cream
BG_BOT = (255, 208, 160)     # soft peach
GLOW = (255, 247, 232)       # halo behind the robot
TEAL = (121, 199, 184)       # robot body
TEAL_DK = (90, 168, 152)     # robot shading
TEAL_LT = (168, 222, 210)    # robot highlight
CREAM = (255, 246, 232)      # face panel / belly
SCREEN = (51, 64, 79)        # dark face screen
WHITE = (255, 255, 255)
INK = (46, 52, 64)           # pupils / outlines
BLUSH = (255, 158, 158)
CUP = (226, 112, 58)         # terracotta cup
CUP_DK = (196, 88, 40)
COFFEE = (74, 44, 26)
STEAM = (255, 255, 255)
ANT = (255, 179, 71)         # antenna ball
HEART = (255, 110, 110)
SHADOW = (146, 90, 52)

# Hi-res framebuffer (RGB, row-major).
buf = bytearray(HW * HW * 3)


def _idx(x, y):
    return (y * HW + x) * 3


def put(x, y, color):
    """Set one hi-res pixel (no bounds check needed by callers)."""
    if 0 <= x < HW and 0 <= y < HW:
        i = _idx(x, y)
        buf[i] = color[0]
        buf[i + 1] = color[1]
        buf[i + 2] = color[2]


def blend(x, y, color, alpha):
    """Alpha-blend one hi-res pixel (alpha 0..1)."""
    if 0 <= x < HW and 0 <= y < HW:
        i = _idx(x, y)
        a = alpha
        buf[i] = int(buf[i] * (1 - a) + color[0] * a)
        buf[i + 1] = int(buf[i + 1] * (1 - a) + color[1] * a)
        buf[i + 2] = int(buf[i + 2] * (1 - a) + color[2] * a)


def S(v):
    """Art-space (1024) coordinate -> hi-res coordinate."""
    return int(round(v * SS))


def fill_circle(cx, cy, r, color, alpha=1.0):
    cx, cy, r = S(cx), S(cy), S(r)
    r2 = r * r
    for y in range(max(0, cy - r), min(HW, cy + r + 1)):
        dy = y - cy
        dx = int(math.sqrt(max(0, r2 - dy * dy)))
        for x in range(max(0, cx - dx), min(HW, cx + dx + 1)):
            if alpha >= 1.0:
                put(x, y, color)
            else:
                blend(x, y, color, alpha)


def fill_ellipse(cx, cy, rx, ry, color, alpha=1.0):
    cx, cy, rx, ry = S(cx), S(cy), S(rx), S(ry)
    for y in range(max(0, cy - ry), min(HW, cy + ry + 1)):
        dy = (y - cy) / ry
        dx = int(rx * math.sqrt(max(0.0, 1.0 - dy * dy)))
        for x in range(max(0, cx - dx), min(HW, cx + dx + 1)):
            if alpha >= 1.0:
                put(x, y, color)
            else:
                blend(x, y, color, alpha)


def fill_rrect(x, y, w, h, r, color, alpha=1.0):
    """Filled rounded rectangle in art coords."""
    x0, y0, x1, y1 = S(x), S(y), S(x + w), S(y + h)
    r = S(r)
    for yy in range(max(0, y0), min(HW, y1)):
        for xx in range(max(0, x0), min(HW, x1)):
            # distance outside the inner rect
            dx = max(x0 + r - xx, 0, xx - (x1 - r))
            dy = max(y0 + r - yy, 0, yy - (y1 - r))
            if dx * dx + dy * dy <= r * r:
                if alpha >= 1.0:
                    put(xx, yy, color)
                else:
                    blend(xx, yy, color, alpha)


def fill_poly(points, color, alpha=1.0):
    """Filled polygon (art coords) via scanline fill."""
    pts = [(S(px), S(py)) for px, py in points]
    ys = [p[1] for p in pts]
    for y in range(max(0, min(ys)), min(HW, max(ys) + 1)):
        xs = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            for x in range(max(0, int(xs[i])), min(HW, int(xs[i + 1]) + 1)):
                if alpha >= 1.0:
                    put(x, y, color)
                else:
                    blend(x, y, color, alpha)


def thick_line(x1, y1, x2, y2, width, color, alpha=1.0):
    """A stroked line drawn as a chain of filled circles."""
    steps = max(2, int(math.hypot(x2 - x1, y2 - y1) * SS / 2) + 1)
    for i in range(steps + 1):
        t = i / steps
        fill_circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                    width / 2, color, alpha)


def arc(x, y, r, a0, a1, width, color, alpha=1.0):
    """Stroked circular arc (angles in radians)."""
    n = max(4, int(abs(a1 - a0) * r * SS / 3) + 1)
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        fill_circle(x + r * math.cos(a), y + r * math.sin(a),
                    width / 2, color, alpha)


def wavy_steam(x, y_top, y_bot, amp, color, alpha):
    """A gentle vertical wavy steam stroke."""
    n = 48
    prev = None
    for i in range(n + 1):
        t = i / n
        y = y_bot + (y_top - y_bot) * t
        xx = x + amp * math.sin(t * math.pi * 2.2)
        if prev is not None:
            thick_line(prev[0], prev[1], xx, y, 9, color, alpha)
        prev = (xx, y)


def paint_background():
    """Warm vertical gradient + soft glow halo + ground shadow."""
    for y in range(HW):
        t = y / (HW - 1)
        r = int(BG_TOP[0] + (BG_BOT[0] - BG_TOP[0]) * t)
        g = int(BG_TOP[1] + (BG_BOT[1] - BG_TOP[1]) * t)
        b = int(BG_TOP[2] + (BG_BOT[2] - BG_TOP[2]) * t)
        row = bytes((r, g, b)) * HW
        buf[y * HW * 3:(y + 1) * HW * 3] = row
    # soft halo behind the robot
    fill_circle(512, 500, 330, GLOW, alpha=0.55)
    fill_circle(512, 500, 250, GLOW, alpha=0.45)
    # ground shadow
    fill_ellipse(512, 872, 235, 42, SHADOW, alpha=0.28)
    # tiny floating dots / sparkles for coziness
    for (dx, dy, rr) in [(150, 190, 10), (880, 170, 12), (905, 330, 8),
                         (120, 420, 8), (830, 760, 9), (185, 720, 7),
                         (760, 130, 7), (270, 120, 6)]:
        fill_circle(dx, dy, rr, WHITE, alpha=0.5)
    # two little hearts floating near the top corners
    for (hx, hy, s) in [(205, 250, 13), (820, 235, 11)]:
        draw_heart(hx, hy, s, HEART, alpha=0.85)


def draw_heart(cx, cy, s, color, alpha=1.0):
    """Small heart from two circles + a triangle."""
    fill_circle(cx - s * 0.45, cy - s * 0.25, s * 0.55, color, alpha)
    fill_circle(cx + s * 0.45, cy - s * 0.25, s * 0.55, color, alpha)
    fill_poly([(cx - s, cy - s * 0.1), (cx + s, cy - s * 0.1),
               (cx, cy + s * 0.95)], color, alpha)


# ------------------------------------------------------------------- robot
def draw_robot():
    # antenna: stem + glowing ball
    thick_line(512, 252, 512, 178, 12, TEAL_DK)
    fill_circle(512, 168, 26, ANT, alpha=0.35)
    fill_circle(512, 168, 20, ANT)
    fill_circle(506, 162, 6, WHITE, alpha=0.9)

    # side ears / bolts
    fill_circle(356, 368, 26, TEAL_DK)
    fill_circle(668, 368, 26, TEAL_DK)
    fill_circle(356, 368, 12, CREAM)
    fill_circle(668, 368, 12, CREAM)

    # head: big rounded square
    fill_rrect(372, 250, 280, 240, 78, TEAL)
    # top highlight on the head
    fill_rrect(396, 266, 232, 34, 17, TEAL_LT, alpha=0.7)

    # face screen
    fill_rrect(404, 292, 216, 150, 52, SCREEN)

    # big happy eyes: white, dark pupil, sparkle highlight
    for ex in (462, 562):
        fill_circle(ex, 352, 34, WHITE)
        fill_circle(ex + 3, 356, 19, INK)
        fill_circle(ex - 5, 342, 8, WHITE)
        fill_circle(ex + 10, 364, 4, WHITE, alpha=0.9)
    # happy closed-eye lash arcs above the eyes
    arc(462, 356, 44, math.pi * 1.12, math.pi * 1.88, 7, INK)
    arc(562, 356, 44, math.pi * 1.12, math.pi * 1.88, 7, INK)
    # smile
    arc(512, 392, 26, math.pi * 0.15, math.pi * 0.85, 8, WHITE)
    # blush cheeks on the screen
    fill_ellipse(428, 408, 20, 11, BLUSH, alpha=0.9)
    fill_ellipse(596, 408, 20, 11, BLUSH, alpha=0.9)

    # body: rounded, slightly wider at the bottom
    fill_rrect(392, 500, 240, 300, 84, TEAL)
    # belly panel
    fill_rrect(432, 560, 160, 190, 60, CREAM)
    # body bottom shading
    fill_rrect(392, 748, 240, 52, 26, TEAL_DK, alpha=0.55)

    # feet
    fill_rrect(420, 800, 76, 46, 22, TEAL_DK)
    fill_rrect(528, 800, 76, 46, 22, TEAL_DK)

    # arms reaching forward to hold the cup
    thick_line(398, 590, 448, 660, 34, TEAL)
    thick_line(626, 590, 576, 660, 34, TEAL)


def draw_cup():
    # saucer
    fill_ellipse(512, 742, 118, 22, CREAM)
    fill_ellipse(512, 738, 118, 20, (232, 214, 190))
    # cup body (slightly tapered trapezoid with rounded corners)
    fill_poly([(448, 640), (576, 640), (566, 736), (458, 736)], CUP)
    fill_rrect(446, 632, 132, 26, 12, CUP)
    # cream band around the cup
    fill_poly([(450, 676), (574, 676), (571, 700), (453, 700)], CREAM)
    # coffee surface
    fill_ellipse(512, 640, 62, 14, COFFEE)
    fill_ellipse(500, 638, 26, 6, (122, 82, 52), alpha=0.9)
    # handle (right side): stroked arc
    arc(584, 688, 30, math.pi * -0.55, math.pi * 0.55, 14, CUP)
    arc(584, 688, 30, math.pi * -0.55, math.pi * 0.55, 14, CUP_DK, alpha=0.0)
    # little hands gripping the cup
    fill_circle(452, 700, 22, TEAL_LT)
    fill_circle(572, 700, 22, TEAL_LT)
    fill_circle(452, 700, 10, TEAL_DK)
    fill_circle(572, 700, 10, TEAL_DK)
    # steam curls
    wavy_steam(486, 520, 622, 12, STEAM, 0.75)
    wavy_steam(530, 505, 622, 14, STEAM, 0.65)


# --------------------------------------------------------------------- PNG
def png_bytes(rgb_rows, width, height):
    """Encode RGB rows (bytes per row = width*3) as a PNG."""
    raw = bytearray()
    for row in rgb_rows:
        raw.append(0)          # filter: none
        raw.extend(row)

    def chunk(ctype, data):
        c = struct.pack(">I", len(data)) + ctype + data
        c += struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)
        return c

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def downsample():
    """Average each 2x2 hi-res block into one output pixel."""
    out = bytearray(SIZE * SIZE * 3)
    for y in range(SIZE):
        for x in range(SIZE):
            r = g = b = 0
            for dy in (0, 1):
                for dx in (0, 1):
                    i = _idx(x * SS + dx, y * SS + dy)
                    r += buf[i]
                    g += buf[i + 1]
                    b += buf[i + 2]
            o = (y * SIZE + x) * 3
            out[o] = r // 4
            out[o + 1] = g // 4
            out[o + 2] = b // 4
    return out


def main():
    paint_background()
    draw_robot()
    draw_cup()
    rgb = downsample()
    rows = [bytes(rgb[y * SIZE * 3:(y + 1) * SIZE * 3])
            for y in range(SIZE)]
    data = png_bytes(rows, SIZE, SIZE)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    os.chmod(path, 0o644)


if __name__ == "__main__":
    main()
