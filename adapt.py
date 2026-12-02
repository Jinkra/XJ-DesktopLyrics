# -*- coding: utf-8 -*-
"""小金桌面歌词 - 自动变色：看歌词背后的画面，把文字调到看得清，色相沿用主题。"""
import ctypes
from ctypes import wintypes as W

# ---------------- 取样 ----------------
GRID = (48, 24)


class _Info(ctypes.Structure):
    _fields_ = [("size", W.DWORD), ("w", W.LONG), ("h", W.LONG), ("planes", W.WORD), ("bits", W.WORD),
                ("rest", W.DWORD * 6)]


def _gdi():
    u, g, P, I = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32"), ctypes.c_void_p, ctypes.c_int
    u.GetDC.restype = P; u.GetDC.argtypes = [P]; u.ReleaseDC.argtypes = [P, P]
    g.CreateCompatibleDC.restype = P; g.CreateCompatibleDC.argtypes = [P]
    g.CreateCompatibleBitmap.restype = P; g.CreateCompatibleBitmap.argtypes = [P, I, I]
    g.SelectObject.restype = P; g.SelectObject.argtypes = [P, P]
    g.SetStretchBltMode.argtypes = [P, I]; g.DeleteObject.argtypes = [P]; g.DeleteDC.argtypes = [P]
    g.StretchBlt.argtypes = [P, I, I, I, I, P, I, I, I, I, W.DWORD]
    g.GetDIBits.argtypes = [P, P, W.UINT, W.UINT, P, P, W.UINT]
    return u, g


def sample(x, y, w, h, holes=()):
    """屏幕矩形（物理像素）缩成小图，返回 [(r,g,b)]；只留在内存里，用完即丢。
    截屏会连歌词一起采到，所以跳过 holes（歌词文字所在的矩形），只看文字周围的缝隙。"""
    u, g = _gdi(); gw, gh = GRID; buf = (ctypes.c_ubyte * (gw * gh * 4))()
    sdc = u.GetDC(None); mdc = g.CreateCompatibleDC(sdc); bmp = g.CreateCompatibleBitmap(sdc, gw, gh)
    old = g.SelectObject(mdc, bmp)
    try:
        g.SetStretchBltMode(mdc, 4)  # HALFTONE：取平均，而不是抽点
        if not g.StretchBlt(mdc, 0, 0, gw, gh, sdc, x, y, w, h, 0x00CC0020): return None
        g.SelectObject(mdc, old); bi = _Info(40, gw, -gh, 1, 32)
        if not g.GetDIBits(mdc, bmp, 0, gh, buf, ctypes.byref(bi), 0): return None
    finally:
        g.SelectObject(mdc, old); g.DeleteObject(bmp); g.DeleteDC(mdc); u.ReleaseDC(None, sdc)
    b, cw, ch = bytes(buf), w / gw, h / gh; out = []
    # 多留半格，避免缩小时把文字边缘混进来
    spans = [(range(max(0, int(hy / ch - 0.5)), min(gh, int((hy + hh) / ch + 1.5))),
              max(0, int(hx / cw - 0.5)), min(gw, int((hx + hw) / cw + 1.5))) for hx, hy, hw, hh in holes]
    for r in range(gh):
        skip = [(l, e) for rows, l, e in spans if r in rows]; row = r * gw * 4
        out += [(b[i + 2], b[i + 1], b[i]) for c in range(gw) if not any(l <= c < e for l, e in skip) for i in (row + c * 4,)]
    return out


# ---------------- 颜色 ----------------
def lin(v): v /= 255; return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
LIN = [lin(v) for v in range(256)]
def unlin(v): return 255 * (v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055)
def lum(c): return 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2])
def contrast(a, b): a, b = lum(a) + 0.05, lum(b) + 0.05; return max(a, b) / min(a, b)
def over(c, bg):
    a = (c[3] if len(c) > 3 else 255) / 255
    return tuple(x * a + y * (1 - a) for x, y in zip(c[:3], bg))


def to_lab(c):
    r, g, b = map(lin, c[:3])
    l, m, s = (max(0, v) ** (1 / 3) for v in (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b,
               0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b, 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b))
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s, 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def from_lab(L, a, b):
    """超出屏幕色域时降低饱和度，不改色相和明度。"""
    for k in (1, 0.85, 0.7, 0.55, 0.4, 0.25, 0.1, 0):
        l, m, s = (L + p * a * k + q * b * k for p, q in ((0.3963377774, 0.2158037573), (-0.1055613458, -0.0638541728),
                                                         (-0.0894841775, -1.2914855480)))
        l, m, s = l ** 3, m ** 3, s ** 3
        c = (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
             -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)
        if all(-0.002 <= v <= 1.002 for v in c): break
    return tuple(round(unlin(min(1, max(0, v)))) for v in c)


def with_contrast(c, bg, ratio, light):
    """保持色相，只调明度，使它与背景的对比度刚好达到 ratio；light 表示往亮的方向调。"""
    _, a, b = to_lab(c); lo, hi = (to_lab(bg)[0], 1.0) if light else (0.0, to_lab(bg)[0])
    for _ in range(18):
        mid = (lo + hi) / 2; enough = contrast(from_lab(mid, a, b), bg) >= ratio
        if enough == light: hi = mid
        else: lo = mid
    return from_lab(hi if light else lo, a, b)


def analyse(px, old=None):
    """返回 (背景色, 明暗是否杂乱, 用浅色字还是深色字)。old 是上次结果，留出余量避免来回跳。"""
    light = old[2] if old and not old[1] else None
    n = len(px); ls = [0.2126 * LIN[r] + 0.7152 * LIN[g] + 0.0722 * LIN[b] for r, g, b in px]; m = sum(ls) / n
    avg = tuple(sum(p[i] for p in px) / n for i in range(3))
    d = [l ** (1 / 3) for l in ls]; md = sum(d) / n
    busy = (sum((v - md) ** 2 for v in d) / n) ** 0.5 > (0.11 if old and old[1] else 0.14)
    if busy: return (26, 26, 30), True, True  # 忽明忽暗：亮色字配深色描边，字实际垫在描边上
    edge = 0.30 if light is None else 0.36 if light else 0.24
    return avg, busy, m < edge


def adapt(theme, bg, busy, light):
    """按背景 bg 生成一份调整过的主题。"""
    t = dict(theme); cap = contrast((255,) * 3 if light else (0,) * 3, bg) * 0.97
    ahead = lambda c: (lum(c) > lum(bg)) == light
    def fit(c, lo, hi=99):
        c = over(c, bg); now = contrast(c, bg) if ahead(c) else 0
        want = min(cap, max(lo, min(now, hi)))
        return tuple(round(v) for v in c) if abs(want - now) < 0.02 else with_contrast(c, bg, want, light)
    rgb = lambda s: tuple(int(s[i:i + 2], 16) for i in (1, 3, 5))
    sung = [fit(rgb(c), 5.0) for c in theme["sung"]]
    top = min(contrast(c, bg) for c in sung)
    t["sung"] = ["#%02X%02X%02X" % c for c in sung]
    t["unsung"] = (*fit(theme["unsung"], min(2.4, top * 0.6), max(1.7, top * 0.55)), 255)
    t["dim"] = (*fit(theme["dim"], min(2.2, top * 0.55), max(1.7, top * 0.55)), 255)
    t["trans"] = fit(theme["trans"], 4.0)
    t["light_text"] = light
    if busy or theme.get("outline"): t["outline"] = (14, 14, 18, 225 if busy else 190) if light else (255, 255, 255, 215)
    return t


def mix(a, b, k):
    """两份主题之间的过渡色。"""
    if k >= 1 or len(a["sung"]) != len(b["sung"]): return b
    t = dict(b); m = lambda x, y: tuple(round(p + (q - p) * k) for p, q in zip(x, y))
    rgb = lambda s: tuple(int(s[i:i + 2], 16) for i in (1, 3, 5)); full = lambda c: c if len(c) > 3 else (*c, 255)
    t["sung"] = ["#%02X%02X%02X" % m(rgb(x), rgb(y)) for x, y in zip(a["sung"], b["sung"])]
    for f in ("unsung", "dim"): t[f] = m(full(a[f]), full(b[f]))
    t["trans"] = m(a["trans"], b["trans"])
    x, y = a.get("outline"), b.get("outline")
    if x or y: t["outline"] = m(full(x or (*y[:3], 0)), full(y or (*x[:3], 0)))
    return t
