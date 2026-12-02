# -*- coding: utf-8 -*-
"""小金桌面歌词 - 文字轮廓：按基准字号生成一次并缓存；字体里没有的字，换成字形最接近的字体。"""
import math, re, unicodedata
from collections import OrderedDict
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import (QFont, QFontDatabase, QFontMetricsF, QImage, QPainter, QPainterPath, QPainterPathStroker, QRawFont, QTransform)

REF = 80  # 基准像素字号；实际显示时按比例缩放，没有取整跳动

# 参与「谁最像」比较的字体，没装的自动跳过
CANDIDATES = (
    "Microsoft YaHei UI", "Microsoft JhengHei UI", "Noto Sans SC", "Noto Sans TC", "Noto Sans JP", "阿里巴巴普惠体",
    "DengXian", "SimHei", "Yu Gothic UI", "Meiryo UI", "Malgun Gothic", "YouYuan", "有爱魔兽圆体 CN", "得意黑",
    "Noto Serif SC", "SimSun", "FangSong", "STZhongsong", "Yu Mincho", "Batang", "PMingLiU-ExtB",
    "KaiTi", "STKaiti", "DFKai-SB", "STXingkai", "STXinwei", "LiSu", "方正舒体", "方正姚体", "Oz焦糖下午茶",
    "庞门正道真贵楷体", "钟齐志莽行书", "江西拙楷", "Segoe UI", "Segoe UI Symbol", "SimSun-ExtB",
    "Noto Sans SC Black", "Noto Sans JP Black", "Noto Serif SC Black", "千图厚黑体", "Malgun Gothic Semilight")
HAN, LATIN_S = "永风我的爱", "aegnS"
CELL = 24


def make_font(family, weight):
    f = QFont(family); f.setPixelSize(REF); f.setWeight(weight)
    f.setLetterSpacing(QFont.PercentageSpacing, 104); f.setHintingPreference(QFont.PreferNoHinting)
    return f


class Face:
    """一个字体：能否显示某个字、某个字的小图。"""
    cache = {}

    @classmethod
    def get(cls, family):
        if family not in cls.cache: cls.cache[family] = cls(family)
        return cls.cache[family]

    def __init__(self, family):
        self.family, self.known = family, {}
        self.raw = QRawFont.fromFont(make_font(family, QFont.Normal))
        p = self.raw.pathForGlyph(0); self.box = (p.elementCount(), p.boundingRect())  # 缺字时画的方框

    def has(self, ch):
        if ch not in self.known: self.known[ch] = self._has(ch)
        return self.known[ch]

    def _has(self, ch):
        if not self.raw.isValid() or not self.raw.supportsCharacter(ord(ch)): return False
        g = self.raw.glyphIndexesForString(ch)
        if not g or g[0] == 0: return False
        p = self.raw.pathForGlyph(g[0])  # 有些字体声称支持，画出来却是空白或方框
        return not p.isEmpty() and (p.elementCount(), p.boundingRect()) != self.box

    def thumb(self, ch, weight, memo={}):
        """(小图, 笔画粗细, 高度, 中心到基线的距离)，小图按外框归一化，只比较字形。"""
        key = (self.family, ch, weight)
        if key not in memo:
            p = QPainterPath(); p.addText(QPointF(0, 0), make_font(self.family, weight), ch); b = p.boundingRect()
            k = (CELL - 2) / max(b.width(), b.height(), 1)
            img = QImage(CELL, CELL, QImage.Format_Grayscale8); img.fill(0); q = QPainter(img)
            q.setRenderHint(QPainter.Antialiasing); q.translate(CELL / 2, CELL / 2); q.scale(k, k)
            q.translate(-b.center()); q.fillPath(p, Qt.white); q.end()
            px = bytes(img.constBits()); area = sum(px) / 255 / k / k
            edge = sum(math.dist((a.x(), a.y()), (c.x(), c.y())) for g in map(list, p.simplified().toSubpathPolygons()) for a, c in zip(g, g[1:]))
            memo[key] = (px, 2 * area / max(1, edge), b.height(), b.center().y())  # 粗细 ≈ 面积 ÷ 半周长
        return memo[key]


class Sub:
    """一个替代字体，以及让它和主字体大小、位置对齐的参数。"""
    def __init__(self, font, scale=1.0, dy=0.0, extra=0.0):
        self.font, self.fm, self.scale, self.dy, self.extra, self.fat = font, QFontMetricsF(font), scale, dy, extra, {}

    def outline(self, text):
        """一段文字的轮廓；笔画比主字体细时，沿边缘加粗 extra。"""
        p = QPainterPath(); p.addText(QPointF(0, 0), self.font, text)
        if self.extra < 0.6: return p
        out, x = QPainterPath(), 0.0; out.setFillRule(Qt.WindingFill)
        for i, ch in enumerate(text):
            if unicodedata.category(ch) in ("Mn", "Mc", "Me", "Cf"): return self.thicken(p)  # 有组合符号时整段处理
            if ch not in self.fat:
                g = QPainterPath(); g.addText(QPointF(0, 0), self.font, ch); self.fat[ch] = self.thicken(g)
            out.addPath(self.fat[ch].translated(self.fm.horizontalAdvance(text[:i]), 0))
        return out

    def thicken(self, p):
        s = QPainterPathStroker(); s.setWidth(self.extra); s.setJoinStyle(Qt.MiterJoin); s.setMiterLimit(2)
        return p.united(s.createStroke(p))


class Kit:
    """主字体 + 缺字时的替代顺序。"""
    cache = {}

    @classmethod
    def get(cls, family, weight):
        key = (family, int(weight))
        if key not in cls.cache: cls.cache[key] = cls(family, weight)
        return cls.cache[key]

    def __init__(self, family, weight):
        self.face, self.weight = Face.get(family), weight
        self.main = Sub(make_font(family, weight)); self.fm = self.main.fm
        self.picked, self.order, self.todo = {}, None, None; self.shapes = OrderedDict()

    def compare(self, face):
        """与主字体的相似度，取常规和粗体里更像的一个。返回 (分数, Sub)。"""
        chars = [c for c in HAN if self.face.has(c) and face.has(c)] or [c for c in LATIN_S if self.face.has(c) and face.has(c)]
        if not chars: return 0.0, Sub(make_font(face.family, self.weight))
        best = None
        for wt in (QFont.Normal, QFont.Bold):
            sim = h = y = ta = tb = 0.0
            for c in chars:
                a, ia, ha, ya = self.face.thumb(c, self.weight); b, ib, hb, yb = face.thumb(c, wt)
                over = sum(map(min, a, b)) / max(1, sum(map(max, a, b)))
                sim += over * 0.4 + min(ia, ib) / max(ia, ib, 0.01) * 0.6  # 字形 + 笔画粗细
                h += ha / max(1, hb); y += ya; ta += ia; tb += ib
            n = len(chars); k = max(0.75, min(1.3, h / n)); yb = sum(face.thumb(c, wt)[3] for c in chars) / n
            if best is None or sim / n > best[0]: best = (sim / n, Sub(make_font(face.family, wt), k, y / n - yb * k,
                                                                         min(REF * 0.04, max(0.0, ta / n / k - tb / n))))
        return best if chars[0] in HAN else (best[0] * 0.8, best[1])  # 只能比字母时可信度低一些

    def rank_step(self):
        """比较一个候选字体；全部比完返回 False。分步做，避免一次卡住界面。"""
        if self.order is not None: return False
        if self.todo is None:
            self.todo = [n for n in CANDIDATES if n != self.face.family and QFontDatabase.hasFamily(n)]; self.scored = []
        if self.todo:
            face = Face.get(self.todo.pop(0)); self.scored.append((face, *self.compare(face)))
        if self.todo: return True
        self.order = [(f, s) for f, _, s in sorted(self.scored, key=lambda x: -x[1])]
        return False

    def ranked(self):
        while self.rank_step(): pass
        return self.order

    def pick(self, ch):
        if ch.isspace() or self.face.has(ch): return self.main
        if ch not in self.picked:
            need = ch + "ñöça" if "\u00c0" <= ch <= "\u024f" else ch  # 有些中文字体的 é 是拼音写法，要求西文完整
            sub = next((s for f, s in self.ranked() if all(map(f.has, need))), None)
            if sub is None:  # 常见字体都没有，再找遍已安装的字体
                for name in QFontDatabase.families():
                    if name[0] != "@" and QFontDatabase.isSmoothlyScalable(name) and Face.get(name).has(ch):
                        sub = self.compare(Face.get(name))[1]; break
            self.picked[ch] = sub or self.main
        return self.picked[ch]

    WORD = re.compile(r"[A-Za-z\u00c0-\u024f]+")

    def runs(self, text):
        """拆成 [(Sub, 片段)]；组合符号跟随前一个字。"""
        out, word = [], {}
        for m in self.WORD.finditer(text):  # 单词里缺一个字母就整词一起换，避免一个词两种字体
            lack = next((c for c in m.group() if not self.face.has(c)), None)
            if lack: word.update(dict.fromkeys(range(*m.span()), self.pick(lack)))
        for i, ch in enumerate(text):
            join = out and (ch.isspace() or unicodedata.category(ch) in ("Mn", "Mc", "Me", "Cf"))
            s = out[-1][0] if join else word.get(i) or self.pick(ch)
            if out and out[-1][0] is s: out[-1][1] += ch
            else: out.append([s, ch])
        return out

    def shape(self, text, vertical=False):
        """返回 (路径, ends)，基准字号；ends[n] 为前 n 个字的长度。横排基线在 y=0，竖排列中心在 x=0。"""
        key = (text, vertical)
        if key in self.shapes: self.shapes.move_to_end(key)
        else:
            self.shapes[key] = (self._vertical if vertical else self._horizontal)(text)
            if len(self.shapes) > 400: self.shapes.popitem(last=False)
        return self.shapes[key]

    def _horizontal(self, text):
        path, ends, x = QPainterPath(), [0.0], 0.0
        for s, t in self.runs(text):
            one = s.outline(t)
            path.setFillRule(one.fillRule()); path.addPath(QTransform(s.scale, 0, 0, s.scale, x, s.dy).map(one))
            ends += [x + s.fm.horizontalAdvance(t[:k]) * s.scale for k in range(1, len(t) + 1)]; x = ends[-1]
        return path, ends

    RUN = re.compile(r"[\x21-\x7e¡-ɏ]+(?: +[\x21-\x7e¡-ɏ]+)*")
    ROTATE = set("（）《》〈〉「」『』【】〔〕—–…～〜ー：；")

    def _vertical(self, text):
        path, ends, y, i = QPainterPath(), [0.0], 0.0, 0
        def put(p, rot):
            path.setFillRule(p.fillRule()); path.addPath((QTransform().translate(0, y).rotate(90) if rot else QTransform().translate(0, y)).map(p))
        while i < len(text):
            m = self.RUN.match(text, i)
            if m:  # 英文/数字整段顺时针旋转
                p, e = self.shape(m.group()); put(p.translated(0, self.fm.capHeight() / 2), True)
                ends += [y + v for v in e[1:]]; y = ends[-1] + REF * 0.08; ends[-1] = y; i = m.end(); continue
            j = i + 1
            while j < len(text) and unicodedata.category(text[j]) in ("Mn", "Mc", "Me", "Cf"): j += 1
            ch = text[i]
            if "０" <= ch <= "９": ch = chr(ord(ch) - 0xFEE0)  # 全角数字：用普通数字的字形，正立居中
            s = self.pick(ch); t = ch + text[i + 1:j]
            if ch.isspace(): y += REF * 0.4
            else:
                g = QTransform().scale(s.scale, s.scale).map(s.outline(t))
                if ch in self.ROTATE: put(g.translated(0, REF * 0.38), True)
                else:
                    dx, dy = (REF * 0.55, -REF * 0.55) if ch in "，。、" else (0, 0)
                    put(g.translated(-s.fm.horizontalAdvance(t) * s.scale / 2 + dx, REF * 0.88 + s.dy + dy), False)
                y += REF * 1.06
            ends += [y] * (j - i); i = j
        return path, ends


# ---------------- 长句分屏 ----------------
_W = r"[^\W\u2e80-\u9fff\uac00-\ud7af\uf900-\ufaff\uff00-\uffef\U00020000-\U0003ffff]"
_TOKEN = re.compile(r"[（(「『《【“‘\[]*(?:" + _W + r"+(?:['’\-]" + _W + r"+)*|.)[\u0300-\u036f\u200d\ufe0f，。、！？…,.!?;:；：）)」』》】”’\]~～]*\s*", re.S)


def tokens(text, ends, limit):
    """拆成不可切开的小段 [(起, 止, 去掉尾部空格的止)]：一个汉字、一个单词，标点跟着前面的字。"""
    out = []
    for m in _TOKEN.finditer(text):
        i, j = m.span(); k = i + len(m.group().rstrip()) or j
        if ends[k] - ends[i] > limit and k - i > 1: out += [(n, n + 1, n + 1) for n in range(i, j)]  # 比一屏还长的单词只能拆开
        else: out.append((i, j, max(k, i + 1)))
    return out


def pages(toks, ends, limit, tol, unit):
    """把一句分成几屏，返回 [(首段, 末段+1, 触发位置)]：唱到触发位置就滚到这一屏。
    limit 为一屏长度，允许多出 tol（半个字）；unit 为一个字的长度。"""
    n = len(toks); start = lambda a: ends[toks[a][0]]; stop = lambda b: ends[toks[b - 1][2]]
    def fit(a):
        b = a + 1
        while b < n and stop(b + 1) - start(a) <= limit + tol: b += 1
        return b
    last = n - 1
    while last > 0 and stop(n) - start(last - 1) <= limit + tol: last -= 1  # 从这里开始能一直看到句尾
    out = [(0, fit(0), 0.0)]
    while out[-1][1] < n:
        a, b, _ = out[-1]; trig = max(start(a) + unit, stop(b) - unit * 1.5)  # 快唱到边缘时提前滚动
        keep = max((i for i in range(a + 1, b + 1) if i < n and start(i) <= trig - limit * 0.25), default=a + 1)  # 留一点已唱的作衔接
        s = max(a + 1, min(last, keep)); out.append((s, fit(s), trig))
    return out
