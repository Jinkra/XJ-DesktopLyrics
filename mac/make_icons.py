# -*- coding: utf-8 -*-
"""生成 icons.ttf（只给维护者用，需要 fonttools）：自己画的图标，编码与 Windows 的 Segoe 图标字体相同。"""
import math, os
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainterPath, QPainterPathStroker, QPolygonF
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen

UPM, OUT = 2048, os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons.ttf")


def path(*pts, close=False):
    p = QPainterPath(QPointF(*pts[0]))
    for q in pts[1:]: p.lineTo(*q)
    if close: p.closeSubpath()
    return p


def rect(x, y, w, h, r=0): p = QPainterPath(); p.addRoundedRect(QRectF(x, y, w, h), r, r); return p
def dot(x, y, r): p = QPainterPath(); p.addEllipse(QPointF(x, y), r, r); return p


def arc(x, y, r, a, span):
    b = QRectF(x - r, y - r, 2 * r, 2 * r); p = QPainterPath(); p.arcMoveTo(b, a); p.arcTo(b, a, span); return p


def line(p, w=1.5):
    s = QPainterPathStroker(); s.setWidth(w); s.setCapStyle(Qt.RoundCap); s.setJoinStyle(Qt.RoundJoin); return s.createStroke(p)


def join(*ps):
    out = QPainterPath()
    for p in ps: out = out.united(p)
    return out


def gear():
    pts = []
    for i in range(8):
        for d, r in ((-15, 6.9), (-9, 9.2), (9, 9.2), (15, 6.9)):
            a = math.radians(i * 45 + d); pts.append((12 + r * math.cos(a), 12 + r * math.sin(a)))
    return join(line(path(*pts, close=True)), line(dot(12, 12, 3)))


def lock(opened):
    body = join(line(rect(5, 10.5, 14, 10, 2)), dot(12, 15.5, 1.4))
    top = arc(12, 7, 4, 0, 180); top.lineTo(8, 10.5)
    if not opened: top = join(line(top), line(path((16, 7), (16, 10.5))))
    else: top = line(top)
    return join(body, top)


# 画布 24 × 24，y 向下
ICONS = {
    0xE892: join(path((19, 5), (19, 19), (8, 12), close=True), rect(5, 5, 2, 14, 1)),                          # 上一首
    0xE893: join(path((5, 5), (5, 19), (16, 12), close=True), rect(17, 5, 2, 14, 1)),                          # 下一首
    0xE768: path((7, 4), (7, 20), (20, 12), close=True),                                                       # 播放
    0xE769: join(rect(6, 4.5, 4, 15, 1), rect(14, 4.5, 4, 15, 1)),                                             # 暂停
    0xE790: join(line(dot(12, 12, 9)), *(dot(12 + 5 * math.cos(math.radians(a)), 12 + 5 * math.sin(math.radians(a)), 1.5) for a in (180, 240, 300, 0))),
    0xE713: gear(), 0xE72E: lock(False), 0xE785: lock(True),
    0xE8BB: join(line(path((6, 6), (18, 18))), line(path((18, 6), (6, 18)))),                                   # 关闭
    0xE771: join(line(rect(3, 4, 18, 16, 3)), rect(12, 4, 9, 16, 3), rect(12, 4, 4, 16)),                       # 背景与外形
    0xE8D2: join(line(path((4, 20), (11, 4), (12, 4), (19, 20))), line(path((7, 14.5), (16, 14.5)))),            # 文字
    0xE8D6: join(dot(7.5, 18, 3), dot(17.5, 16, 3), line(path((9.8, 18), (9.8, 6), (19.8, 4), (19.8, 16)))),     # 歌词
    0xE7F4: join(line(rect(3, 4, 18, 12.5, 2)), line(path((12, 16.5), (12, 20))), line(path((8, 20), (16, 20)))),  # 位置
    0xE7F6: join(line(arc(12, 12, 8, 0, 180)), rect(3, 12, 4.5, 8, 1.8), rect(16.5, 12, 4.5, 8, 1.8)),           # 播放器
    0xE895: join(line(arc(12, 12, 8, 20, 140)), line(arc(12, 12, 8, 200, 140)),
                 line(path((19.5, 4.5), (19.5, 9.3), (14.8, 9.3))), line(path((4.5, 19.5), (4.5, 14.7), (9.2, 14.7)))),  # 更新
}


def glyph(p):
    """外圈和内圈方向相反，字体才会留出空心。"""
    k = UPM / 24; pen = TTGlyphPen(None); polys = []
    for poly in p.simplified().toSubpathPolygons():
        pts = [(q.x(), q.y()) for q in poly]
        if pts[0] == pts[-1]: pts.pop()
        if len(pts) > 2: polys.append(pts)
    for i, pts in enumerate(polys):
        depth = sum(QPolygonF([QPointF(*q) for q in o]).containsPoint(QPointF(*pts[0]), Qt.OddEvenFill) for j, o in enumerate(polys) if j != i)
        area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
        if (area > 0) == bool(depth % 2): pts = pts[::-1]
        pts = [(round(x * k), round((24 - y) * k) - 410) for x, y in pts]
        pen.moveTo(pts[0]); [pen.lineTo(q) for q in pts[1:]]; pen.closePath()
    return pen.glyph()


def main():
    names = {c: f"uni{c:04X}" for c in ICONS}; order = [".notdef", *names.values()]
    fb = FontBuilder(UPM, isTTF=True); fb.setupGlyphOrder(order); fb.setupCharacterMap(names)
    fb.setupGlyf({".notdef": TTGlyphPen(None).glyph(), **{names[c]: glyph(p) for c, p in ICONS.items()}})
    fb.setupHorizontalMetrics({n: (UPM, getattr(fb.font["glyf"][n], "xMin", 0)) for n in order})
    fb.setupHorizontalHeader(ascent=UPM - 410, descent=-410)
    fb.setupNameTable({"familyName": "XJ Icons", "styleName": "Regular"})
    fb.setupOS2(sTypoAscender=UPM - 410, sTypoDescender=-410, usWinAscent=UPM - 410, usWinDescent=410); fb.setupPost()
    fb.font["head"].created = fb.font["head"].modified = 3800000000; fb.font.recalcTimestamp = False
    fb.save(OUT); print("ok", OUT)


if __name__ == "__main__":
    main()
