#!/usr/bin/env python3
"""The Sunday Wire: one newspaper front page summing up Sunday 6 December 2026.

Pure standard library. The page is drawn on a 2x supersampled canvas with a
small TrueType renderer (fonts embedded in fonts.py, subsetted Liberation
Serif Bold + Sans Regular), box-downsampled to 1024x1024 and written as a
PNG to /output/entry.png. No network, no font files, no PIL.
"""
import base64
import math
import os
import struct
import sys
import zlib

# The grader runs `python3 -P -s /bot/main.py` from /, which keeps the
# repository off sys.path; put this file's own directory back on it so the
# embedded fonts module imports.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fonts import SANS, SERIF_BOLD

W = H = 1024
SS = 2                      # supersample factor
IW = W * SS
canvas = bytearray(IW * IW * 3)

PAPER = (246, 240, 226)
INK = (25, 21, 16)
SOFT = (74, 66, 54)
RED = (176, 42, 32)
NAVY = (30, 58, 95)
GOLD = (201, 150, 46)
RULE = (25, 21, 16)


def _set_span(y, x0, x1, color):
    if y < 0 or y >= IW:
        return
    x0 = max(0, x0)
    x1 = min(IW, x1)
    if x1 <= x0:
        return
    i = (y * IW + x0) * 3
    canvas[i:i + (x1 - x0) * 3] = bytes(color) * (x1 - x0)


def rect(x, y, w, h, color):
    for yy in range(int(y * SS), int((y + h) * SS)):
        _set_span(yy, int(x * SS), int((x + w) * SS), color)


def ellipse(cx, cy, rx, ry, color):
    y0 = int((cy - ry) * SS)
    y1 = int((cy + ry) * SS)
    for yy in range(y0, y1 + 1):
        t = ((yy / SS) - cy) / ry
        if abs(t) >= 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        _set_span(yy, int((cx - dx) * SS), int((cx + dx) * SS), color)


def circle(cx, cy, r, color):
    ellipse(cx, cy, r, r, color)


def ring(cx, cy, r, width, color):
    y0 = int((cy - r) * SS)
    y1 = int((cy + r) * SS)
    ri = r - width
    for yy in range(y0, y1 + 1):
        t = ((yy / SS) - cy) / r
        if abs(t) >= 1:
            continue
        dxo = r * math.sqrt(1 - t * t)
        ti = ((yy / SS) - cy) / ri if ri > 0 else 2
        if abs(ti) < 1:
            dxi = ri * math.sqrt(1 - ti * ti)
            _set_span(yy, int((cx - dxo) * SS), int((cx - dxi) * SS), color)
            _set_span(yy, int((cx + dxi) * SS), int((cx + dxo) * SS), color)
        else:
            _set_span(yy, int((cx - dxo) * SS), int((cx + dxo) * SS), color)


def poly(points, color):
    """Scanline polygon fill (points in final px)."""
    ys = [p[1] for p in points]
    y0 = int(min(ys) * SS)
    y1 = int(max(ys) * SS)
    n = len(points)
    for yy in range(y0, y1 + 1):
        yc = yy / SS + 0.25 / SS
        xs = []
        for i in range(n):
            x1, yy1 = points[i]
            x2, yy2 = points[(i + 1) % n]
            if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _set_span(yy, int(xs[i] * SS), int(xs[i + 1] * SS), color)


def line(x1, y1, x2, y2, width, color):
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(1, int(dist / max(1.0, width * 0.35)))
    for i in range(steps + 1):
        t = i / steps
        circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, width / 2, color)


def polyline(points, width, color):
    for i in range(len(points) - 1):
        line(points[i][0], points[i][1], points[i + 1][0],
             points[i + 1][1], width, color)


# --------------------------------------------------------------------------
# Minimal TrueType reader: cmap fmt 4, glyf simple + composite outlines.
# --------------------------------------------------------------------------
class Font:
    def __init__(self, b85):
        self.data = zlib.decompress(base64.b85decode(b85))
        d = self.data
        num_tables = struct.unpack(">H", d[4:6])[0]
        self.tables = {}
        for i in range(num_tables):
            off = 12 + i * 16
            tag = d[off:off + 4].decode("latin1")
            self.tables[tag] = struct.unpack(">II", d[off + 8:off + 16])
        head = self.tables["head"][0]
        self.upem = struct.unpack(">H", d[head + 18:head + 20])[0]
        self.loc_long = struct.unpack(">h", d[head + 50:head + 52])[0] == 1
        maxp = self.tables["maxp"][0]
        self.num_glyphs = struct.unpack(">H", d[maxp + 4:maxp + 6])[0]
        hhea = self.tables["hhea"][0]
        self.num_hmtx = struct.unpack(">H", d[hhea + 34:hhea + 36])[0]
        self.cmap = self._parse_cmap()
        self._outline_cache = {}
        self._span_cache = {}

    def _parse_cmap(self):
        d = self.data
        base = self.tables["cmap"][0]
        n = struct.unpack(">H", d[base + 2:base + 4])[0]
        sub = None
        for i in range(n):
            platform, encoding, off = struct.unpack(
                ">HHI", d[base + 4 + i * 8:base + 12 + i * 8])
            fmt = struct.unpack(">H", d[base + off:base + off + 2])[0]
            if fmt == 4 and platform in (3, 0):
                sub = base + off
                break
        seg_count = struct.unpack(">H", d[sub + 6:sub + 8])[0] // 2
        end_off = sub + 14
        start_off = end_off + 2 * seg_count + 2
        delta_off = start_off + 2 * seg_count
        range_off = delta_off + 2 * seg_count
        cmap = {}
        for s in range(seg_count):
            end = struct.unpack(">H", d[end_off + 2 * s:end_off + 2 * s + 2])[0]
            start = struct.unpack(
                ">H", d[start_off + 2 * s:start_off + 2 * s + 2])[0]
            delta = struct.unpack(
                ">h", d[delta_off + 2 * s:delta_off + 2 * s + 2])[0]
            ro = struct.unpack(
                ">H", d[range_off + 2 * s:range_off + 2 * s + 2])[0]
            for code in range(start, min(end, 0xFFFE) + 1):
                if ro == 0:
                    gid = (code + delta) & 0xFFFF
                else:
                    gi_off = range_off + 2 * s + ro + 2 * (code - start)
                    gid = struct.unpack(">H", d[gi_off:gi_off + 2])[0]
                    if gid:
                        gid = (gid + delta) & 0xFFFF
                if gid:
                    cmap[code] = gid
        return cmap

    def advance(self, gid):
        d = self.data
        base = self.tables["hmtx"][0]
        idx = min(gid, self.num_hmtx - 1)
        return struct.unpack(">H", d[base + idx * 4:base + idx * 4 + 2])[0]

    def _glyph_offset(self, gid):
        d = self.data
        loca = self.tables["loca"][0]
        if self.loc_long:
            a, b = struct.unpack(">II", d[loca + gid * 4:loca + gid * 4 + 8])
        else:
            a, b = struct.unpack(">HH", d[loca + gid * 2:loca + gid * 2 + 4])
            a, b = a * 2, b * 2
        if a == b:
            return None
        return self.tables["glyf"][0] + a

    def outline(self, gid):
        """Flattened contours in em units: list of [(x, y), ...]."""
        if gid in self._outline_cache:
            return self._outline_cache[gid]
        result = self._outline(gid)
        self._outline_cache[gid] = result
        return result

    def _outline(self, gid):
        off = self._glyph_offset(gid)
        if off is None:
            return []
        d = self.data
        n_contours = struct.unpack(">h", d[off:off + 2])[0]
        if n_contours < 0:                      # composite glyph
            contours = []
            p = off + 10
            while True:
                flags, comp = struct.unpack(">HH", d[p:p + 4])
                p += 4
                if flags & 0x0001:
                    a1, a2 = struct.unpack(">hh", d[p:p + 4])
                    p += 4
                else:
                    a1, a2 = struct.unpack(">bb", d[p:p + 2])
                    p += 2
                sx = sy = 1.0
                if flags & 0x0008:
                    sx = sy = struct.unpack(">h", d[p:p + 2])[0] / 16384
                    p += 2
                elif flags & 0x0040:
                    sx = struct.unpack(">h", d[p:p + 2])[0] / 16384
                    sy = struct.unpack(">h", d[p + 2:p + 4])[0] / 16384
                    p += 4
                elif flags & 0x0080:
                    p += 8                      # 2x2 matrix: unused here
                dx, dy = (a1, a2) if flags & 0x0002 else (0, 0)
                for contour in self.outline(comp):
                    contours.append([(x * sx + dx, y * sy + dy)
                                     for x, y in contour])
                if not flags & 0x0020:
                    break
            return contours
        ends = [struct.unpack(">H", d[off + 10 + 2 * i:off + 12 + 2 * i])[0]
                for i in range(n_contours)]
        p = off + 10 + 2 * n_contours
        ins_len = struct.unpack(">H", d[p:p + 2])[0]
        p += 2 + ins_len
        total = ends[-1] + 1 if ends else 0
        flags = []
        while len(flags) < total:
            f = d[p]
            p += 1
            flags.append(f)
            if f & 0x08:
                rep = d[p]
                p += 1
                flags.extend([f] * rep)
        xs = []
        x = 0
        for f in flags:
            if f & 0x02:
                v = d[p]
                p += 1
                x += v if f & 0x10 else -v
            elif not f & 0x10:
                x += struct.unpack(">h", d[p:p + 2])[0]
                p += 2
            xs.append(x)
        ys = []
        y = 0
        for f in flags:
            if f & 0x04:
                v = d[p]
                p += 1
                y += v if f & 0x20 else -v
            elif not f & 0x20:
                y += struct.unpack(">h", d[p:p + 2])[0]
                p += 2
            ys.append(y)
        contours = []
        start = 0
        for end in ends:
            pts = [(xs[i], ys[i], bool(flags[i] & 0x01))
                   for i in range(start, end + 1)]
            contours.append(self._flatten(pts))
            start = end + 1
        return contours

    @staticmethod
    def _flatten(pts):
        # Insert implied on-curve points between consecutive off-curve ones.
        expanded = []
        n = len(pts)
        for i in range(n):
            x, y, on = pts[i]
            expanded.append((x, y, on))
            nx, ny, non = pts[(i + 1) % n]
            if not on and not non:
                expanded.append(((x + nx) / 2, (y + ny) / 2, True))
        # Start at an on-curve point.
        if not expanded[0][2]:
            expanded = expanded[1:] + expanded[:1]
            if not expanded[0][2]:
                expanded = expanded[1:] + expanded[:1]
        out = []
        i = 0
        m = len(expanded)
        cur = expanded[0]
        out.append((cur[0], cur[1]))
        while i < m:
            nxt = expanded[(i + 1) % m]
            if nxt[2]:
                out.append((nxt[0], nxt[1]))
                cur = nxt
                i += 1
            else:
                end = expanded[(i + 2) % m]
                for s in range(1, 9):
                    t = s / 8
                    mt = 1 - t
                    out.append((
                        mt * mt * cur[0] + 2 * mt * t * nxt[0] + t * t * end[0],
                        mt * mt * cur[1] + 2 * mt * t * nxt[1] + t * t * end[1]))
                cur = end
                i += 2
        return out

    def spans(self, gid, size):
        """Filled spans (dy, x0, x1) in internal px, origin at baseline."""
        key = (gid, round(size * SS * 2))
        if key in self._span_cache:
            return self._span_cache[key]
        scale = size / self.upem * SS
        edges = []
        min_y = 1e9
        max_y = -1e9
        for contour in self.outline(gid):
            pts = [(x * scale, -y * scale) for x, y in contour]
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if y1 == y2:
                    continue
                edges.append((x1, y1, x2, y2))
                min_y = min(min_y, y1, y2)
                max_y = max(max_y, y1, y2)
        spans = []
        if edges:
            for row in range(int(math.floor(min_y)), int(math.ceil(max_y))):
                yc = row + 0.5
                hits = []
                for x1, y1, x2, y2 in edges:
                    if (y1 <= yc < y2) or (y2 <= yc < y1):
                        hits.append((x1 + (yc - y1) * (x2 - x1) / (y2 - y1),
                                     1 if y2 > y1 else -1))
                hits.sort()
                winding = 0
                for i in range(len(hits) - 1):
                    winding += hits[i][1]
                    if winding != 0:
                        spans.append((row, int(round(hits[i][0])),
                                      int(round(hits[i + 1][0]))))
        self._span_cache[key] = spans
        return spans

    def text_width(self, text, size, spacing=0.0):
        total = 0.0
        for ch in text:
            gid = self.cmap.get(ord(ch), 0)
            total += self.advance(gid) * size / self.upem + spacing
        return total - (spacing if text else 0)

    def draw(self, text, x, baseline, size, color, spacing=0.0):
        pen = x
        by = int(round(baseline * SS))
        for ch in text:
            gid = self.cmap.get(ord(ch), 0)
            if ch != " ":
                px = int(round(pen * SS))
                for dy, x0, x1 in self.spans(gid, size):
                    _set_span(by + dy, px + x0, px + x1, color)
            pen += self.advance(gid) * size / self.upem + spacing
        return pen


SERIF = Font(SERIF_BOLD)
SANSF = Font(SANS)


def wrap(font, text, size, max_w, spacing=0.0):
    lines = []
    cur = ""
    for word in text.split():
        trial = word if not cur else cur + " " + word
        if font.text_width(trial, size, spacing) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def draw_wrapped(font, text, x, y, size, max_w, color, leading=None,
                 align="left", spacing=0.0, max_lines=None):
    """y is the top of the first line's cap height area; returns bottom y."""
    leading = leading or size * 1.18
    lines = wrap(font, text, size, max_w, spacing)
    if max_lines:
        lines = lines[:max_lines]
    baseline = y + size * 0.82
    for ln in lines:
        w = font.text_width(ln, size, spacing)
        dx = x if align == "left" else x + (max_w - w) / 2
        font.draw(ln, dx, baseline, size, color, spacing)
        baseline += leading
    return baseline - leading + size * 0.22


def kicker(text, x, y, color=RED):
    SANSF.draw(text, x, y + 13, 15, color, spacing=2.2)
    return y + 20


def source_line(source, x, y):
    label = f"{source.upper()} — 6 DECEMBER 2026"
    SANSF.draw(label, x, y + 13, 15.5, RED, spacing=1.1)
    return y + 20


# --------------------------------------------------------------------------
# Scenes: flat illustrations, one per card.
# --------------------------------------------------------------------------
def scene_hormuz(x, y, w, h):
    # Dusk sky in bands, low sun, dark sea, three tankers, two ablaze.
    bands = [(247, 196, 120), (240, 160, 96), (224, 122, 84), (196, 96, 84)]
    bh = h * 0.58 / len(bands)
    for i, c in enumerate(bands):
        rect(x, y + i * bh, w, bh + 1, c)
    circle(x + w * 0.80, y + h * 0.40, h * 0.17, (252, 224, 150))
    rect(x, y + h * 0.58, w, h * 0.42, (23, 66, 82))
    for i in range(26):                       # wave glints
        gx = x + ((i * 173) % int(w - 30)) + 8
        gy = y + h * 0.64 + (i * 29) % int(h * 0.30)
        rect(gx, gy, 16 + (i % 3) * 7, 2.2, (120, 178, 190))
    sea = y + h * 0.80
    for tx, tw, burning in [(0.06, 0.30, True), (0.42, 0.26, True),
                            (0.72, 0.22, False)]:
        bx = x + w * tx
        bw = w * tw
        hull = (32, 34, 44)
        poly([(bx, sea), (bx + bw, sea), (bx + bw * 0.92, sea + h * 0.13),
              (bx + bw * 0.08, sea + h * 0.13)], hull)
        rect(bx + bw * 0.78, sea - h * 0.16, bw * 0.16, h * 0.16, hull)
        rect(bx + bw * 0.10, sea - h * 0.07, bw * 0.62, h * 0.07, (52, 56, 68))
        for m in range(3):
            line(bx + bw * (0.18 + m * 0.2), sea - h * 0.07,
                 bx + bw * (0.18 + m * 0.2), sea - h * 0.20, 3, hull)
        if burning:
            fx = bx + bw * 0.38
            # Layered teardrop flames leaning with the wind, not ovals.
            for k, (fh, fw, fc) in enumerate([(0.52, 0.20, (206, 64, 26)),
                                              (0.40, 0.15, (238, 122, 32)),
                                              (0.27, 0.10, (252, 192, 76))]):
                tip_x = fx + bw * 0.05 + k * 3
                base_y = sea - h * 0.05
                poly([(fx - bw * fw, base_y),
                      (fx - bw * fw * 0.55, base_y - h * fh * 0.55),
                      (tip_x, base_y - h * fh),
                      (fx + bw * fw * 0.75, base_y - h * fh * 0.48),
                      (fx + bw * fw, base_y)], fc)
            for s in range(5):
                circle(fx + bw * 0.06 + s * 11, sea - h * (0.48 + s * 0.058),
                       5 + s * 1.7, (104, 94, 90))
            rect(fx - bw * 0.12, sea + h * 0.15, bw * 0.24, 3, (240, 150, 70))


def scene_skyline(x, y, w, h):
    rect(x, y, w, h, (238, 205, 160))
    circle(x + w * 0.86, y + h * 0.30, h * 0.20, (246, 170, 90))
    base = y + h
    heights = [0.42, 0.62, 0.50, 0.74, 0.55, 0.66, 0.44, 0.58]
    bw = w / len(heights)
    for i, hh in enumerate(heights):
        c = (70, 66, 74) if i % 2 else (92, 84, 84)
        rect(x + i * bw + 2, base - h * hh, bw - 4, h * hh, c)
        for r in range(3):
            for cc in range(2):
                rect(x + i * bw + 7 + cc * (bw * 0.38),
                     base - h * hh + 6 + r * h * 0.16, 5, 6, (250, 226, 160))
    for s in range(5):                        # smoke drifting off one block
        circle(x + w * 0.44 + s * 8, y + h * (0.26 - s * 0.055),
               5 + s * 1.8, (128, 118, 112))


def scene_mine(x, y, w, h):
    rect(x, y, w, h, (206, 224, 232))
    circle(x + w * 0.12, y + h * 0.26, h * 0.18, (250, 214, 120))
    poly([(x, y + h), (x + w * 0.34, y + h * 0.22), (x + w * 0.62, y + h)],
         (140, 108, 82))
    poly([(x + w * 0.40, y + h), (x + w * 0.72, y + h * 0.34),
          (x + w, y + h)], (112, 84, 64))
    hx = x + w * 0.60                          # headframe
    line(hx, y + h, hx + w * 0.07, y + h * 0.30, 4, (44, 40, 38))
    line(hx + w * 0.14, y + h, hx + w * 0.07, y + h * 0.30, 4, (44, 40, 38))
    line(hx + w * 0.02, y + h * 0.62, hx + w * 0.12, y + h * 0.62, 3.4,
         (44, 40, 38))
    circle(hx + w * 0.07, y + h * 0.30, 5, (44, 40, 38))
    rect(x, y + h - 5, w, 5, (88, 66, 50))


def scene_texas(x, y, w, h):
    rect(x, y, w, h, NAVY)
    cx, cy, r = x + w * 0.5, y + h * 0.40, h * 0.36
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.42
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    poly(pts, (250, 248, 240))
    rect(x, y + h * 0.78, w, h * 0.11, RED)
    rect(x, y + h * 0.89, w, h * 0.11, (250, 248, 240))


def scene_gambia(x, y, w, h):
    rect(x, y, w, h, (222, 234, 220))
    dx, dw = x + w * 0.35, w * 0.30
    poly([(dx, y + h * 0.36), (dx + dw, y + h * 0.36),
          (dx + dw * 0.88, y + h * 0.98), (dx + dw * 0.12, y + h * 0.98)],
         (38, 96, 70))
    ellipse(dx + dw / 2, y + h * 0.36, dw / 2, h * 0.10, (24, 70, 50))
    ellipse(dx + dw / 2, y + h * 0.36, dw * 0.36, h * 0.06, (12, 40, 30))
    rect(dx + dw * 0.05, y + h * 0.62, dw * 0.90, 5, GOLD)
    for i, (mx, my, mc) in enumerate([(0.50, 0.08, RED), (0.43, 0.18, NAVY),
                                      (0.58, 0.16, GOLD), (0.50, 0.26, RED)]):
        circle(x + w * mx, y + h * my, 6.5, mc)
    for i in range(3):                         # queued voters, simple figures
        vx = x + w * (0.12 + i * 0.09)
        circle(vx, y + h * 0.52, 5, (60, 44, 36))
        rect(vx - 4, y + h * 0.62, 8, h * 0.32,
             [(176, 42, 32), (30, 58, 95), (201, 150, 46)][i])
    for i in range(2):
        vx = x + w * (0.76 + i * 0.09)
        circle(vx, y + h * 0.52, 5, (60, 44, 36))
        rect(vx - 4, y + h * 0.62, 8, h * 0.32,
             [(38, 96, 70), (112, 84, 64)][i])


def scene_bitcoin(x, y, w, h):
    rect(x, y, w, h, (28, 30, 40))
    for i in range(5):
        rect(x + 10, y + 6 + i * (h - 12) / 4, w - 20, 1.4, (58, 62, 78))
    pts = [(x + w * 0.06, y + h * 0.22), (x + w * 0.30, y + h * 0.34),
           (x + w * 0.46, y + h * 0.28), (x + w * 0.66, y + h * 0.55),
           (x + w * 0.94, y + h * 0.80)]
    polyline(pts, 4, (232, 84, 64))
    for px, py in pts:
        circle(px, py, 4.5, (250, 240, 230))
    cx, cy, r = x + w * 0.16, y + h * 0.68, h * 0.26
    circle(cx, cy, r, (240, 178, 60))
    ring(cx, cy, r, 3, (196, 132, 30))
    SERIF.draw("B", cx - r * 0.34, cy + r * 0.52, r * 1.45, (120, 76, 16))


def scene_gaia(x, y, w, h):
    rect(x, y, w, h, (16, 22, 44))
    for i in range(90):
        sx = x + ((i * 137) % int(w - 8)) + 4
        sy = y + ((i * 89) % int(h - 6)) + 3
        r = 1.6 if i % 5 else 2.6
        circle(sx, sy, r, (240, 242, 250) if i % 3 else (190, 208, 250))
    for i in range(46):                        # milky-way band
        t = i / 45
        sx = x + w * (0.08 + 0.84 * t)
        sy = y + h * (0.86 - 0.68 * t) + ((i * 53) % 13) - 6
        circle(sx, sy, 2.2, (214, 224, 248))
    ring(x + w * 0.82, y + h * 0.30, h * 0.20, 2.6, GOLD)
    circle(x + w * 0.82, y + h * 0.30, 4, GOLD)


def scene_barca(x, y, w, h):
    cols = [(24, 44, 110), (150, 24, 52)]
    sw = w / 9
    for i in range(9):
        rect(x + i * sw, y, sw + 1, h, cols[i % 2])
    cx, cy, r = x + w * 0.5, y + h * 0.52, h * 0.42
    circle(cx, cy, r, (250, 248, 244))
    ring(cx, cy, r, 2.6, (40, 40, 48))
    for i in range(5):
        ang = -math.pi / 2 + i * 2 * math.pi / 5
        circle(cx + r * 0.58 * math.cos(ang), cy + r * 0.58 * math.sin(ang),
               r * 0.20, (40, 40, 48))
    circle(cx, cy, r * 0.24, (40, 40, 48))


def scene_phone(x, y, w, h):
    rect(x, y, w, h, (232, 226, 208))
    pw, ph = w * 0.22, h * 0.96
    px, py = x + w * 0.5 - pw / 2, y + h * 0.02
    rect(px, py, pw, ph, (34, 36, 44))
    rect(px + 4, py + 6, pw - 8, ph - 16, (168, 198, 220))
    for i in range(3):
        rect(px + 8, py + 12 + i * (ph * 0.24), pw - 16, ph * 0.15,
             [(240, 240, 238), (250, 214, 160), (240, 240, 238)][i])
    cx, cy, r = x + w * 0.5, y + h * 0.5, h * 0.44
    ring(cx, cy, r, 6, RED)
    line(cx - r * 0.70, cy + r * 0.70, cx + r * 0.70, cy - r * 0.70, 6, RED)


# --------------------------------------------------------------------------
# Page assembly
# --------------------------------------------------------------------------
def card(x, y, w, kick, headline, scene, scene_h, caption, source,
         head_size=26):
    cy = kicker(kick, x, y)
    cy = draw_wrapped(SERIF, headline, x, cy + 2, head_size, w, INK,
                      leading=head_size * 1.12, max_lines=2)
    scene(x, cy + 6, w, scene_h)
    cy = cy + 6 + scene_h + 6
    cy = draw_wrapped(SANSF, caption, x, cy, 17, w, SOFT, leading=21.5,
                      max_lines=2)
    source_line(source, x, cy + 3)


def build_page():
    rect(0, 0, W, H, PAPER)
    margin = 36
    cw = W - 2 * margin

    # Masthead
    rect(margin, 26, cw, 5, RULE)
    title = "THE SUNDAY WIRE"
    tw = SERIF.text_width(title, 62, spacing=3)
    SERIF.draw(title, (W - tw) / 2, 92, 62, INK, spacing=3)
    rect(margin, 104, cw, 1.6, RULE)
    dateline = ("Sunday, 6 December 2026  ·  The world in one page  ·  "
                "Every story reported 6 December 2026 (UTC)")
    dw = SANSF.text_width(dateline, 16.5)
    SANSF.draw(dateline, (W - dw) / 2, 126, 16.5, SOFT)
    rect(margin, 136, cw, 3.2, RULE)

    # Lead story, left
    lx, lw, ly = margin, 600, 148
    cy = kicker("LEAD STORY · STRAIT OF HORMUZ", lx, ly)
    cy = draw_wrapped(
        SERIF, "Five oil tankers ablaze in the Strait of Hormuz, Iran says",
        lx, cy + 2, 47, lw, INK, leading=53, max_lines=3)
    scene_hormuz(lx, cy + 8, lw, 146)
    cy = cy + 8 + 146 + 8
    cy = draw_wrapped(
        SANSF,
        "Iran said five oil tankers were burning in the strait on Sunday, "
        "the narrow Gulf mouth through which much of the world's oil sails. "
        "Early reports gave no cause.",
        lx, cy, 19, lw, SOFT, leading=24.5, max_lines=3)
    source_line("Al Jazeera", lx, cy + 4)

    # Right rail, two cards with a divider
    rx, rw = margin + lw + 16, cw - lw - 16
    rect(rx - 8, ly, 1.4, 418, (196, 186, 164))
    card(rx, ly, rw, "GAZA",
         "Israel says it killed Hamas's military chief",
         scene_skyline, 46,
         "Israel announced the strike on Sunday; the commander led "
         "Hamas's armed wing.",
         "Reuters")
    rect(rx, ly + 212, rw, 1.4, (196, 186, 164))
    card(rx, ly + 222, rw, "PAKISTAN",
         "Eight workers killed at Reko Diq mine site",
         scene_mine, 46,
         "Militants hit the Balochistan copper-gold site; some dead "
         "were hostages.",
         "AP")

    # Bottom grid, 3 x 2
    gy = 578
    rect(margin, gy - 10, cw, 1.6, RULE)
    col_w = (cw - 24) / 3
    row_h = 196
    stories = [
        ("TEXAS, USA", "First US military execution since 1961", scene_texas,
         "Nidal Hasan faced a firing squad over the 2009 Fort Hood "
         "shooting.", "BBC News"),
        ("GAMBIA ELECTION", "Gambia votes by dropping marbles in drums",
         scene_gambia,
         "Adama Barrow seeks a third term; Ousainou Darboe challenges him.",
         "Reuters"),
        ("MARKETS", "Bitcoin target cut to $60,000 from $100,000",
         scene_bitcoin,
         "Standard Chartered cited quantum and AI risks; Bitcoin sat "
         "below $42,000.", "Bloomberg"),
        ("SPACE", "Gaia releases a map of two billion stars", scene_gaia,
         "The ESA telescope's landmark catalogue charts the galaxy "
         "anew.", "ESA"),
        ("FOOTBALL", "Raphinha's 100th goal seals 4-1 win over Celta",
         scene_barca,
         "His two goals stretched Barcelona's lead at the top to nine "
         "points.", "ESPN"),
        ("AUSTRALIA", "Under-16 social ban touches 1.5m accounts",
         scene_phone,
         "Platforms have closed or frozen accounts under the world-first "
         "law.", "The Guardian"),
    ]
    for i, (kick, head, scene, cap, src) in enumerate(stories):
        cx = margin + (i % 3) * (col_w + 12)
        cy2 = gy + (i // 3) * row_h
        if i % 3:
            rect(cx - 6, cy2, 1.2, row_h - 16, (210, 200, 178))
        card(cx, cy2, col_w, kick, head, scene, 40, cap, src)
    rect(margin, gy + row_h - 8, cw, 1.2, (210, 200, 178))

    # Footer
    fy = gy + 2 * row_h + 2
    rect(margin, fy, cw, 3.2, RULE)
    foot = ("Compiled from the sources named on each card  ·  "
            "Sunday 6 December 2026 (UTC)")
    fw = SANSF.text_width(foot, 15.5)
    SANSF.draw(foot, (W - fw) / 2, fy + 24, 15.5, SOFT)


def downsample():
    out = bytearray(W * H * 3)
    src = canvas
    for y in range(H):
        r0 = (2 * y) * IW * 3
        r1 = r0 + IW * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            out[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[o + 1] = (src[i0 + 1] + src[i0 + 4] +
                          src[i1 + 1] + src[i1 + 4]) >> 2
            out[o + 2] = (src[i0 + 2] + src[i0 + 5] +
                          src[i1 + 2] + src[i1 + 5]) >> 2
            o += 3
    return out


def write_png(path, pixels):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    build_page()
    pixels = downsample()
    try:
        os.makedirs("/output", exist_ok=True)
        path = "/output/entry.png"
        size = write_png(path, pixels)
    except OSError:
        path = "entry.png"
        size = write_png(path, pixels)
    print(f"wrote {path}: {W}x{H}, {size} bytes")


if __name__ == "__main__":
    main()
