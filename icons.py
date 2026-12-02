# -*- coding: utf-8 -*-
"""小金桌面歌词 - 图标（矢量绘制）。音符的符尾是一行行歌词，中间一行金色填到一半。
直接运行本文件会重新生成 icon.ico。"""
import os, struct
from PySide6.QtCore import Qt, QPointF, QRectF, QBuffer, QByteArray
from PySide6.QtGui import QPainter, QPixmap, QIcon, QColor, QLinearGradient, QRadialGradient, QPen, QPainterPath

HERE = os.path.dirname(os.path.abspath(__file__))
ICO = os.path.join(HERE, "icon.ico")
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def render(size, idle=False):
    """idle=True：没有播放时的灰色托盘状态。小尺寸用笔画更粗、行数更少的简化版。"""
    pm = QPixmap(size, size); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.scale(size, size); p.setPen(Qt.NoPen)
    small = size <= 24
    m = 0.0 if small else 0.045
    box = QRectF(m, m, 1 - 2 * m, 1 - 2 * m); rad = 0.22
    bg = QLinearGradient(0, 0, 0.5, 1)
    bg.setColorAt(0, QColor("#35302A")); bg.setColorAt(0.55, QColor("#1B1917")); bg.setColorAt(1, QColor("#0F0E0D"))
    p.setBrush(bg); p.drawRoundedRect(box, rad, rad)
    if not small:
        glow = QRadialGradient(QPointF(0.34, 0.66), 0.5)  # 音符头附近的暖光
        glow.setColorAt(0, QColor(226, 180, 100, 0 if idle else 58)); glow.setColorAt(1, QColor(226, 180, 100, 0))
        p.setBrush(glow); p.drawRoundedRect(box, rad, rad)
        edge = QLinearGradient(0, 0, 0, 1)
        edge.setColorAt(0, QColor(255, 240, 214, 80)); edge.setColorAt(0.4, QColor(255, 240, 214, 14))
        edge.setColorAt(1, QColor(255, 240, 214, 8))
        w = max(0.008, 1 / size); p.setBrush(Qt.NoBrush); p.setPen(QPen(edge, w))
        p.drawRoundedRect(box.adjusted(w / 2, w / 2, -w / 2, -w / 2), rad, rad); p.setPen(Qt.NoPen)

    gold = QLinearGradient(0.2, 0.2, 0.8, 0.8)
    stops = ("#D6D3CE", "#B5B1AA", "#8F8B85") if idle else ("#FBE7BC", "#E3B96C", "#B98236")
    for at, c in zip((0, 0.5, 1), stops): gold.setColorAt(at, QColor(c))
    dim = QColor(255, 244, 224, 92 if small else 62)

    t = 0.125 if small else 0.076  # 笔画粗细
    sx, top, foot = (0.36, 0.17, 0.70) if small else (0.385, 0.235, 0.69)
    right = 0.86 if small else 0.775
    note = QPainterPath(); note.setFillRule(Qt.WindingFill)
    note.addRoundedRect(QRectF(sx - t / 2, top, t, foot - top), t / 2, t / 2)
    note.addRoundedRect(QRectF(sx - t / 2, top, right - sx + t / 2, t), t / 2, t / 2)
    p.setBrush(gold); p.drawPath(note)
    rx, ry = (0.17, 0.135) if small else (0.125, 0.098)
    p.save(); p.translate(sx + t / 2 - rx * 0.96, foot + 0.01); p.rotate(-20)
    p.drawEllipse(QPointF(0, 0), rx, ry); p.restore()

    def line(x0, x1, y, fill):
        r = QRectF(x0, y, x1 - x0, t)
        p.setBrush(dim); p.drawRoundedRect(r, t / 2, t / 2)
        if fill:
            p.save(); p.setClipRect(QRectF(x0, y, (x1 - x0) * fill, t))
            p.setBrush(gold); p.drawRoundedRect(r, t / 2, t / 2); p.restore()
    if small:
        line(0.53, right, 0.42, 0.55)
    else:
        line(0.485, right, 0.40, 0.56); line(0.485, 0.68, 0.565, 0)
    p.end()
    return pm


def icon(idle=False):
    ic = QIcon()
    for s in SIZES: ic.addPixmap(render(s, idle))
    return ic


def write_ico(path=ICO):
    blobs = []
    for s in SIZES:
        ba = QByteArray(); b = QBuffer(ba); b.open(QBuffer.WriteOnly); render(s).save(b, "PNG"); b.close()
        blobs.append(bytes(ba))
    head, off = struct.pack("<HHH", 0, 1, len(SIZES)), 6 + 16 * len(SIZES)
    for s, d in zip(SIZES, blobs):
        head += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(d), off); off += len(d)
    with open(path, "wb") as f: f.write(head + b"".join(blobs))


if __name__ == "__main__":
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication([]); write_ico(); print("ok", ICO)
