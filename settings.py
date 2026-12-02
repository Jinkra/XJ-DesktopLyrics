# -*- coding: utf-8 -*-
"""小金桌面歌词 - 设置窗口与菜单样式：改动实时生效并自动保存。"""
import ctypes, time
from PySide6.QtCore import Qt, QUrl, QSize, QRectF, QPointF, QTimer, QVariantAnimation, QEasingCurve, Signal
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetricsF, QPainter, QPainterPath, QPen, QDesktopServices,
                           QLinearGradient, QTransform)
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QSlider,
                               QDoubleSpinBox, QFontComboBox, QColorDialog, QFrame, QButtonGroup,
                               QAbstractButton, QAbstractSpinBox, QStackedWidget, QScrollArea, QSizePolicy)
import icons, players, update
from glyphs import Kit, REF

BG, SIDE, CARD = "#141416", "#0E0E10", "#1C1C1F"
TEXT, SUB, GOLD = "#F1EEE8", "#8F8C86", "#DDB871"
UI_FONT = '"Segoe UI Variable Text", "Microsoft YaHei UI"'

QSS = f"""
QWidget#root {{ background: {BG}; }}
QWidget {{ color: {TEXT}; font-family: {UI_FONT}; font-size: 13px; }}
QWidget#side {{ background: {SIDE}; border-right: 1px solid #222225; }}
QLabel {{ background: transparent; }}
QLabel#brand {{ font-size: 14px; font-weight: 600; }}
QLabel#h1 {{ font-size: 22px; font-weight: 600; }}
QLabel#sub, QLabel#song {{ color: {SUB}; font-size: 12px; }}
QLabel#group {{ color: {SUB}; font-size: 12px; padding: 6px 0 0 2px; }}
QLabel#value {{ color: {SUB}; }}
QFrame#card {{ background: {CARD}; border: 1px solid #28282C; border-radius: 12px; }}
QFrame#hair {{ background: #28282C; border: none; max-height: 1px; min-height: 1px; }}
QScrollArea, QWidget#page {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #3A3A3F; border-radius: 3px; min-height: 40px; }}
QScrollBar::handle:vertical:hover {{ background: #55555B; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page
    {{ background: none; height: 0; }}
QSlider {{ background: transparent; min-height: 22px; }}
QSlider::groove:horizontal {{ height: 4px; background: #34343A; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {GOLD}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {TEXT}; width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; }}
QSlider::handle:horizontal:hover {{ background: white; }}
QFontComboBox {{ background: #26262A; border: 1px solid #34343A; border-radius: 8px; padding: 0 30px 0 12px;
                min-height: 32px; }}
QFontComboBox:hover, QFontComboBox:focus {{ border-color: #55555B; }}
QFontComboBox::drop-down {{ border: none; width: 28px; }}
QFontComboBox::down-arrow {{ image: none; }}
QComboBox QLineEdit {{ background: transparent; border: none; padding: 0; }}
QAbstractItemView {{ background: #1F1F23; border: 1px solid #34343A; selection-background-color: #3A3426;
                    selection-color: {TEXT}; outline: none; }}
QFrame#stepper {{ background: #26262A; border: 1px solid #34343A; border-radius: 8px; }}
QFrame#stepper QDoubleSpinBox {{ background: transparent; border: none; min-height: 30px; }}
QFrame#stepper QPushButton {{ background: transparent; border: none; border-radius: 6px; font-size: 16px;
                             color: {SUB}; }}
QFrame#stepper QPushButton:hover {{ background: #34343A; color: {TEXT}; }}
QPushButton#ghost {{ background: #26262A; border: 1px solid #34343A; border-radius: 8px; padding: 8px 16px; }}
QPushButton#ghost:hover {{ border-color: #55555B; }}
QPushButton#ghost:pressed {{ background: #1F1F23; }}
QPushButton#ghost:disabled {{ color: #5C5A56; }}
QToolTip {{ background: #26262A; color: {TEXT}; border: 1px solid #34343A; padding: 4px 8px; }}
QDialog {{ background: {BG}; }}
QDialog QPushButton {{ background: #26262A; border: 1px solid #34343A; border-radius: 6px; padding: 5px 14px; }}
QDialog QLineEdit, QDialog QSpinBox {{ background: #26262A; border: 1px solid #34343A; border-radius: 4px;
                                      padding: 2px 4px; }}
"""

MENU_QSS = f"""
QMenu {{ background: #1A1A1D; border: 1px solid #323237; border-radius: 10px; padding: 6px;
        color: {TEXT}; font-family: {UI_FONT}; font-size: 13px; }}
QMenu::item {{ padding: 8px 30px 8px 30px; border-radius: 6px; background: transparent; }}
QMenu::item:selected {{ background: #2C2C31; }}
QMenu::item:disabled {{ color: {SUB}; }}
QMenu::separator {{ height: 1px; background: #2C2C31; margin: 6px 8px; }}
QMenu::indicator {{ width: 6px; height: 6px; border-radius: 3px; left: 13px; background: transparent; }}
QMenu::indicator:checked {{ background: {GOLD}; }}
"""


def style_menu(m):
    m.setWindowFlags(m.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    m.setAttribute(Qt.WA_TranslucentBackground); m.setStyleSheet(MENU_QSS)


def icon_font(px):
    fam = "Segoe Fluent Icons" if QFontDatabase.hasFamily("Segoe Fluent Icons") else "Segoe MDL2 Assets"
    f = QFont(fam); f.setPixelSize(px); return f


def to_q(c): return QColor(c) if isinstance(c, str) else QColor(*c)


def blend(a, b, k):
    a, b = QColor(a), QColor(b)
    return QColor(*(round(x + (y - x) * k) for x, y in zip(a.getRgb(), b.getRgb())))


def label(text, name=""):
    l = QLabel(text); l.setObjectName(name); return l


def painter(w):
    p = QPainter(w); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing); return p


# ---------------- 控件 ----------------
class Switch(QAbstractButton):
    def __init__(self, cb):
        super().__init__(); self.setCheckable(True); self.setFixedSize(42, 24)
        self.setCursor(Qt.PointingHandCursor); self.pos_ = 0.0
        self.an = QVariantAnimation(self); self.an.setDuration(160); self.an.setEasingCurve(QEasingCurve.OutCubic)
        self.an.valueChanged.connect(self._set)
        self.toggled.connect(self._go); self.toggled.connect(cb)

    def _set(self, v): self.pos_ = v; self.update()

    def _go(self, on):
        self.an.stop()
        if not self.isVisible(): return self._set(float(on))
        self.an.setStartValue(float(self.pos_)); self.an.setEndValue(float(on)); self.an.start()

    def paintEvent(self, _):
        p = painter(self); k = self.pos_; r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(blend("#55555B" if self.underMouse() else "#45454B", GOLD, k), 1))
        p.setBrush(blend("#2A2A2F", GOLD, k)); p.drawRoundedRect(r, 11, 11)
        p.setPen(Qt.NoPen); p.setBrush(blend("#B9B6B0", "#1C1710", k))
        p.drawEllipse(QPointF(12 + 18 * k, 12), 7.5, 7.5)


class Slider(QWidget):
    """滑块 + 数值；滚轮留给页面滚动，避免误改。"""
    def __init__(self, lo, hi, suffix, cb):
        super().__init__(); h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(10)
        self.s = QSlider(Qt.Horizontal); self.s.setRange(lo, hi); self.s.setFixedWidth(210)
        self.s.setCursor(Qt.PointingHandCursor); self.s.wheelEvent = lambda e: e.ignore()
        self.v = label("", "value"); self.v.setFixedWidth(56); self.v.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.show_ = lambda n: self.v.setText(f"{n}{suffix}")
        self.s.valueChanged.connect(self.show_); self.s.valueChanged.connect(cb)
        h.addWidget(self.s); h.addWidget(self.v)

    def set(self, n): self.s.setValue(n); self.show_(self.s.value())


class Stepper(QFrame):
    def __init__(self, lo, hi, step, dec, suffix, cb):
        super().__init__(); self.setObjectName("stepper"); self.setFixedWidth(164)
        h = QHBoxLayout(self); h.setContentsMargins(3, 1, 3, 1); h.setSpacing(0)
        self.sp = QDoubleSpinBox(); self.sp.setRange(lo, hi); self.sp.setSingleStep(step); self.sp.setDecimals(dec)
        self.sp.setSuffix(suffix); self.sp.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.sp.setAlignment(Qt.AlignCenter); self.sp.setKeyboardTracking(False)
        self.sp.wheelEvent = lambda e: e.ignore(); self.sp.valueChanged.connect(cb)
        for t, d in (("−", self.sp.stepDown), ("+", self.sp.stepUp)):
            b = QPushButton(t); b.setFixedSize(30, 28); b.setAutoRepeat(True); b.clicked.connect(d)
            b.setCursor(Qt.PointingHandCursor)
            if t == "−": h.addWidget(b); h.addWidget(self.sp, 1)
            else: h.addWidget(b)


class FontBox(QFontComboBox):
    def __init__(self, cb):
        super().__init__(); self.setFixedWidth(270); self.currentFontChanged.connect(cb)

    def wheelEvent(self, e): e.ignore()

    def paintEvent(self, e):
        super().paintEvent(e); p = painter(self); p.setPen(QPen(QColor(SUB), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x, y = self.width() - 18, self.height() / 2
        p.drawPolyline([QPointF(x - 4, y - 2), QPointF(x, y + 2), QPointF(x + 4, y - 2)])


class ColorButton(QAbstractButton):
    def __init__(self, title, on_pick, alpha=True):
        super().__init__(); self.title, self.on_pick, self.alpha = title, on_pick, alpha
        self.setFixedSize(34, 34); self.setCursor(Qt.PointingHandCursor); self.setToolTip(title)
        self.color = QColor("white"); self.clicked.connect(self.pick)

    def set(self, c): self.color = to_q(c); self.update()

    def paintEvent(self, _):
        p = painter(self); c = QPointF(17, 17)
        p.setPen(QPen(QColor("#77747A" if self.underMouse() else "#45454B"), 1.5)); p.setBrush(Qt.NoBrush)
        p.drawEllipse(c, 15.5, 15.5); p.setPen(Qt.NoPen); p.setBrush(self.color); p.drawEllipse(c, 11.5, 11.5)

    def pick(self):
        opt = QColorDialog.ShowAlphaChannel if self.alpha else QColorDialog.ColorDialogOption(0)
        c = QColorDialog.getColor(self.color, self.window(), self.title, opt)
        if c.isValid(): self.set(c); self.on_pick(c)


class NavButton(QAbstractButton):
    def __init__(self, glyph, text):
        super().__init__(); self.glyph = glyph; self.setText(text); self.setCheckable(True)
        self.setFixedHeight(40); self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, _):
        p = painter(self); on = self.isChecked(); r = QRectF(self.rect())
        if on or self.underMouse():
            p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 20 if on else 10)); p.drawRoundedRect(r, 8, 8)
        p.setFont(icon_font(16)); p.setPen(QColor(GOLD if on else SUB))
        p.drawText(QRectF(12, 0, 22, r.height()), Qt.AlignCenter, self.glyph)
        f = QFont(self.font()); f.setWeight(QFont.DemiBold if on else QFont.Normal); p.setFont(f)
        p.setPen(QColor(TEXT if on else "#B9B6B0"))
        p.drawText(r.adjusted(46, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text())


class ThemeTile(QAbstractButton):
    """用主题自己的背景、字体和填色画出来的小样。"""
    def __init__(self, t):
        super().__init__(); self.t = t; self.setCheckable(True); self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(84); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setToolTip(f"{t['name']} · {t['font']}"); self.setAccessibleName(t["name"])

    def paintEvent(self, _):
        p, t = painter(self), self.t; r = QRectF(self.rect()).adjusted(4, 4, -4, -4)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        if t["alpha"] == 0: g.setColorAt(0, QColor("#4A5A6A")); g.setColorAt(1, QColor("#6B6672"))
        else: g.setColorAt(0, QColor(*t["bg"])); g.setColorAt(1, QColor(*(t.get("bg2") or t["bg"])))
        p.setBrush(g); p.setPen(QPen(QColor(255, 255, 255, 60 if self.underMouse() else 26), 1))
        p.drawRoundedRect(r, 10, 10)
        draw_sample(p, r, t, t["name"], 22, 0.5)
        if self.isChecked():
            p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(GOLD), 2))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 13, 13)


def draw_sample(p, r, t, text, size, k, bold=True, shadow=False):
    """在 r 中央画一行半填色歌词。"""
    kit = Kit.get(t["font"], QFont.Bold if bold and t.get("heavy", True) else QFont.Normal)
    path, ends = kit.shape(text); sc = min(size * t.get("scale", 1.0) / REF, (r.width() - 24) / max(1, ends[-1]))
    w, b = ends[-1] * sc, path.boundingRect()
    x = r.center().x() - b.center().x() * sc
    path = QTransform(sc, 0, 0, sc, x, r.center().y() - b.center().y() * sc).map(path)
    if shadow:
        s = 255 if sum(t["bg"]) >= 384 else 0; p.fillPath(path.translated(0, 1.8), QColor(s, s, s, 120))
    if t.get("outline"):
        p.strokePath(path, QPen(to_q(t["outline"]), max(1.5, REF * sc * 0.11), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.fillPath(path, to_q(t["unsung"]))
    g = QLinearGradient(x, 0, x + max(1, w), 0); n = max(1, len(t["sung"]) - 1)
    for i, c in enumerate(t["sung"]): g.setColorAt(i / n, QColor(c))
    p.save(); p.setClipRect(QRectF(r.left(), r.top(), x + w * k - r.left(), r.height())); p.fillPath(path, g); p.restore()


class Preview(QWidget):
    """顶部实时预览：随设置即时变化。"""
    def __init__(self, win):
        super().__init__(); self.win = win; self.setFixedHeight(136)
        self.tm = QTimer(self); self.tm.timeout.connect(self.update)

    def showEvent(self, e): self.tm.start(33)
    def hideEvent(self, e): self.tm.stop()

    def paintEvent(self, _):
        p, cfg, t = painter(self), self.win.cfg, self.win.theme; r = QRectF(self.rect())
        clip = QPainterPath(); clip.addRoundedRect(r, 12, 12); p.setClipPath(clip)
        g = QLinearGradient(r.topLeft(), r.bottomRight())  # 模拟桌面壁纸
        for at, c in ((0, "#30404C"), (0.55, "#5B6670"), (1, "#8C7B70")): g.setColorAt(at, QColor(c))
        p.fillRect(r, g); card = r.adjusted(34, 18, -34, -18)
        if not cfg["only"] and t["alpha"] > 0:
            a = int(255 * t["alpha"]); bg = QLinearGradient(card.topLeft(), card.bottomRight())
            bg.setColorAt(0, QColor(*t["bg"], a)); bg.setColorAt(1, QColor(*(t.get("bg2") or t["bg"]), a))
            p.setBrush(bg); p.setPen(QPen(QColor(*t["border"]), 1))
            rad = min(cfg["radius"], card.height() / 2); p.drawRoundedRect(card, rad, rad)
        sh = cfg["only"] or cfg["shadow"] or t["alpha"] < 0.5
        k = min(1.0, (time.time() % 5) / 4)
        rows = [("晚风吹过这条街 Summer Night", min(cfg["size"], 40) * 0.82, None)]
        if cfg["trans"]: rows.append(("这里是翻译", 15, t["trans"]))
        if cfg["show_next"]: rows.append(("我们慢慢走回家", 16, t["dim"]))
        hs = [s * 1.5 for _, s, _ in rows]; y = card.center().y() - sum(hs) / 2
        for (text, s, c), h in zip(rows, hs):
            row = QRectF(card.left(), y, card.width(), h); y += h
            tt = t if c is None else {**t, "unsung": c}
            draw_sample(p, row, tt, text, s, k if c is None else -1, cfg["bold"], sh)


class DockPicker(QWidget):
    """五个小屏幕示意图，选择歌词停靠的位置。"""
    picked = Signal(str)
    OPTS = (("float", "悬浮"), ("top", "上边"), ("bottom", "下边"), ("left", "左边"), ("right", "右边"))

    class Opt(QAbstractButton):
        def __init__(self, k, name):
            super().__init__(); self.k = k; self.setText(name); self.setCheckable(True)
            self.setFixedHeight(96); self.setCursor(Qt.PointingHandCursor)

        def paintEvent(self, _):
            p = painter(self); on = self.isChecked(); w = self.width()
            s = QRectF(w / 2 - 41, 8, 82, 52)
            p.setPen(QPen(QColor(GOLD if on else "#66636A" if self.underMouse() else "#45454B"), 1.5))
            p.setBrush(QColor("#232327")); p.drawRoundedRect(s, 7, 7)
            c = s.center()
            bar = {"float": QRectF(c.x() - 23, c.y() + 5, 46, 8), "top": QRectF(c.x() - 23, s.top() + 4, 46, 8),
                   "bottom": QRectF(c.x() - 23, s.bottom() - 12, 46, 8), "left": QRectF(s.left() + 4, c.y() - 17, 8, 34),
                   "right": QRectF(s.right() - 12, c.y() - 17, 8, 34)}[self.k]
            p.setPen(Qt.NoPen); p.setBrush(QColor(GOLD if on else "#77747A")); p.drawRoundedRect(bar, 3, 3)
            p.setPen(QColor(TEXT if on else SUB))
            p.drawText(QRectF(0, 66, w, 22), Qt.AlignCenter, self.text())

    def __init__(self):
        super().__init__(); h = QHBoxLayout(self); h.setContentsMargins(8, 10, 8, 8); h.setSpacing(4)
        self.grp = QButtonGroup(self); self.btns = {}
        for k, n in self.OPTS:
            b = self.Opt(k, n); self.grp.addButton(b); h.addWidget(b); self.btns[k] = b
            b.clicked.connect(lambda _=False, k=k: self.picked.emit(k))

    def set(self, k): self.btns[k].setChecked(True)


class Chip(QAbstractButton):
    def __init__(self, text):
        super().__init__(); self.setText(text); self.setCheckable(True); self.setFixedHeight(40)
        self.setCursor(Qt.PointingHandCursor); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, _):
        p, on = painter(self), self.isChecked(); r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor(GOLD if on else "#55555B" if self.underMouse() else "#34343A"), 1.5 if on else 1))
        p.setBrush(QColor("#2E291F" if on else "#26262A")); p.drawRoundedRect(r, 8, 8)
        p.setPen(QColor(TEXT if on else "#B9B6B0")); p.drawText(r, Qt.AlignCenter, self.text())


# ---------------- 窗口 ----------------
class SettingsWindow(QWidget):
    def __init__(self, lyric_win, themes, save):
        super().__init__(None, Qt.Window)
        self.w, self.themes, self.save_cfg, self.loading = lyric_win, themes, save, False
        self.setWindowTitle("小金桌面歌词"); self.setObjectName("root"); self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet(QSS); self.setWindowIcon(icons.icon())
        self.resize(880, 680); self.setMinimumSize(800, 560)
        root = QHBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)

        side = QWidget(); side.setObjectName("side"); side.setAttribute(Qt.WA_StyledBackground); side.setFixedWidth(204)
        sv = QVBoxLayout(side); sv.setContentsMargins(14, 20, 14, 18); sv.setSpacing(4)
        br = QHBoxLayout(); br.setSpacing(10); br.setContentsMargins(6, 0, 0, 18)
        logo = QLabel(); logo.setPixmap(icons.icon().pixmap(QSize(34, 34))); br.addWidget(logo)
        br.addWidget(label("小金桌面歌词", "brand")); br.addStretch(); sv.addLayout(br)
        root.addWidget(side)

        main = QVBoxLayout(); main.setContentsMargins(28, 22, 18, 0); main.setSpacing(16); root.addLayout(main, 1)
        self.h1 = label("", "h1"); main.addWidget(self.h1)
        pv = QHBoxLayout(); pv.setContentsMargins(0, 0, 10, 0); pv.addWidget(Preview(lyric_win)); main.addLayout(pv)
        self.stack = QStackedWidget(); main.addWidget(self.stack, 1)

        self.nav = []; grp = QButtonGroup(self)
        for i, (glyph, name, page) in enumerate((
                ("\uE790", "主题", self.page_theme), ("\uE771", "背景与外形", self.page_look),
                ("\uE8D2", "文字与颜色", self.page_text), ("\uE8D6", "歌词", self.page_lyric),
                ("\uE7F4", "位置与锁定", self.page_place), ("\uE7F6", "播放器", self.page_player), ("\uE895", "更新", self.page_update))):
            b = NavButton(glyph, name); grp.addButton(b); sv.addWidget(b); self.nav.append(b)
            b.clicked.connect(lambda _=False, i=i: self.go(i))
            sc = QScrollArea(); sc.setWidgetResizable(True); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            sc.setFrameShape(QFrame.NoFrame); sc.setWidget(page()); sc.viewport().setAutoFillBackground(False)
            self.stack.addWidget(sc)
        sv.addStretch()
        find = QPushButton("找回歌词"); find.setObjectName("ghost"); find.setCursor(Qt.PointingHandCursor)
        find.setToolTip("显示歌词，并移到这个窗口下方"); find.clicked.connect(lambda: self.w.locate())
        self.btn_find = find; sv.addWidget(find); sv.addSpacing(12)
        self.song = label("", "song"); self.song.setContentsMargins(8, 0, 0, 0); sv.addWidget(self.song)
        self.tm = QTimer(self); self.tm.timeout.connect(self.show_song); self.tm.start(700)
        self.go(0)

    def go(self, i):
        self.nav[i].setChecked(True); self.h1.setText(self.nav[i].text()); self.stack.setCurrentIndex(i)

    def show_song(self):
        if not self.isVisible(): return
        src = getattr(self.w.lines, "source", "")
        self.src_text.setText((f"当前歌词来自{src}。" if src else "") + "优先使用正在跟随的播放器自己的歌词，找不到时再查其他来源。")
        self.show_update(); pl = self.w.player; f = QFontMetricsF(self.song.font())
        state = f"{pl.name} · {'播放中' if pl.playing else '已暂停'}" if pl.name else "播放中" if pl.playing else "已暂停"
        self.now_player.setText(
            "还没有检测到播放器。打开播放器放一首歌试试。" if not pl.name else
            f"正在跟随{pl.name}。它不提供播放进度，由本软件计时：换歌时自动归零，拖动进度条后请用右键菜单的「校准这首歌」。" if pl.local else
            f"正在跟随{pl.name}，进度与播放器同步。")
        self.song.setText(f"{state}\n{f.elidedText(pl.title, Qt.ElideRight, 160)}" if pl.title else "等待播放")

    def showEvent(self, e):
        self.show_song()
        try:  # 标题栏跟随深色配色（Win11；旧系统自动忽略）
            dwm, h = ctypes.windll.dwmapi, ctypes.c_void_p(int(self.winId()))
            for attr, val in ((20, 1), (35, 0x00161414), (34, 0x002C2828)):
                v = ctypes.c_int(val); dwm.DwmSetWindowAttribute(h, attr, ctypes.byref(v), 4)
        except Exception: pass

    # ---------- 搭建 ----------
    @property
    def cfg(self): return self.w.cfg

    def page(self, *items):
        pg = QWidget(); pg.setObjectName("page"); v = QVBoxLayout(pg); v.setContentsMargins(0, 0, 10, 24); v.setSpacing(10)
        for it in items: v.addWidget(label(it, "group") if isinstance(it, str) else it)
        v.addStretch(); return pg

    def card(self, *rows):
        """rows: (标题, 说明, 控件) 或单个控件。"""
        f = QFrame(); f.setObjectName("card"); v = QVBoxLayout(f); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        for i, row in enumerate(rows):
            if i:
                hb = QHBoxLayout(); hb.setContentsMargins(18, 0, 18, 0); ln = QFrame(); ln.setObjectName("hair")
                hb.addWidget(ln); v.addLayout(hb)
            if isinstance(row, QWidget): v.addWidget(row); continue
            title, sub, ctl = row; h = QHBoxLayout(); h.setContentsMargins(18, 13, 18, 13); h.setSpacing(16)
            col = QVBoxLayout(); col.setSpacing(3); col.addWidget(label(title))
            if sub:
                s = label(sub, "sub"); s.setWordWrap(True); col.addWidget(s)
            h.addLayout(col, 1)
            for c in (ctl if isinstance(ctl, list) else [ctl]): h.addWidget(c, 0, Qt.AlignVCenter)
            v.addLayout(h)
        return f

    def apply(self, key=None, val=None, over=False):
        if self.loading: return
        self.w.poke()
        if key:
            if over: self.cfg["over"][key] = val
            else: self.cfg[key] = val
        self.save_cfg(self.cfg); self.w.update()

    def call(self, fn): return lambda v: None if self.loading else fn(v)

    # ---------- 页面 ----------
    def page_theme(self):
        box = QWidget(); g = QGridLayout(box); g.setContentsMargins(0, 0, 0, 0); g.setSpacing(8)
        self.theme_btns = {}; grp = QButtonGroup(self)
        for n, (k, t) in enumerate(self.themes.items()):
            b = ThemeTile(t); grp.addButton(b); g.addWidget(b, n // 3, n % 3); self.theme_btns[k] = b
            b.clicked.connect(lambda _=False, k=k: self.w.set_theme(k))
        return self.page(box)

    def page_look(self):
        self.ck_only = Switch(self.call(lambda on: self.w.set_only(on)))
        self.s_alpha = Slider(0, 100, "%", lambda v: self.apply("alpha", v / 100, over=True))
        self.c_bg = ColorButton("背景颜色", lambda c: self.apply("bg", [c.red(), c.green(), c.blue()], over=True), False)
        self.s_radius = Slider(0, 40, " px", lambda v: self.apply("radius", v))
        self.s_width = Slider(360, 1800, " px", self.call(lambda v: self.w.set_width(v)))
        return self.page(
            self.card(("仅显示歌词", "隐藏背景、边框和工具栏，只留文字", self.ck_only)),
            "背景", self.card(("不透明度", "", self.s_alpha), ("颜色", "", self.c_bg), ("圆角", "", self.s_radius)),
            "尺寸", self.card(("歌词条长度", "竖排时为高度", self.s_width)))

    def page_text(self):
        self.font_box = FontBox(lambda f: self.apply("font", f.family(), over=True))
        self.sp_size = Stepper(20, 72, 2, 0, " px", self.call(lambda v: self.w.set_size(int(v))))
        self.ck_bold = Switch(lambda on: self.apply("bold", on))
        self.ck_shadow = Switch(lambda on: self.apply("shadow", on))
        self.ck_auto_color = Switch(lambda on: self.apply("auto_color", on))
        self.c_unsung = ColorButton("未唱", lambda c: self.apply("unsung", list(c.getRgb()), over=True))
        self.c_sung = [ColorButton(n, lambda c, i=i: self.set_sung(i, c), False)
                       for i, n in enumerate(("已唱 · 起点", "已唱 · 中间", "已唱 · 终点"))]
        self.c_dim = ColorButton("下一句", lambda c: self.apply("dim", list(c.getRgb()), over=True))
        self.c_trans = ColorButton("翻译", lambda c: self.apply("trans", [c.red(), c.green(), c.blue()], over=True), False)
        reset = QPushButton("恢复默认"); reset.setObjectName("ghost"); reset.setCursor(Qt.PointingHandCursor)
        reset.clicked.connect(lambda: self.w.set_theme(self.cfg["theme"]))
        return self.page(
            "文字", self.card(("字体", "", self.font_box), ("字号", "也可以在歌词上滚动滚轮", self.sp_size),
                            ("加粗", "自带粗细的艺术字体不受影响", self.ck_bold),
                            ("文字阴影", "背景透明时始终开启", self.ck_shadow)),
            "颜色", self.card(("自动适应背景", "按歌词背后的画面调整深浅，保留主题色调。背景卡片不透明时不需要调整", self.ck_auto_color),
                            ("已唱", "从左到右的渐变", self.c_sung), ("未唱", "", self.c_unsung),
                            ("下一句", "", self.c_dim), ("翻译", "", self.c_trans)),
            self.card(("恢复当前主题", "清除自定义的颜色、字体、透明度和圆角", reset)))

    def set_sung(self, i, c):
        stops = list(self.w.theme["sung"])
        while len(stops) < 3: stops.append(stops[-1])
        stops[i] = c.name(); self.apply("sung", stops[:3], over=True)

    def page_lyric(self):
        self.sp_off = Stepper(-10, 10, 0.1, 1, " 秒", lambda v: self.apply("offset", round(v, 2)))
        self.ck_trans = Switch(lambda on: self.apply("trans", on))
        self.ck_next = Switch(lambda on: self.apply("show_next", on))
        self.ck_pause = Switch(lambda on: self.apply("pause_hide", on))
        self.sp_pause = Stepper(1, 600, 1, 0, " 秒", lambda v: self.apply("pause_secs", int(v)))
        self.src_text = label("", "sub"); self.src_text.setWordWrap(True)
        return self.page(self.src_text, "同步", self.card(("整体偏移", "对所有歌曲生效，正数提前，负数延后。只想调一首歌时，用右键菜单的「校准这首歌」", self.sp_off)),
                         "显示", self.card(("翻译", "外文歌有翻译时显示", self.ck_trans), ("下一句", "", self.ck_next)),
                         "暂停时", self.card(("暂停后渐隐", "先提示并倒数 5 秒，再渐隐；继续播放时重新显示", self.ck_pause),
                                           ("等待时间", "", self.sp_pause)))

    def page_player(self):
        box = QWidget(); g = QGridLayout(box); g.setContentsMargins(16, 16, 16, 16); g.setSpacing(8)
        self.pl_btns = {}; grp = QButtonGroup(self)
        for n, (k, name) in enumerate([("auto", "自动")] + [(k, v[0]) for k, v in players.PLAYERS.items()]):
            b = Chip(name); grp.addButton(b); g.addWidget(b, n // 4, n % 4); self.pl_btns[k] = b
            b.clicked.connect(lambda _=False, k=k: self.w.set_player(k))
        self.ck_follow = Switch(self.call(lambda on: self.w.set_follow(on)))
        self.now_player = label("", "sub"); self.now_player.setWordWrap(True)
        return self.page(
            "跟随哪个播放器", self.card(box), self.now_player,
            self.card(("随播放器启动和关闭", "播放器打开时自动启动歌词，退出时一起退出。会添加一个开机启动项，关闭后自动删除", self.ck_follow)),
            "说明", self.card(("自动", "跟随正在播放的那个。浏览器和视频软件不会被识别", []),
                            ("QQ 音乐、酷狗音乐没反应", "在播放器的设置里开启「系统播放控件」或「系统媒体传输控件」", [])))

    def page_update(self):
        self.up_btn = QPushButton("检查更新"); self.up_btn.setObjectName("ghost"); self.up_btn.setCursor(Qt.PointingHandCursor)
        self.up_btn.clicked.connect(self.do_update)
        test = QPushButton("测速"); test.setObjectName("ghost"); test.setCursor(Qt.PointingHandCursor); self.up_test = test
        test.clicked.connect(lambda: self.w.updater and self.w.updater.test_lines())
        self.ck_update = Switch(lambda on: self.apply("auto_update", on))
        self.up_text = label("", "sub"); self.up_text.setWordWrap(True)
        self.up_notes = label(""); self.up_notes.setWordWrap(True); self.up_notes.setContentsMargins(18, 14, 18, 14)
        self.up_card = self.card(self.up_notes); self.up_card.hide()
        box = QWidget(); g = QGridLayout(box); g.setContentsMargins(18, 14, 18, 14); g.setHorizontalSpacing(24); g.setVerticalSpacing(10)
        self.up_lines = {}
        for n, name in enumerate(update.LINES):
            a, b = label(name), label("—", "value"); b.setAlignment(Qt.AlignRight | Qt.AlignVCenter); c = n % 2 * 2
            g.addWidget(a, n // 2, c); g.addWidget(b, n // 2, c + 1); self.up_lines[name] = (a, b)
        return self.page(
            self.card((f"当前版本 {update.current()['version']}", "", self.up_btn),
                      ("自动更新", "每 6 小时检查一次，下载好后在退出时安装", self.ck_update)), self.up_text, self.up_card,
            "下载线路", self.card(("自动选择最快的线路", "文件由 GitHub 或 jsDelivr 官方提供的校验值核对，线路只负责传输", test), box))

    def do_update(self):
        u = self.w.updater
        if not u: return
        if u.ready: u.install_now()
        elif u.page: QDesktopServices.openUrl(QUrl(u.page))
        else: u.check()

    def show_update(self):
        u = self.w.updater
        if not u: return
        self.up_text.setText(u.text or (f"新版本 {u.ready} 已准备好，退出后自动安装" if u.ready else "")); self.up_text.setVisible(bool(self.up_text.text()))
        self.up_btn.setText("重启并安装" if u.ready else "打开下载页" if u.page else "检查更新"); self.up_btn.setEnabled(not u.busy); self.up_test.setEnabled(not u.busy)
        self.up_notes.setText(f"{u.found} 更新内容\n" + "\n".join("·  " + n for n in u.notes) if u.found and u.notes else "")
        self.up_card.setVisible(bool(self.up_notes.text())); seen = dict(u.lines)
        for n, (a, b) in self.up_lines.items():
            b.setText("—" if n not in seen else f"{seen[n]} 毫秒" if seen[n] is not None else "连不上")
            col = GOLD if n == u.line and seen.get(n) is not None else TEXT; a.setStyleSheet(f"color: {col};")

    def page_place(self):
        self.dock = DockPicker(); self.dock.picked.connect(lambda k: self.w.set_dock(k))
        self.ck_auto = Switch(lambda on: self.apply("auto_dock", on))
        self.ck_lock = Switch(self.call(lambda on: self.w.set_locked(on)))
        return self.page(
            "停靠位置", self.card(self.dock, ("拖到边缘自动吸附", "上、左、右三边生效，左右两边自动变为竖排", self.ck_auto)),
            "鼠标", self.card(("锁定歌词", "鼠标完全穿透。点锁图标解锁，仅显示歌词时从托盘菜单解锁", self.ck_lock)))

    # ---------- 同步当前状态到控件 ----------
    def load(self):
        self.loading = True
        try:
            th, cfg = self.w.theme, self.cfg
            for k, b in self.theme_btns.items(): b.setChecked(k == cfg["theme"])
            self.ck_only.setChecked(cfg["only"]); self.s_alpha.set(round(th["alpha"] * 100)); self.c_bg.set(th["bg"])
            self.s_radius.set(cfg["radius"]); self.s_width.set(cfg["width"])
            self.font_box.setCurrentFont(QFont(th["font"])); self.sp_size.sp.setValue(cfg["size"])
            self.ck_auto_color.setChecked(cfg["auto_color"]); self.ck_bold.setChecked(cfg["bold"]); self.ck_shadow.setChecked(cfg["shadow"])
            self.c_unsung.set(th["unsung"]); self.c_dim.set(th["dim"]); self.c_trans.set(th["trans"])
            stops = list(th["sung"])
            while len(stops) < 3: stops.append(stops[-1])
            for b, c in zip(self.c_sung, stops): b.set(c)
            self.sp_off.sp.setValue(cfg["offset"]); self.ck_trans.setChecked(cfg["trans"])
            self.ck_next.setChecked(cfg["show_next"]); self.ck_follow.setChecked(cfg["follow_app"]); self.ck_update.setChecked(cfg["auto_update"])
            self.ck_pause.setChecked(cfg["pause_hide"]); self.sp_pause.sp.setValue(cfg["pause_secs"]); self.dock.set(cfg["dock"])
            self.ck_auto.setChecked(cfg["auto_dock"]); self.ck_lock.setChecked(cfg["locked"])
            self.pl_btns.get(cfg["player"], self.pl_btns["auto"]).setChecked(True)
        finally:
            self.loading = False
