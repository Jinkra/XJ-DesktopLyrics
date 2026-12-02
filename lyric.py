# -*- coding: utf-8 -*-
"""小金桌面歌词：跟随 QQ 音乐、网易云、酷狗等播放器的桌面歌词，逐字填色。
设计借鉴 folia-desktop-lyric（MIT）：顶栏控制、主题配色、锁定穿透、记住状态、句间不闪空。"""
import asyncio, ctypes, json, math, os, re, sys, threading, time, datetime as dt
from ctypes import wintypes
from PySide6.QtCore import Qt, QTimer, QPoint, QPointF, QRect, QRectF, QEasingCurve
from PySide6.QtGui import (QPainter, QColor, QFont, QFontDatabase, QFontMetricsF, QLinearGradient,
                           QPainterPath, QPen, QTransform, QIcon, QPixmap, QAction, QActionGroup, QCursor)
from PySide6.QtWidgets import QApplication, QWidget, QSystemTrayIcon, QMenu
from settings import SettingsWindow, style_menu, icon_font
import adapt, icons, players, update, watch
from collections import deque
from glyphs import Kit, REF, pages, tokens
from sources import fetch_lyrics
from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as SMTC

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_PATH = watch.CFG
settings_win = None

# ---------------- 主题 ----------------
THEMES = {
    "aurora":  dict(name="极光", bg=(22, 20, 36), alpha=0.82, border=(255, 255, 255, 30),
                    unsung=(255, 255, 255, 120), sung=["#FF8CBE", "#FFD278", "#82DCFF"],
                    dim=(255, 255, 255, 80), trans=(255, 220, 235), font="Microsoft YaHei UI"),
    "sakura":  dict(name="樱花粉", bg=(255, 236, 242), alpha=0.94, border=(255, 150, 180, 100),
                    unsung=(219, 122, 151, 200), sung=["#E8447A", "#E8447A"],
                    dim=(234, 182, 198, 255), trans=(232, 68, 122), font="Microsoft YaHei UI"),
    "vinyl":   dict(name="黑胶复古", bg=(23, 18, 15), alpha=0.95, border=(212, 175, 55, 60),
                    unsung=(138, 116, 85, 255), sung=["#8A6D2B", "#F5E6A8", "#D4AF37"],
                    dim=(92, 76, 57, 255), trans=(212, 175, 55), font="SimSun"),
    "tokyo":   dict(name="东京之夜", bg=(26, 27, 38), alpha=0.88, border=(122, 162, 247, 60),
                    unsung=(86, 95, 137, 255), sung=["#7DCFFF", "#7AA2F7", "#BB9AF7"],
                    dim=(65, 72, 104, 255), trans=(187, 154, 247), font="Microsoft YaHei UI"),
    "neon":    dict(name="赛博霓虹", bg=(10, 5, 20), alpha=0.85, border=(255, 0, 200, 80),
                    unsung=(120, 90, 160, 220), sung=["#00F0FF", "#FF00C8", "#FFEA00"],
                    dim=(90, 60, 130, 255), trans=(0, 240, 255), font="Microsoft YaHei UI"),
    "clear":   dict(name="纯净透明", bg=(0, 0, 0), alpha=0.0, border=(255, 255, 255, 0),
                    unsung=(255, 255, 255, 150), sung=["#FFFFFF", "#9BE7FF"],
                    dim=(255, 255, 255, 110), trans=(230, 240, 255), font="Microsoft YaHei UI"),
}

def _t(name, font, bg, bg2, sung, unsung, dim, trans, border, alpha=0.92, radius=20, outline=None, heavy=False, scale=1.0):
    """bg→bg2 为卡片渐变；outline 为文字描边；heavy=False 表示字体自带字重，不再人工加粗；
    scale 补偿字面偏小的手写字体。"""
    return dict(name=name, font=font, bg=bg, bg2=bg2, alpha=alpha, sung=sung, unsung=unsung, dim=dim,
                trans=trans, border=border, radius=radius, outline=outline, heavy=heavy, scale=scale)

THEMES.update({
    "ocean":    _t("深海蓝调", "优设标题圆", (6, 24, 52), (8, 58, 92), ["#5EF2E0", "#4DB8FF", "#7C8CFF"],
                   (150, 185, 215, 220), (105, 145, 180, 230), (140, 235, 235), (90, 190, 255, 70)),
    "sunset":   _t("落日公路", "优设标题黑", (58, 22, 62), (128, 46, 58), ["#FFE27A", "#FF9A5A", "#FF5F8F"],
                   (225, 180, 190, 210), (195, 145, 160, 220), (255, 220, 170), (255, 170, 120, 80)),
    "sprint":   _t("冲刺橙", "得意黑", (20, 20, 22), (34, 30, 28), ["#FFB300", "#FF6A00", "#FF3D2E"],
                   (200, 200, 200, 200), (140, 140, 140, 230), (255, 205, 130), (255, 106, 0, 110), radius=8),
    "forest":   _t("森林晨雾", "江西拙楷", (22, 44, 36), (48, 78, 56), ["#E9F7A8", "#A5E078", "#5FCFA0"],
                   (185, 208, 190, 210), (135, 165, 145, 230), (222, 240, 190), (165, 224, 120, 70)),
    "palace":   _t("朱墙金瓦", "钟齐志莽行书", (104, 18, 22), (64, 10, 16), ["#FFF1B8", "#FFD15C", "#F2A93B"],
                   (232, 176, 160, 220), (200, 130, 118, 230), (255, 222, 150), (255, 209, 92, 120), radius=10, scale=1.25),
    "chalk":    _t("黑板粉笔", "鸿雷板书简体", (30, 58, 48), (24, 46, 40), ["#FFFFFF", "#FFF3A6", "#FFC2D4"],
                   (176, 200, 188, 210), (130, 160, 146, 230), (255, 243, 166), (190, 150, 100, 200), radius=6, scale=1.12),
    "pixel":    _t("像素电玩", "锐字太空历险像素简-闪", (8, 14, 10), (12, 26, 18), ["#39FF88", "#B6FF3B", "#FFE93B"],
                   (90, 150, 110, 240), (64, 112, 82, 250), (130, 255, 190), (57, 255, 136, 130), radius=2),
    "candy":    _t("泡泡糖", "有爱魔兽圆体 CN", (92, 62, 150), (190, 92, 160), ["#FFF27A", "#FFFFFF", "#8DF3FF"],
                   (228, 200, 240, 220), (208, 172, 224, 230), (255, 242, 170), (255, 255, 255, 110),
                   radius=32, outline=(86, 40, 128, 230), heavy=True),
    "cream":    _t("奶油焦糖", "Oz焦糖下午茶", (255, 247, 232), (252, 230, 204), ["#A8551E", "#D9772B", "#C2415A"],
                   (176, 142, 112, 255), (196, 168, 140, 255), (160, 88, 50), (214, 160, 110, 140),
                   radius=28, outline=(255, 252, 244, 235), heavy=True, scale=1.12),
    "ink":      _t("宣纸水墨", "庞门正道真贵楷体", (246, 242, 230), (232, 225, 208), ["#1E1E1E", "#3A3A3A", "#B3261E"],
                   (140, 134, 122, 255), (168, 160, 146, 255), (150, 50, 40), (120, 110, 90, 120),
                   radius=4, outline=(250, 247, 238, 235), scale=1.12),
    "glacier":  _t("冰川白", "阿里巴巴普惠体", (240, 248, 255), (214, 232, 248), ["#0B6FD6", "#1496D8", "#5A5FE0"],
                   (126, 150, 176, 255), (156, 178, 200, 255), (30, 100, 170), (120, 170, 220, 130),
                   outline=(250, 253, 255, 235), heavy=True),
    "graphite": _t("高级灰", "Noto Serif SC", (44, 45, 49), (62, 63, 68), ["#FFFFFF", "#E6DED0", "#CDBb9C".upper()],
                   (160, 160, 165, 230), (122, 122, 128, 240), (222, 208, 182), (255, 255, 255, 40),
                   radius=12, heavy=True),
})
FALLBACK_FONT = "Microsoft YaHei UI"

def resolve_fonts():  # 没装的字体退回雅黑（需在 QApplication 创建后调用）
    for t in THEMES.values():
        if not QFontDatabase.hasFamily(t["font"]): t["font"] = FALLBACK_FONT

DEFAULT_CFG = dict(theme="aurora", size=34, offset=0.0, trans=True, locked=False, x=None, y=None,
                   over={}, width=640, radius=20, show_next=True, shadow=False, bold=True, only=False,
                   dock="float", auto_dock=True, player="auto", auto_color=True,
                   follow_app=True, pause_hide=True, pause_secs=5, auto_update=True, rev=2, song_offsets={})

def load_cfg():
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            c = json.load(f)
        if c.get("rev", 1) < 2:  # 默认长度由 960 改为 640：没有自己改过的一起更新，保持中心不动
            if c.get("width", 960) == 960:
                c["width"] = DEFAULT_CFG["width"]; k = "y" if c.get("dock") in ("left", "right") else "x"
                if c.get(k) is not None: c[k] += (960 - c["width"]) // 2
            c["rev"] = 2
        return {**DEFAULT_CFG, **c}
    except Exception:
        return dict(DEFAULT_CFG)

def save_cfg(cfg):
    os.makedirs(os.path.dirname(CFG_PATH), exist_ok=True)
    with open(CFG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=1)

# ---------------- 播放状态（后台线程轮询） ----------------
NEVER = dt.datetime(1601, 1, 1, tzinfo=dt.timezone.utc)  # 系统用它表示「从未上报进度」

def norm(s): return re.sub(r"[\W_]+", "", (s or "").lower())

class Player:
    GRACE, STOP_GRACE = 1.5, 5.0  # 会话消失 / 仅停止 多久后清空（QQ 音乐切歌时会停止约 2 秒）

    def __init__(self, start=True):
        self.title = self.artist = ""
        self.anchor = (0.0, time.time(), False)  # (进度, 本地时刻, 是否播放[, 显示落后量])，整体替换保证线程安全
        self.timeline = None; self.lost_at = None
        self.session = None; self.loop = None; self.hwnd = None; self.album = ""; self.length = 0.0  # 歌曲时长，未知为 0
        self.want = "auto"; self.source = None        # 指定的 / 当前跟随的播放器
        self.local = False; self.loop_len = 0.0       # 是否自己计时；歌曲时长（用于单曲循环归零）
        self.song_id = None; self.ne_log = None; self.titles = None
        if start:
            threading.Thread(target=lambda: asyncio.run(self._loop()), daemon=True).start()

    @property
    def playing(self): return self.anchor[2]

    @property
    def name(self): return players.PLAYERS[self.source][0] if self.source else ""

    async def _loop(self):
        self.loop = asyncio.get_running_loop()
        self.ne_log, self.titles = players.NeteaseLog(), players.TitleWatcher()
        mgr = None
        while True:
            try:
                if mgr is None: mgr = await SMTC.request_async()
                await self._poll(mgr)
            except Exception as e:
                print("player:", e)
                mgr = None; self.lost()
            await asyncio.sleep(0.3)

    async def _poll(self, mgr):
        found, status = {}, {}
        for x in mgr.get_sessions():
            k = players.identify(x.source_app_user_model_id)
            if not k: continue
            st = int(x.get_playback_info().playback_status)
            if k not in found or st == 4: found[k], status[k] = x, st
        try: titled = {k: v for k, v in self.titles.poll().items() if k not in found}
        except Exception as e: print("title:", e); titled = {}
        log = self.ne_log
        if "netease" in found or "netease" in titled:
            log.poll()
            if log.pid and not players.proc_name(int(log.pid)).startswith("cloudmusic"): log.reset()  # 异常退出留下的旧状态
        if "netease" in titled and log.song: titled["netease"] = (*titled["netease"][:3], log.playing)
        cands = {k: st == 4 for k, st in status.items()} | {k: v[3] for k, v in titled.items()}
        key = players.choose(cands, self.source, self.want)
        if key is None: return self.lost()
        if key != self.source: self.source, self.timeline, self.song_id, self.lost_at = key, None, None, None; self.anchor = (*self.anchor[:3], 0.0)
        if key in titled:  # 没有系统媒体会话：窗口标题 + 自己计时
            self.session = None; self.hwnd, title, artist, playing = titled[key]
            if key == "netease" and log.song and (not log.name or norm(log.name) == norm(title)):
                return self.exact(title, artist, playing, log.now(), log.song, log.duration)
            return self.sync(title, artist, playing, 0.0, NEVER, 0.0)
        x = found[key]
        if status[key] in (0, 3): return self.lost(self.STOP_GRACE if status[key] == 3 else self.GRACE)
        p = await x.try_get_media_properties_async(); t = x.get_timeline_properties()
        if not p.title: return self.lost()
        self.session, self.hwnd = x, None; playing = status[key] == 4
        if key == "netease":
            # 日志里的歌和系统上报的是同一首才采用
            if log.song and (not log.name or norm(log.name) == norm(p.title)):
                return self.exact(p.title, p.artist, playing and log.playing, log.now(), log.song, log.duration)
        self.album = p.album_title or "" if hasattr(p, "album_title") else ""
        self.sync(p.title, p.artist, playing, t.position.total_seconds(), t.last_updated_time,
                  t.end_time.total_seconds())

    def exact(self, title, artist, playing, pos, song_id, length=0.0):
        self.lost_at = None; self.timeline = None; self.local = False
        self.put(pos, playing, (title, artist) == (self.title, self.artist)); self.length = length
        self.song_id = song_id; self.title, self.artist = title, artist

    SMALL = 2.5  # 小于这个秒数的偏差算校准，平滑处理；更大的算拖动进度

    def put(self, pos, playing, smooth=True):
        """采用新进度。小偏差不跳：暂停时画面停在原处，播放时略微加快，一两秒内追上。
        例如 QQ 音乐按下暂停后会淡出约一秒，之后才上报最终进度。"""
        lag = pos - self.now()
        self.anchor = (pos, time.time(), playing, lag if smooth and abs(lag) < self.SMALL else 0.0)

    def shift(self, d):
        """自己计时的播放器：只校准当前这首，换歌后自动恢复。"""
        pos, stamp, playing = self.anchor[:3]
        self.anchor = (max(0.0 if not playing else stamp - time.time(), pos + d), stamp, playing)

    def restart(self): self.anchor = (0.0, time.time(), self.playing)

    def lost(self, grace=GRACE):
        now = time.time()
        self.put(self.raw(), False)  # 先冻结进度
        if self.lost_at is None: self.lost_at = now
        if now - self.lost_at >= grace:
            self.title = self.artist = ""; self.session = self.hwnd = self.source = self.song_id = None
            self.timeline = None; self.local = False
            self.anchor = (0.0, now, False)

    def sync(self, title, artist, playing, pos, updated, end):
        """只有播放器上报了新进度才采用它，否则本地计时：暂停时冻结，恢复时接着走。"""
        self.lost_at = None; self.song_id = None
        cur = self.raw()
        age = (dt.datetime.now(dt.timezone.utc) - updated).total_seconds()
        if updated.year < 2000 or age < 0: age = 0.0
        new_song = (title, artist) != (self.title, self.artist)
        self.local = updated.year < 2000 and pos == 0 and end == 0  # 播放器不上报进度
        if new_song: self.loop_len = self.length = 0.0
        if self.local:
            if new_song: cur = 0.0
            elif playing and self.loop_len > 10 and cur > self.loop_len + 1: cur -= self.loop_len  # 单曲循环
        elif (pos, updated) != self.timeline:
            cur = pos + (age if playing else 0)
            if end > 0: cur = min(cur, end)
            if not new_song or pos < 3 or not self.title: self.length = end
            if new_song and self.title and self.timeline and pos > 3: cur = 0.0  # 刚切歌时上报的还是上一首的进度
        elif new_song and not (pos < 3 and age < 3):
            cur = 0.0  # 歌名先变、进度还没上报
        self.timeline = (pos, updated)
        self.put(cur, playing, not new_song)
        self.title, self.artist = title, artist

    def raw(self):
        """播放器的真实进度。"""
        pos, stamp, playing = self.anchor[:3]
        return pos + (time.time() - stamp if playing else 0)

    def now(self):
        """用来显示的进度：真实进度减去还没追上的部分。"""
        pos, stamp, playing, *rest = self.anchor; lag = rest[0] if rest else 0.0
        if not playing: return pos - lag
        t = time.time() - stamp
        return pos + t - lag * max(0.0, 1 - t / max(0.6, abs(lag) * 1.5))

    def control(self, what):
        s = self.session
        if not (s and self.loop): return
        fn = {"prev": s.try_skip_previous_async, "toggle": s.try_toggle_play_pause_async,
              "next": s.try_skip_next_async}[what]
        async def run(): await fn()
        asyncio.run_coroutine_threadsafe(run(), self.loop)

# ---------------- Win32 鼠标穿透（不重建窗口、不闪） ----------------
GWL_EXSTYLE, WS_EX_TRANSPARENT, WS_EX_LAYERED = -20, 0x20, 0x80000
u32 = ctypes.windll.user32
u32.GetWindowLongPtrW.restype = ctypes.c_ssize_t
u32.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
u32.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]

def set_click_through(hwnd, on):
    st = u32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    new = (st | WS_EX_TRANSPARENT | WS_EX_LAYERED) if on else (st & ~WS_EX_TRANSPARENT)
    if new != st:
        u32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, new)

u32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
u32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_int] * 4 + [ctypes.c_uint]

def force_topmost(hwnd):
    # HWND_TOPMOST；NOSIZE | NOMOVE | NOACTIVATE | NOOWNERZORDER：只提层级，不抢焦点
    u32.SetWindowPos(hwnd, ctypes.c_void_p(-1), 0, 0, 0, 0, 0x1 | 0x2 | 0x10 | 0x200)

# ---------------- 悬浮窗 ----------------
class Ghost(QWidget):
    """停靠切换时的过场层：鼠标穿透，只负责画形变，真正的窗口已经在目标位置。"""
    def __init__(self, owner):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                         | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground); self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.o = owner

    def sync(self):
        """覆盖起点和终点；只在不够大时才调整，避免每帧移动窗口造成抖动。"""
        o = self.o
        scr = QApplication.screenAt(o.geometry().center()) or o.screen()
        need = o.morph["start"].united(o.geometry()).adjusted(-30, -30, 30, 30).intersected(scr.geometry())
        if not self.geometry().contains(need) or not scr.geometry().contains(self.geometry()):
            self.setGeometry(need.adjusted(-80, -80, 80, 80).intersected(scr.geometry()))

    def paintEvent(self, _):
        o = self.o
        if not o.morph: return
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        k, rect = o.morph_state(); m = o.morph
        rect = rect.translated(-self.x(), -self.y()); c = rect.center()
        z = o.press_scale(); p.translate(c); p.scale(z, z); p.translate(-c)
        if not o.cfg["only"]:
            e = min(1.0, k * 1.2)
            ext = {d: (1 - e) * (d == m["from"]) + e * (d == o.dock) for d in ("left", "top", "right", "bottom")}
            o.draw_card(p, rect.adjusted(8, 8, -8, -8), ext)
        out, inn = max(0.0, 1 - k / 0.45), max(0.0, min(1.0, (k - 0.3) / 0.55))
        if out > 0:  # 旧排版淡出并略微缩小
            p.save(); p.setOpacity(out); p.translate(c); q = 0.9 + 0.1 * out; p.scale(q, q)
            sz = m["old"].deviceIndependentSize(); p.drawPixmap(QPointF(-sz.width() / 2, -sz.height() / 2), m["old"])
            p.restore()
        if inn > 0:  # 新排版淡入
            p.save(); p.setOpacity(inn); p.translate(c); q = 0.9 + 0.1 * inn; p.scale(q, q)
            p.translate(-o.width() / 2, -o.height() / 2); o.paint_content(p, card=False); p.restore()


class LyricWindow(QWidget):
    MORPH = 0.36  # 停靠切换动画时长（秒）
    NOTICE = 5    # 暂停隐藏前倒数几秒
    TURN = 0.45   # 歌词换成提示的过渡时长，过渡完才开始倒数
    BAR = 34

    def __init__(self, player, cfg):
        super().__init__()
        self.player, self.cfg = player, cfg; player.want = cfg["player"]
        resolve_fonts()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.lines, self.key, self.idx, self.song_id = None, None, -1, None
        self.anim_start = 0.0; self.hover = False; self.drag = None; self.peek = False
        self.btn_hover = None; self.buttons = {}
        self.flash_until = 0.0; self.morph = None; self.ghost = Ghost(self); self.press = (1.0, 1.0, 0.0); self.grab_off = 0
        self.backdrop = None; self.probe = None       # 歌词背后的 (颜色, 是否杂乱, 是否用浅色字) / 待采样区域
        self.lk = self.lk_from = self.lk_to = None; self.lk_key = None; self.lk_at = 0.0
        threading.Thread(target=self.watch_backdrop, daemon=True).start()
        self.updater = None; self.from_player = None; self.notice = 0; self.notice_mix = 0.0; self.digit = (0, 0, 0.0); self.paged = {}
        self.fade, self.fade_at, self.busy_at = 1.0, time.time(), time.time()  # 暂停后渐隐
        self.prep_key, self.jobs, self.unders = None, deque(), {}
        self.text_rects = []; self.hover_until = 0.0; self.through = None
        self.ease = QEasingCurve(QEasingCurve.OutCubic); self.slide = QEasingCurve(QEasingCurve.InOutCubic)
        self.relayout()
        g = QApplication.primaryScreen().availableGeometry()
        x = cfg["x"] if cfg["x"] is not None else g.center().x() - self.width() // 2
        y = cfg["y"] if cfg["y"] is not None else g.bottom() - self.height() - 40
        if QApplication.screenAt(QPoint(x, y) + self.rect().center()) is None:  # 显示器已拔掉
            x, y = g.center().x() - self.width() // 2, g.bottom() - self.height() - 40
        self.move(x, y); self.relayout(); self.snap()
        t = QTimer(self); t.setTimerType(Qt.PreciseTimer); t.timeout.connect(self.tick); t.start(16)
        t2 = QTimer(self); t2.timeout.connect(self.guard); t2.start(250)

    @property
    def theme(self):
        d = dict(THEMES.get(self.cfg["theme"], THEMES["aurora"]))
        for k, v in self.cfg["over"].items():
            d[k] = tuple(v) if isinstance(v, list) and k != "sung" else v
        if "font" in self.cfg["over"]: d["heavy"], d["scale"] = True, 1.0  # 自选字体不套用主题的字重/缩放
        if "bg" in self.cfg["over"]: d["bg2"] = None  # 自选背景色时用纯色
        return d

    # ---- 暂停后渐隐 ----
    def step_fade(self):
        t = time.time(); dt_, self.fade_at = min(0.1, max(0.0, t - self.fade_at)), t
        if self.player.playing or self.hover or self.drag is not None or self.morph or t < self.flash_until: self.busy_at = t
        idle = t - self.busy_at - self.cfg["pause_secs"]; on = self.cfg["pause_hide"] and idle > 0
        idle -= self.TURN
        n = min(self.NOTICE, max(1, math.ceil(self.NOTICE - idle))) if on and self.player.title else 0  # 隐藏前的倒计时提示
        if n and n != self.notice: self.digit = (self.notice or n, n, t)
        self.notice = n
        if not n and self.fade < 0.05: self.notice_mix = 0.0  # 已经隐去，恢复时直接显示歌词
        else: self.notice_mix = max(0.0, min(1.0, self.notice_mix + (dt_ if n else -dt_) / self.TURN))
        hide = on and (idle > self.NOTICE or not self.player.title)
        self.fade = max(0.0, self.fade - dt_ / 0.9) if hide else min(1.0, self.fade + dt_ / 0.45)

    def reveal(self):
        """手动恢复：重新显示，暂停计时也重新开始。"""
        self.poke(); self.show()

    def poke(self): self.busy_at = time.time()  # 用户在操作：显示出来，重新计时

    # ---- 过场动画 ----
    def morph_state(self):
        """返回 (线性进度, 当前外框)。终点取实时窗口位置，所以拖动中也会跟手。"""
        m = self.morph; k = min(1.0, (time.time() - m["t0"]) / self.MORPH)
        curve = QEasingCurve(QEasingCurve.OutBack); curve.setOvershoot(0.8); e = curve.valueForProgress(k)
        a, b = QRectF(m["start"]), QRectF(self.geometry())
        mix = lambda u, v: u + (v - u) * e
        w, h = mix(a.width(), b.width()), mix(a.height(), b.height())
        cx, cy = mix(a.center().x(), b.center().x()), mix(a.center().y(), b.center().y())
        return k, QRectF(cx - w / 2, cy - h / 2, w, h)

    def begin_morph(self):
        """在改变 dock 之前调用：记下当前外框和旧排版。"""
        if not self.isVisible(): return
        start = self.morph_state()[1].toRect() if self.morph else self.geometry()
        d = self.devicePixelRatioF()
        old = QPixmap(round(self.width() * d), round(self.height() * d)); old.setDevicePixelRatio(d)
        old.fill(Qt.transparent); p = QPainter(old); self.paint_content(p, card=False); p.end()
        self.morph = {"t0": time.time(), "start": start, "old": old, "from": self.dock}

    def run_morph(self):
        """目标位置就绪后调用：由过场层接管画面。"""
        if not self.morph: return
        self.ghost.sync(); self.ghost.show(); self.ghost.repaint(); self.repaint()

    def step_morph(self):
        if not self.morph: return
        if not self.isVisible() or time.time() - self.morph["t0"] >= self.MORPH:
            self.morph = None; self.repaint(); self.ghost.hide()  # 先画好本体再撤过场层，避免闪一下
        else:
            self.ghost.sync(); self.ghost.update()

    def press_scale(self):
        """按住时轻微缩小，松手回弹。"""
        a, b, t0 = self.press; k = min(1.0, (time.time() - t0) / (0.12 if b < a else 0.32))
        return a + (b - a) * QEasingCurve(QEasingCurve.OutCubic if b < a else QEasingCurve.OutBack).valueForProgress(k)

    def set_press(self, to): self.press = (self.press_scale(), to, time.time())

    # ---- 停靠：float 悬浮 / top / bottom 横排 / left / right 竖排 ----
    @property
    def dock(self): return self.cfg["dock"]
    @property
    def vertical(self): return self.dock in ("left", "right")

    def geom(self, pt=None):
        scr = QApplication.screenAt(pt or self.geometry().center()) or self.screen()
        return scr.availableGeometry()

    # ---- 自动变色 ----
    def aim(self):
        """算出要采样的屏幕区域：文字周围一圈，扣掉文字本身。画面在动时不采。"""
        self.probe = None
        if not self.cfg["auto_color"] or not self.text_rects or self.morph or self.drag is not None: return
        if time.time() - self.anim_start < 0.6 or time.time() < self.flash_until: return
        if not self.cfg["only"] and self.theme["alpha"] >= 0.85: return  # 卡片基本不透明，主题配色已经合适
        box = self.text_rects[0]
        for r in self.text_rects[1:]: box = box.united(r)
        box = box.adjusted(-36, -20, 36, 20)
        if not self.cfg["only"]: box = box.intersected(QRectF(self.rect()).adjusted(14, 14, -14, -14))
        wr = wintypes.RECT(); u32.GetWindowRect(ctypes.c_void_p(int(self.winId())), ctypes.byref(wr))
        d = self.devicePixelRatioF()
        self.probe = (round(wr.left + box.x() * d), round(wr.top + box.y() * d), round(box.width() * d), round(box.height() * d),
                      [((r.x() - box.x()) * d, (r.y() - box.y()) * d, r.width() * d, r.height() * d) for r in self.text_rects])

    def watch_backdrop(self):
        tick = threading.Event()
        while not tick.wait(0.35):
            p, self.probe = self.probe, None
            if not p or p[2] < 8 or p[3] < 8: continue
            try: px = adapt.sample(*p)
            except OSError: continue
            if not px or len(px) < 40: continue
            old = self.backdrop; new = adapt.analyse(px, old)
            if old is None or old[1:] != new[1:] or max(abs(a - b) for a, b in zip(old[0], new[0])) > 10:
                self.backdrop = new

    def look(self):
        """当前实际使用的配色：主题经背景调整，变化时渐变过渡。"""
        base = self.theme; on = self.cfg["auto_color"] and self.backdrop and (self.cfg["only"] or base["alpha"] < 0.85)
        key = (repr(base), self.backdrop if on else None)
        if key != self.lk_key:
            self.lk_from, self.lk_key, self.lk_at = self.lk, key, time.time()
            self.lk_to = adapt.adapt(base, *self.backdrop) if on else base
        self.lk = self.lk_to if self.lk_from is None else adapt.mix(self.lk_from, self.lk_to, min(1.0, (time.time() - self.lk_at) / 0.45))
        return self.lk

    def relayout(self, pt=None):
        s, g = self.cfg["size"], self.geom(pt)
        cross = int(self.BAR + s * 1.5 + (s * 0.55 + 10) + s * 0.7 + 34)
        if self.vertical: self.resize(cross, min(self.cfg["width"], g.height()))
        else: self.resize(min(self.cfg["width"], g.width()), cross)

    def snap(self, center=None, g=None):
        """贴紧所停靠的边；沿边方向自由滑动，两头可以伸出屏幕，只保证中心留在屏幕内。"""
        if self.dock == "float": return
        g, c = g or self.geom(), center or self.geometry().center()
        x = max(g.left() + 30, min(c.x(), g.right() - 30)) - (self.width() - 1) // 2
        y = max(g.top() + 30, min(c.y(), g.bottom() - 30)) - (self.height() - 1) // 2
        if self.dock == "left": x = g.left()
        elif self.dock == "right": x = g.right() + 1 - self.width()
        elif self.dock == "top": y = g.top()
        else: y = g.bottom() + 1 - self.height()
        if QPoint(x, y) != self.pos(): self.move(x, y)

    def edge_for(self, cur, virt, g):
        """按鼠标和（假想的）横向窗口离四边的距离选边；已停靠的边更难脱离，避免来回抖。"""
        W, H = virt.width(), virt.height()
        score = {  # 下边不自动吸附，只能在设置里手动选
            "left": min((cur.x() - g.left()) / 90, (virt.left() - g.left() + W * 0.5) / (W * 0.2)),
            "right": min((g.right() - cur.x()) / 90, (g.right() - virt.right() + W * 0.5) / (W * 0.2)),
            "top": min((cur.y() - g.top()) / 60, (virt.top() - g.top()) / 20),
        }
        if self.dock in score and score[self.dock] / 1.6 <= 1:
            # 还在当前边附近就一直沿边滑；只有鼠标顶到另一条边才换边，角落里保持不变
            near = {"left": cur.x() - g.left(), "right": g.right() - cur.x(), "top": cur.y() - g.top()}
            hit = [d for d, v in near.items() if v <= 12]
            return hit[0] if hit and self.dock not in hit else self.dock
        e = min(score, key=score.get)
        return e if score[e] <= 1 else "float"

    def drag_to(self, cur):
        g = self.geom(cur); s = self.cfg
        cross = min(self.width(), self.height()); W = min(s["width"], g.width())
        fx, fy = self.drag
        virt = QRect(int(cur.x() - fx * W), int(cur.y() - fy * cross), W, cross)
        new = self.edge_for(cur, virt, g) if s["auto_dock"] else self.dock
        switched = new != self.dock
        if switched: self.begin_morph(); s["dock"] = new
        self.relayout(cur)
        if self.dock == "float": self.move(virt.topLeft())
        elif self.vertical:
            if switched: self.grab_off = 0
            self.snap(QPoint(cur.x(), cur.y() - self.grab_off), g)
        else: self.snap(virt.center(), g)
        if switched: self.run_morph()

    def set_dock(self, d):
        if d == self.dock: return
        g, c = self.geom(), self.geometry().center()
        self.poke(); self.begin_morph(); self.cfg["dock"] = d; self.relayout(c)
        if d == "float":
            self.move(g.center() - self.rect().center())
        else:
            self.snap(c if d in ("left", "right") else QPoint(g.center().x(), c.y()), g)
        self.run_morph()
        self.save_pos()

    def set_width(self, v):
        c, g = self.geometry().center(), self.geom()
        self.cfg["width"] = v; self.relayout(c)
        if self.dock == "float": self.move(c.x() - (self.width() - 1) // 2, self.y())
        else: self.snap(c, g)
        self.save_pos()

    def locate(self):
        """找回歌词：显示出来、恢复悬浮，放到设置窗口下方（没开设置窗口则放到鼠标所在屏幕）。"""
        sw = settings_win if settings_win and settings_win.isVisible() and not settings_win.isMinimized() else None
        self.drag = None
        at = sw.frameGeometry().center() if sw else QCursor.pos()
        g = (QApplication.screenAt(at) or QApplication.primaryScreen()).availableGeometry()
        self.begin_morph(); self.cfg["dock"] = "float"; self.relayout(g.center())
        w, h, gap = self.width(), self.height(), 10
        if sw:
            f = sw.frameGeometry(); lack = f.bottom() + 1 + gap + h - (g.bottom() + 1)
            if lack > 0 and not sw.isMaximized():  # 下方放不下，设置窗口往上让
                up = min(lack, max(0, f.top() - g.top())); sw.move(sw.x(), sw.y() - up)
                if lack > up:  # 窗口被拉得太高，再缩短一些
                    sw.resize(sw.width(), max(sw.minimumHeight(), sw.height() - (lack - up)))
                f = sw.frameGeometry()
            x, y = f.center().x() - (w - 1) // 2, f.bottom() + 1 + gap
        else:
            x, y = g.center().x() - (w - 1) // 2, g.bottom() + 1 - h - 60
        x = max(g.left(), min(x, g.right() + 1 - w)); y = max(g.top(), min(y, g.bottom() + 1 - h))
        self.move(x, y); self.flash_until = time.time() + 2.4; self.fade = 1.0
        self.show(); self.run_morph(); force_topmost(int(self.winId())); self.save_pos()
        if settings_win: settings_win.load()

    def save_pos(self):
        self.cfg["x"], self.cfg["y"] = self.x(), self.y(); save_cfg(self.cfg)

    def guard(self):
        """定时抢回最顶层；停靠时跟随分辨率/任务栏变化。自己的菜单弹出时不抢，免得盖住菜单。"""
        if not self.isVisible(): return
        self.aim()
        if self.drag is None and QApplication.screenAt(self.geometry().center()) is None:
            self.locate()  # 中心不在任何屏幕上（拔掉显示器、改分辨率等）
        if self.drag is None and self.dock != "float":
            c = self.geometry().center(); self.relayout(c); self.snap(c)
        if QApplication.activePopupWidget() is None:
            force_topmost(int(self.winId()))

    def showEvent(self, e):
        self.through = None; self.update_hit()

    # ---- 每帧 ----
    def tick(self):
        key = (self.player.title, self.player.artist)
        if self.player.source != self.from_player: self.from_player, self.key = self.player.source, None  # 换了播放器，重新取词
        if not key[0]:  # 播放器已关闭：清空歌词
            self.key, self.lines, self.idx = None, None, -1
        elif key != self.key:
            self.key, self.lines, self.idx, self.song_id = key, "loading", -1, self.player.song_id
            threading.Thread(target=self._load, args=(key, self.song_id), daemon=True).start()
        elif self.player.song_id and self.player.song_id != self.song_id:  # 歌曲 ID 比歌名晚到：静默换成准确的歌词
            self.song_id = self.player.song_id
            threading.Thread(target=self._load, args=(key, self.song_id), daemon=True).start()
        if isinstance(self.lines, list):
            now = self.now()
            i = -1
            for k, l in enumerate(self.lines):
                if l["t"] <= now: i = k
                else: break
            if i != self.idx:
                self.idx, self.anim_start = i, time.time()
        was = self.fade; self.step_fade()
        self.update_hit(); self.step_morph(); self.prepare()
        if self.fade > 0 or was > 0: self.update()  # 完全隐去后不再重画

    def update_hit(self):
        """只有歌词文字和已显示的按钮接收鼠标，其余位置一律穿透到下层窗口。"""
        if self.drag is not None: return
        if self.through is not None and u32.GetAsyncKeyState(1) & 0x8000: return  # 按键途中不切换
        lp, t = QPointF(self.mapFromGlobal(QCursor.pos())), time.time()
        if self.cfg["locked"]:  # 锁定时只有锁按钮的位置可点，用来解锁
            self.peek = not self.cfg["only"] and self.lock_rect().adjusted(-8, -8, 8, 8).contains(lp)
            self.hover = active = self.peek
        else:
            self.peek = False
            on_btn = t < self.hover_until and any(r.contains(lp) for r in self.buttons.values())
            active = on_btn or any(r.contains(lp) for r in self.text_rects)
            if active: self.hover_until = t + 1.5  # 留时间从歌词移到按钮
            self.hover = t < self.hover_until
            if not on_btn: self.btn_hover = None
        if self.through != (not active):
            self.through = not active
            set_click_through(int(self.winId()), self.through)

    def button_rects(self):
        """顶栏按钮位置：工具栏总在远离屏幕边的一侧。"""
        r = QRectF(self.rect()).adjusted(8, 8, -8, -8); out = {}
        # 没有系统媒体会话时无法遥控播放器，不显示播放按钮
        mid = ("prev", "toggle", "next") if self.player.session or not self.player.title else ()
        tail = ("theme", "settings", "lock", "close")
        if self.vertical:
            x = r.right() - 34 if self.dock == "left" else r.left() + 6
            for i, k in enumerate(mid): out[k] = QRectF(x, r.center().y() + (i - 1) * 40 - 12, 28, 24)
            for i, k in enumerate(tail): out[k] = QRectF(x, r.bottom() - 18 - (4 - i) * 34, 28, 24)
        else:
            y = r.bottom() - 30 if self.dock == "top" else r.top() + 6
            for i, k in enumerate(mid): out[k] = QRectF(r.center().x() + (i - 1) * 40 - 14, y, 28, 24)
            for i, k in enumerate(tail): out[k] = QRectF(r.right() - 18 - (4 - i) * 34, y, 28, 24)
        return out

    def lock_rect(self): return self.button_rects()["lock"]

    def cross(self, c):
        """歌词层叠方向上的偏移 c → 窗口坐标（横排为 y，竖排为 x）。"""
        if self.dock == "left": return 8 + c
        if self.dock == "right": return self.width() - 8 - c
        if self.dock == "top": return 8 + c
        return 8 + self.BAR + c

    def now(self):
        return self.player.now() + self.cfg["offset"] + self.song_off() + 0.1

    def _load(self, key, song_id):
        pl = self.player; hold = threading.Event()
        for _ in range(12):  # 换歌后时长会晚一点上报，等它来了才能选对版本
            if pl.length or pl.local or not pl.playing: break
            hold.wait(0.1)
        res = fetch_lyrics(*key, song_id, pl.source, pl.album, pl.length)  # 听谁的就先用谁的歌词
        if key == self.key and song_id == self.song_id:
            self.lines = res or "none"; self.player.loop_len = getattr(res, "duration", 0.0)

    def line(self, i):
        if isinstance(self.lines, list) and 0 <= i < len(self.lines):
            return self.lines[i]
        return None

    # ---- 绘制 ----
    def paintEvent(self, _):
        if self.morph: return  # 过场期间由 Ghost 绘制
        if self.fade <= 0: self.text_rects = []; self.buttons = {}; return
        p = QPainter(self); p.setOpacity(self.fade); z = self.press_scale()
        if z != 1.0:
            c = QRectF(self.rect()).center(); p.translate(c); p.scale(z, z); p.translate(-c)
        self.paint_content(p)
        left = self.flash_until - time.time()
        if left > 0:  # 找回时的金色边框，闪两下后淡出
            a = min(1.0, left / 0.5) * (0.65 + 0.35 * math.cos((2.4 - left) * 2 * math.pi / 0.8))
            p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(221, 184, 113, int(255 * a)), 2.5))
            rad = self.cfg["radius"]; p.drawRoundedRect(QRectF(self.rect()).adjusted(8, 8, -8, -8), rad, rad)

    def bar_visible(self):
        return not self.cfg["only"] and self.hover and (not self.cfg["locked"] or self.peek)

    def draw_card(self, p, r, ext):
        """ext：各边向窗口外延伸的比例（0~1），停靠边延伸后圆角被裁掉，看起来贴着屏幕。"""
        th, rad, alpha = self.theme, self.cfg["radius"], self.theme["alpha"]
        if alpha == 0 and self.bar_visible(): alpha = 0.55
        if alpha > 0:
            n = rad + 14
            card = r.adjusted(-n * ext.get("left", 0), -n * ext.get("top", 0),
                              n * ext.get("right", 0), n * ext.get("bottom", 0))
            c = QColor(*th["bg"], int(255 * alpha))
            # 阴影
            for i, a in ((6, 18), (3, 26)):
                p.setPen(Qt.NoPen); p.setBrush(QColor(0, 0, 0, a))
                p.drawRoundedRect(card.adjusted(-i / 2, -i / 2 + 3, i / 2, i / 2 + 3), rad + 2, rad + 2)
            p.setPen(QPen(QColor(*th["border"]), 1)); p.setBrush(c)
            if th.get("bg2"):
                bgd = QLinearGradient(r.topLeft(), r.bottomRight()); bgd.setColorAt(0, c)
                bgd.setColorAt(1, QColor(*th["bg2"], int(255 * alpha))); p.setBrush(bgd)
            p.drawRoundedRect(card, rad, rad)

    def paint_content(self, p, card=True):
        p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.TextAntialiasing)
        th, s = self.look(), self.cfg["size"]
        r = QRectF(self.rect()).adjusted(8, 8, -8, -8)
        only = self.cfg["only"]
        self.text_rects = []
        show_bar = self.bar_visible()
        if card and not only: self.draw_card(p, r, {self.dock: 1})

        self.buttons = {}
        if show_bar:
            self.draw_bar(p, r)

        if only and not self.player.title and time.time() > self.flash_until: return  # 仅歌词模式下没有音乐就什么都不显示
        cy = s * 0.85  # 层叠方向偏移，由 cross() 换算成坐标
        title = f"{self.player.title} - {self.player.artist}" if self.player.title else "等待播放…"
        m = self.notice_mix; side = self.cross(1) - self.cross(0)  # 提示与歌词之间滑动并淡入淡出
        def layer(alpha, move, draw):
            if alpha <= 0.01: return
            p.save(); p.setOpacity(p.opacity() * alpha); d = move * s * side
            p.translate(d, 0) if self.vertical else p.translate(0, d)
            draw(); p.restore()
        ease = lambda k: self.ease.valueForProgress(max(0.0, min(1.0, k)))
        out, inn = ease(m / 0.6), ease((m - 0.25) / 0.75)
        layer(1 - out, -0.7 * out, lambda: self.paint_lyric(p, th, s, cy, title))
        layer(inn, 0.7 * (1 - inn), lambda: self.paint_notice(p, th, s, cy))

    WIDE = {ord("0") + n: 0xFF10 + n for n in range(10)}

    def paint_notice(self, p, th, s, cy):
        old, new, at = self.digit; e = self.ease.valueForProgress(min(1.0, (time.time() - at) / 0.35)) if old != new else 1.0
        tpl = "检测到音乐暂停，将在 {} 秒后隐藏桌面歌词"
        if self.vertical:  # 竖排时倒计时数字正立：全角数字不随英文旋转
            tpl = tpl.replace(" ", ""); old, new = (str(v).translate(self.WIDE) for v in (old, new))
        i = tpl.index("{"); text = tpl.format(new); k = i + len(str(new))
        # 只有数字翻动，其余文字不动
        self.draw_line(p, text, cy, s * 0.72, 1, None, solid=True,
                       parts=[(0, i, 1, 0), (k, len(text), 1, 0), (i, k, e, (1 - e) * s * 0.6)])
        if e < 1:
            was = tpl.format(old)
            self.draw_line(p, was, cy, s * 0.72, 1, None, solid=True, parts=[(i, i + len(str(old)), 1 - e, -e * s * 0.6)])
        self.draw_line(p, "继续播放音乐后会重新显示", cy + s * 1.05, s * 0.5, 1, None, color=th["trans"] + (230,))

    def paint_lyric(self, p, th, s, cy, title):
        if not isinstance(self.lines, list):
            msg = {"loading": "正在寻找歌词…", "none": "未找到歌词"}.get(self.lines, "")
            self.draw_line(p, title, cy, s * 0.85, 1, None, solid=True)
            self.draw_line(p, msg, cy + s * 1.1, s * 0.5, 0.8, None, color=th["dim"])
            return

        k = min(1.0, (time.time() - self.anim_start) / 0.42)
        e = self.ease.valueForProgress(k)
        cur, nxt = self.line(self.idx), self.line(self.idx + 1)
        now = self.now()
        if cur is None:  # 前奏：显示歌名 + 第一句预告
            self.draw_line(p, title, cy, s * 0.85, 1, None, solid=True)
            if nxt: self.draw_line(p, nxt["text"], cy + s * 1.15, s * 0.6, 1, None, color=th["dim"], long="head")
            return
        shift = (1 - e) * s * 0.9
        prev = self.line(self.idx - 1)
        if prev and k < 1:
            self.draw_line(p, prev["text"], cy - s * 0.9 * e, s, 1 - e, 1.0, long="tail")
        self.draw_line(p, cur["text"], cy + shift, s, 0.3 + 0.7 * e,
                       self.progress(cur, now), words=cur["words"], now=now, long="scroll", span=cur)
        y2 = cy + s * 1.0 + shift * 0.6
        if self.cfg["trans"] and cur.get("trans"):
            self.draw_line(p, cur["trans"], y2, s * 0.5, e, None, color=th["trans"] + (230,), now=now, long="scroll", span=cur)
            y2 += s * 0.75
        if nxt and self.cfg["show_next"]:
            self.draw_line(p, nxt["text"], y2 + s * 0.12, s * 0.58, e, None, color=th["dim"], long="head")

    def progress(self, l, now):
        return max(0.0, min(1.0, (now - l["t"]) / max(0.3, l["end"] - l["t"])))

    def draw_bar(self, p, r):
        th = self.theme
        dark = sum(th["bg"]) < 384 or th["alpha"] == 0
        fg = QColor(255, 255, 255, 200) if dark else QColor(*th["trans"], 230)
        self.buttons = self.button_rects(); b0 = self.buttons.get("prev") or self.buttons["theme"]
        f = QFont(th["font"]); f.setPixelSize(13); p.setFont(f); p.setPen(fg)
        title = f"{self.player.title} - {self.player.artist}" if self.player.title else ""
        room = max(0, (b0.top() if self.vertical else b0.left()) - r.left() - 30)
        title = QFontMetricsF(f).elidedText(title, Qt.ElideRight, min(300, room))
        if self.vertical:
            path, _ = Kit.get(th["font"], QFont.Normal).shape(title, True); k = 13 / REF
            p.fillPath(QTransform(k, 0, 0, k, b0.center().x(), r.top() + 18).map(path), fg)
        else:
            p.drawText(QRectF(r.left() + 18, b0.top(), 300, 24), Qt.AlignVCenter | Qt.AlignLeft, title)
        icons = [("prev", "\uE892"), ("toggle", "\uE769" if self.player.playing else "\uE768"),
                 ("next", "\uE893")]
        right = [("theme", "\uE790"), ("settings", "\uE713"),
                 ("lock", "\uE72E" if self.cfg["locked"] else "\uE785"), ("close", "\uE8BB")]
        p.setFont(icon_font(14))
        for k, ch in icons + right:
            if k not in self.buttons: continue
            br = self.buttons[k]
            a = 46 if self.btn_hover == k else 24 if k == "toggle" else 0  # 播放键常驻圆底
            if a:
                p.setPen(Qt.NoPen); p.setBrush(QColor(fg.red(), fg.green(), fg.blue(), a))
                p.drawEllipse(br.center(), 13, 13)
            p.setPen(fg); p.drawText(br, Qt.AlignCenter, ch)

    def weight_for(self, size, th):
        if not (self.cfg["bold"] and th.get("heavy", True)): return QFont.Normal
        return QFont.Bold if size >= 24 else QFont.DemiBold

    def under(self, kit, text, sc, th):
        """文字下面的阴影和描边，画成图片缓存：描边很慢，不能每帧重算。返回 (偏移, 图片) 或 None。"""
        line = th.get("outline"); shade = th["alpha"] < 0.5 or self.cfg["shadow"] or self.cfg["only"]  # 透明背景时加阴影保证可读
        if not line and not shade: return None
        dark = th.get("light_text", sum(th["bg"]) < 384); d = self.devicePixelRatioF()  # 深色字用白色光晕
        key = (id(kit), text, self.vertical, round(sc, 4), d, line, shade, dark)
        if key not in self.unders:
            path = QTransform.fromScale(sc, sc).map(kit.shape(text, self.vertical)[0])
            pen = max(1.5, REF * sc * 0.11); b = path.boundingRect().adjusted(-pen - 2, -pen - 2, pen + 2, pen + 5)
            pm = QPixmap(math.ceil(b.width() * d), math.ceil(b.height() * d)); pm.setDevicePixelRatio(d); pm.fill(Qt.transparent)
            q = QPainter(pm); q.setRenderHint(QPainter.Antialiasing); q.translate(-b.topLeft()); sh = 0 if dark else 255
            if shade:
                for dy, sa in ((2.5, 90), (1.2, 120)): q.fillPath(path.translated(0, dy), QColor(sh, sh, sh, sa))
            if line: q.strokePath(path, QPen(QColor(*line), pen, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            q.end(); self.unders[key] = (b.topLeft(), pm)
            while len(self.unders) > 200: self.unders.pop(next(iter(self.unders)))
        return self.unders[key]

    def prepare(self):
        """提前生成后面要用的文字轮廓，一次只做一小步，切句时就不用临时算。"""
        th, s = self.theme, self.cfg["size"]; k = th.get("scale", 1.0); lines = self.lines
        key = (id(lines), th["font"], self.vertical, s, self.cfg["bold"], th.get("heavy", True))
        if key != self.prep_key:
            self.prep_key = key; big, mid, small = (Kit.get(th["font"], self.weight_for(s * z * k, th)) for z in (1, 0.58, 0.5))
            self.jobs = deque([(big, None), (mid, None)]); self.jobs_big = big
            if isinstance(lines, list):
                for l in lines:
                    self.jobs += [(big, l["text"]), (mid, l["text"])] + ([(small, l["trans"])] if l.get("trans") else [])
        if self.jobs and time.time() - self.anim_start > 0.5 and self.drag is None and not self.morph:
            kit, text = self.jobs[0]
            if text is None:
                if kit.rank_step(): return
            else:
                for i, j, *_ in self.split(kit, text, s * k / REF)[0] if kit is self.jobs_big else ():
                    kit.shape(text[i:j], self.vertical)
                kit.shape(text, self.vertical)
            self.jobs.popleft()
        elif self.lk and self.line(self.idx + 1) and time.time() - self.anim_start > 0.5:  # 下一句的描边也先画好
            text = self.line(self.idx + 1)["text"]; kit = Kit.get(th["font"], self.weight_for(s * k, th))
            for i, j, *_ in self.split(kit, text, s * k / REF)[0] or [(0, len(text))]: self.under(kit, text[i:j], s * k / REF, self.lk)

    def split(self, kit, text, sc):
        """太长的句子分屏。返回 (小段, 各屏, 一屏长度)，放得下时小段为空。长度单位为像素。"""
        total = self.height() if self.vertical else self.width()
        key = (id(kit), text, self.vertical, round(sc, 4), total)
        if key not in self.paged:
            unit = REF * sc; limit = total - max(80, unit * 2.4); ends = [e * sc for e in kit.shape(text, self.vertical)[1]]
            if ends[-1] <= limit + unit / 2: self.paged[key] = ((), (), limit)
            else:
                t = tokens(text, ends, limit); self.paged[key] = (t, pages(t, ends, limit, unit / 2, unit), limit)
            while len(self.paged) > 300: self.paged.pop(next(iter(self.paged)))
        return self.paged[key]

    def scroll(self, toks, pgs, ends, total, when, now, tail):
        """长句此刻的位置。返回 (整句起点坐标, [(起, 止, 透明度, 0)])。
        每个字按自己超出显示范围的多少整体淡出，所以不会出现被切掉一半的字。"""
        def view(q):
            a, b, _ = q; l, r = ends[toks[a][0]], ends[toks[b - 1][2]]; left = (total - (r - l)) / 2
            return left - l, left, left + r - l
        n, e = len(pgs) - 1, 1.0
        if not tail:
            times = [when(q[2]) for q in pgs]; n = max([i for i in range(1, len(pgs)) if now >= times[i]], default=0)
            room = times[n + 1] - times[n] if n + 1 < len(pgs) else 9
            if n: e = self.slide.valueForProgress(max(0.0, min(1.0, (now - times[n]) / max(0.12, min(0.6, room * 0.9)))))
        x, left, right = (u + (v - u) * e for u, v in zip(view(pgs[max(0, n - 1)]), view(pgs[n])))
        out = []
        for i, j, k in toks:
            p0, p1 = x + ends[i], x + ends[k]; over = max(left - p0, p1 - right, 0.0)
            a = 1 - over / max(1.0, min(p1 - p0, 30.0))
            if a > 0.01: out.append((i, j, 1.0 if a > 0.995 else a, 0))
        return x, out

    def draw_line(self, p, text, y, size, alpha, fill, words=None, now=0.0, color=None, solid=False,
                  long="fit", span=None, parts=None):
        """long：放不下时怎么办。fit 缩小，scroll 跟着进度滚动，head 只显示开头，tail 停在末尾。
        parts：[(起, 止, 透明度, 层叠方向偏移)]，分段绘制。"""
        if not text or alpha <= 0.01: return
        th = self.lk; size *= th.get("scale", 1.0); v = self.vertical
        kit = Kit.get(th["font"], self.weight_for(size, th)); sc = size / REF
        toks, pgs, limit = self.split(kit, text, sc) if long != "fit" else ((), (), 0)
        if toks and long == "head":
            return self.draw_line(p, text[:toks[pgs[0][1] - 1][2]].rstrip("，。、,. ") + "…", y, size / th.get("scale", 1.0), alpha, fill, color=color)
        ends = kit.shape(text, v)[1]; total = self.height() if v else self.width()
        if not toks and long == "fit": sc = min(sc, (total - 80) / max(1, ends[-1]))
        ends = [e * sc for e in ends]; w = ends[-1]; a0 = max(0.0, min(1.0, alpha))

        seq = []  # 逐字：[(开始, 时长, 起点长度, 终点长度)]
        if words:
            acc = 0
            for ws, wd, wt in words:
                if not acc: wt = wt.lstrip()  # 与整行文本的 strip 对齐
                b = min(len(text), acc + len(wt)); seq.append((ws, max(0.05, wd), ends[acc], ends[b])); acc = b
        def when(at):  # 唱到长度 at 的时刻
            for ws, wd, l, r in seq:
                if r >= at: return ws + wd * max(0.0, min(1.0, (at - l) / max(0.01, r - l)))
            return span["t"] + max(0.3, span["end"] - span["t"]) * at / max(1, w)

        x = (total - w) / 2  # 整句起点在文字方向上的坐标
        segs = parts or [(0, len(text), 1, 0)]
        if toks: x, segs = self.scroll(toks, pgs, ends, total, when, now, long == "tail")

        groups, rect = {}, QRectF()
        for i, j, a, dy in segs:  # 先画全部阴影和描边，再画字，避免后一个字的描边压住前一个字
            if a <= 0.01: continue
            pos, x0, sub = self.cross(y + dy), x + ends[i], text[i:j]
            at = (pos, x0) if v else (x0, pos + kit.fm.ascent() * sc / 2 - 2)
            path = QTransform(sc, 0, 0, sc, *at).map(kit.shape(sub, v)[0]); rect = rect.united(path.boundingRect())
            under = self.under(kit, sub, sc, th)
            if under:
                p.save(); p.setOpacity(p.opacity() * a0 * a); p.setRenderHint(QPainter.SmoothPixmapTransform)
                p.drawPixmap(QPointF(*at) + under[0], under[1]); p.restore()
            if a in groups: groups[a].addPath(path)
            else: groups[a] = path
        if not groups: return
        hit = rect.adjusted(-8, -6, 8, 6); self.text_rects.append(hit)
        p.fillRect(hit, QColor(0, 0, 0, 1))  # 笔画间的全透明像素收不到鼠标，垫一层看不见的底

        fx = None
        if fill is not None and not solid:
            fx = x + w * fill
            if seq:
                fx = x
                for ws, wd, l, r in seq:
                    if now < ws: break
                    fx = x + l + (r - l) * min(1.0, (now - ws) / wd)
        for a, path in groups.items(): self.fill_path(p, path, a0 * a, x, w, fx, solid, color or th["unsung"])

    def fill_path(self, p, path, a, x, w, fx, solid, base):
        v = self.vertical
        if solid: p.fillPath(path, self.sung_brush(x, w, a)); return
        p.fillPath(path, QColor(base[0], base[1], base[2], int((base[3] if len(base) > 3 else 255) * a)))
        if fx is None or fx <= x: return
        p.save()
        p.setClipRect(QRectF(0, 0, self.width(), fx) if v else QRectF(0, 0, fx, self.height()), Qt.IntersectClip)
        p.fillPath(path, self.sung_brush(x, w, a)); p.restore()
        soft = 14  # 柔边：用渐变透明度过渡
        p.save()
        p.setClipRect(QRectF(0, fx, self.width(), soft) if v else QRectF(fx, 0, soft, self.height()), Qt.IntersectClip)
        g = QLinearGradient(0, fx, 0, fx + soft) if v else QLinearGradient(fx, 0, fx + soft, 0)
        c = QColor(self.lk["sung"][-1]); c.setAlpha(int(160 * a)); g.setColorAt(0, c)
        c2 = QColor(c); c2.setAlpha(0); g.setColorAt(1, c2)
        p.fillPath(path, g); p.restore()

    def sung_brush(self, x, w, a):
        g = QLinearGradient(0, x, 0, x + max(1, w)) if self.vertical else QLinearGradient(x, 0, x + max(1, w), 0)
        stops = self.lk["sung"]
        for i, c in enumerate(stops):
            q = QColor(c); q.setAlpha(int(255 * a)); g.setColorAt(i / max(1, len(stops) - 1), q)
        return g

    # ---- 交互 ----
    def hit(self, pos):
        return next((k for k, r in self.buttons.items() if r.contains(QPointF(pos))), None)

    def leaveEvent(self, e): self.btn_hover = None

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton: return
        b = self.hit(e.position())
        if b:
            self.on_button(b)
        elif not self.cfg["locked"]:
            # 记录抓取点在窗口中的比例；竖排时按中心抓取，拖离后横窗居中于鼠标
            self.drag = (0.5, 0.5) if self.vertical else (e.position().x() / self.width(),
                                                          e.position().y() / self.height())
            self.grab_off = e.globalPosition().toPoint().y() - self.geometry().center().y()  # 竖排沿边拖动不跳
            self.set_press(0.965)

    def mouseMoveEvent(self, e):
        self.btn_hover = self.hit(e.position())
        if self.drag is not None:
            self.drag_to(e.globalPosition().toPoint())

    def mouseReleaseEvent(self, e):
        if self.drag is not None:
            self.drag = None; self.set_press(1.0)
            self.save_pos()
            if settings_win: settings_win.load()

    def wheelEvent(self, e):  # 滚轮调字号
        if self.cfg["locked"]: return
        self.set_size(self.cfg["size"] + (2 if e.angleDelta().y() > 0 else -2))

    def contextMenuEvent(self, e): menu.exec(e.globalPos())

    def on_button(self, b):
        if b in ("prev", "toggle", "next"): self.player.control(b)
        elif b == "lock": self.set_locked(not self.cfg["locked"])
        elif b == "close": self.hide()
        elif b == "settings": open_settings()
        elif b == "theme":
            keys = list(THEMES); self.set_theme(keys[(keys.index(self.cfg["theme"]) + 1) % len(keys)])

    def set_locked(self, on):
        self.cfg["locked"] = on; self.peek = False; self.hover_until = 0.0; save_cfg(self.cfg)
        self.through = None; self.update_hit()
        lock_act.setChecked(on)

    def set_only(self, on):
        self.poke(); self.cfg["only"] = on; save_cfg(self.cfg); only_act.setChecked(on)
        if settings_win: settings_win.load()

    def set_theme(self, k):
        self.poke(); self.cfg["theme"] = k; self.cfg["over"] = {}
        self.cfg["radius"] = THEMES[k].get("radius", 20); save_cfg(self.cfg)
        if settings_win: settings_win.load()
        for a in theme_group.actions(): a.setChecked(a.data() == k)

    def set_size(self, v):
        self.poke(); self.cfg["size"] = max(20, min(72, v)); save_cfg(self.cfg)
        bottom, c, g = self.y() + self.height(), self.geometry().center(), self.geom()
        self.relayout(c)
        if self.dock == "float": self.move(self.x(), bottom - self.height())
        else: self.snap(c, g)
        if settings_win: settings_win.load()

    def set_follow(self, on):
        self.cfg["follow_app"] = on; save_cfg(self.cfg); watch.autostart(on)
        if on: watch.spawn("watch.py", "--seen")  # 关闭时后台程序读到设置会自己退出

    def set_player(self, k):
        self.cfg["player"] = self.player.want = k; save_cfg(self.cfg)

    def song_key(self): return f"{norm(self.player.title)}|{norm(self.player.artist)}"

    def song_off(self): return self.cfg["song_offsets"].get(self.song_key(), 0.0)

    def nudge(self, d):
        """校准当前这首歌，不影响其他歌；d 为 None 时恢复。"""
        if not self.player.title: return
        self.poke()
        if self.player.local and d is not None:  # 自己计时的播放器每次误差都不同，只校准这一次
            self.player.shift(d); text = f"这首歌{'提前' if d > 0 else '延后'} {abs(d):.1f} 秒"
        else:
            off, box, k = round(self.song_off() + d, 2) if d is not None else 0.0, self.cfg["song_offsets"], self.song_key()
            box.pop(k, None)
            if off: box[k] = off
            while len(box) > 1000: box.pop(next(iter(box)))
            save_cfg(self.cfg); text = f"这首歌{'提前' if off > 0 else '延后'} {abs(off):.1f} 秒，已记住" if off else "这首歌已恢复原来的时间"
        tray.showMessage("歌词校准", text, QSystemTrayIcon.NoIcon, 1200)


def single_instance():
    """已经在运行就不再启动第二个。句柄随进程退出自动释放。"""
    k = ctypes.WinDLL("kernel32", use_last_error=True); k.CreateMutexW.restype = ctypes.c_void_p
    h = k.CreateMutexW(None, False, "XiaoJinDesktopLyric")
    return h if ctypes.get_last_error() != 183 else None


def build_menu(w, cfg):
    """托盘与歌词右键共用的菜单；每次弹出前按当前状态刷新。"""
    global lock_act, only_act, theme_group
    menu = QMenu(); style_menu(menu)
    song = menu.addAction(""); song.setEnabled(False)
    play = menu.addAction("播放", lambda: w.player.control("toggle"))
    prev = menu.addAction("上一首", lambda: w.player.control("prev"))
    nxt = menu.addAction("下一首", lambda: w.player.control("next"))
    menu.addSeparator()
    hide = menu.addAction("隐藏歌词", w.hide)
    back = menu.addAction("恢复歌词", w.reveal)
    def check(text, fn):
        a = QAction(text, menu, checkable=True); a.triggered.connect(fn); menu.addAction(a); return a
    menu.addAction("找回歌词", w.locate)
    lock_act = check("锁定歌词", w.set_locked)
    only_act = check("仅显示歌词", w.set_only)
    def set_trans(on):
        cfg["trans"] = on; save_cfg(cfg)
        if settings_win: settings_win.load()
    tr = check("显示翻译", set_trans)
    menu.addSeparator()
    tm = menu.addMenu("主题"); style_menu(tm); theme_group = QActionGroup(tm)
    for k, t in THEMES.items():
        a = QAction(t["name"], tm, checkable=True); a.setData(k)
        a.triggered.connect(lambda _=False, k=k: w.set_theme(k)); theme_group.addAction(a); tm.addAction(a)
    om = menu.addMenu("校准这首歌"); style_menu(om)
    for text, d in (("提前 0.2 秒", 0.2), ("提前 1 秒", 1.0), ("延后 0.2 秒", -0.2), ("延后 1 秒", -1.0), ("恢复", None)):
        om.addAction(text, lambda d=d: w.nudge(d))
    om.addSeparator(); again = om.addAction("从头计时", w.player.restart)
    menu.addAction("设置", lambda: open_settings())
    menu.addSeparator(); menu.addAction("退出", QApplication.quit)

    def refresh():
        pl = w.player; has = bool(pl.title)
        name = f"{pl.title} - {pl.artist}" if has else "没有正在播放的歌曲"
        song.setText(QFontMetricsF(menu.font()).elidedText(name, Qt.ElideRight, 220).replace("&", "&&"))
        play.setText("暂停" if pl.playing else "播放")
        for a in (play, prev, nxt): a.setVisible(pl.session is not None or not has); a.setEnabled(pl.session is not None)
        shown = w.isVisible() and w.fade > 0
        hide.setEnabled(shown); back.setEnabled(not shown)
        again.setEnabled(has and pl.local)
        lock_act.setChecked(cfg["locked"]); only_act.setChecked(cfg["only"]); tr.setChecked(cfg["trans"])
        for a in theme_group.actions(): a.setChecked(a.data() == cfg["theme"])
    menu.aboutToShow.connect(refresh); refresh()
    return menu


def open_settings():
    global settings_win
    if settings_win is None:
        settings_win = SettingsWindow(window, THEMES, save_cfg)
    settings_win.load(); settings_win.showNormal(); settings_win.raise_(); settings_win.activateWindow()


if __name__ == "__main__":
    if "--selfcheck" in sys.argv: sys.exit(0)  # 更新前的试运行：能走到这里说明各模块都能正常加载
    mutex = single_instance()
    if mutex is None: sys.exit(0)
    def relaunch():
        k = ctypes.WinDLL("kernel32"); k.CloseHandle.argtypes = [ctypes.c_void_p]; k.CloseHandle(mutex); update.restart()
    if update.apply(): relaunch(); sys.exit(0)  # 装上次下载好的新版本
    # 让任务栏显示自己的图标，而不是 Python 的
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("XiaoJin.DesktopLyric")
    app = QApplication(sys.argv); app.setApplicationDisplayName("小金桌面歌词")
    app.setQuitOnLastWindowClosed(False); app.setWindowIcon(icons.icon())
    cfg = load_cfg()
    window = LyricWindow(Player(), cfg)
    menu = build_menu(window, cfg)
    on_icon, idle_icon = icons.icon(), icons.icon(idle=True)
    tray = QSystemTrayIcon(idle_icon); tray.setContextMenu(menu)
    tray.activated.connect(lambda r: open_settings() if r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
    tray_state = [None]
    def sync_tray():  # 播放时金色，暂停或未播放时灰色；提示显示当前歌曲
        pl = window.player; st = (pl.playing, pl.title)
        if st == tray_state[0]: return
        tray_state[0] = st; tray.setIcon(on_icon if pl.playing else idle_icon)
        tray.setToolTip(("小金桌面歌词\n" + pl.title)[:120] if pl.title else "小金桌面歌词")
    tray_timer = QTimer(); tray_timer.timeout.connect(sync_tray); tray_timer.start(500); sync_tray()
    if cfg["follow_app"]:
        try: watch.autostart(True); watch.spawn("watch.py", "--seen")
        except OSError as e: print("autostart:", e)
    leave = watch.Leave()
    def check_players():  # 播放器都退出后，歌词也退出
        if cfg["follow_app"] and leave.step(watch.running(cfg["player"]), time.time()): app.quit()
    leave_timer = QTimer(); leave_timer.timeout.connect(check_players); leave_timer.start(1500)
    updater = window.updater = update.Updater(lambda: cfg["auto_update"]); updater.start()
    def install_now(): updater.again = True; app.quit()
    updater.again = False; updater.install_now = install_now
    def tell_update():
        if updater.fresh:
            updater.fresh = False
            tray.showMessage("小金桌面歌词", f"新版本 {updater.ready} 已准备好，退出后自动安装", icons.icon(), 5000)
    update_timer = QTimer(); update_timer.timeout.connect(tell_update); update_timer.start(2000)
    tray.show(); window.show()
    code = app.exec(); window.hide(); tray.hide()
    if (update.apply() or updater.again) and updater.again: relaunch()
    os._exit(code)  # 后台线程可能还在下载，直接结束
