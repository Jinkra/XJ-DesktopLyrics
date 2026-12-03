# -*- coding: utf-8 -*-
"""小金桌面歌词 Mac 版 - 主程序。歌词窗口、设置、歌词来源与 Windows 版共用，这里换掉系统相关的部分。"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compat

if __name__ == "__main__" and "--watch" in sys.argv:  # 后台程序不加载界面库
    compat.watch_main(); sys.exit(0)

import ctypes, datetime as dt, hashlib, json, select, subprocess, threading, time, types
import objc, AppKit, Quartz
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication, QLabel, QSystemTrayIcon, QWidget
import adapt, glyphs, icons, listen, players, settings, sources, update, watch
from compat import MAC, swap


# ---------------- 窗口 ----------------
# 显示在所有桌面空间和全屏程序上方，不参与窗口切换
SPACES = (AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary
          | AppKit.NSWindowCollectionBehaviorStationary | AppKit.NSWindowCollectionBehaviorIgnoresCycle)


def ns_window(hwnd): return objc.objc_object(c_void_p=int(hwnd)).window()


def set_click_through(hwnd, on): ns_window(hwnd).setIgnoresMouseEvents_(bool(on))


def force_topmost(hwnd):
    w = ns_window(hwnd)
    if w.level() != AppKit.NSStatusWindowLevel: w.setLevel_(AppKit.NSStatusWindowLevel)
    if w.collectionBehavior() != SPACES: w.setCollectionBehavior_(SPACES)
    if w.hidesOnDeactivate(): w.setHidesOnDeactivate_(False)
    w.orderFrontRegardless()


def activate(): AppKit.NSApplication.sharedApplication().activateIgnoringOtherApps_(True)


class User32:
    """lyric.py 里用到的几个 user32 函数。"""
    shot = None  # (窗口编号, 缩放比例)，取样时用

    def GetAsyncKeyState(self, _): return 0x8000 if AppKit.NSEvent.pressedMouseButtons() & 1 else 0

    def GetWindowRect(self, hwnd, ref):
        w = QWidget.find(hwnd.value); d = w.devicePixelRatioF(); r = ref._obj
        r.left, r.top = round(w.x() * d), round(w.y() * d)
        User32.shot = (ns_window(hwnd.value).windowNumber(), d)


def sample(x, y, w, h, holes=()):
    """只截歌词窗口下面的画面，所以不需要避开文字。没有「屏幕录制」权限时不取样，沿用主题配色。"""
    if not User32.shot or not Quartz.CGPreflightScreenCaptureAccess(): return None
    num, d = User32.shot; gw, gh = adapt.GRID
    with objc.autorelease_pool():
        img = Quartz.CGWindowListCreateImage(Quartz.CGRectMake(x / d, y / d, w / d, h / d), Quartz.kCGWindowListOptionOnScreenBelowWindow,
                                             num, Quartz.kCGWindowImageNominalResolution)
        if img is None: return None
        buf = bytearray(gw * gh * 4)
        ctx = Quartz.CGBitmapContextCreate(buf, gw, gh, 8, gw * 4, Quartz.CGColorSpaceCreateWithName(Quartz.kCGColorSpaceSRGB),
                                           Quartz.kCGImageAlphaNoneSkipLast)
        Quartz.CGContextSetInterpolationQuality(ctx, Quartz.kCGInterpolationMedium)
        Quartz.CGContextDrawImage(ctx, Quartz.CGRectMake(0, 0, gw, gh), img); del ctx
    return [tuple(buf[i:i + 3]) for i in range(0, len(buf), 4)]


# ---------------- 载入共用的主程序 ----------------
def load_lyric():
    """lyric.py 在加载时会访问 user32 和 winrt，先放上替身，加载完撤掉。"""
    class Any:
        def __getattr__(self, k): v = types.SimpleNamespace(); setattr(self, k, v); return v
    names = ["winrt", "winrt.windows", "winrt.windows.media", "winrt.windows.media.control"]
    for n in names: sys.modules[n] = types.ModuleType(n)
    sys.modules[names[-1]].GlobalSystemMediaTransportControlsSessionManager = None
    ctypes.windll = types.SimpleNamespace(user32=Any())
    try: import lyric
    finally:
        del ctypes.windll
        for n in names: sys.modules.pop(n, None)
    return lyric


lyric = load_lyric()
swap(adapt, sample=sample)
swap(lyric, u32=User32(), set_click_through=set_click_through, force_topmost=force_topmost, FALLBACK_FONT="PingFang SC")
lyric.DEFAULT_CFG.update(auto_color=False, auto_align=False, align_lead={})  # 前两项需要「屏幕录制」权限，由用户自己打开

# ---------------- 字体 ----------------
# 主题原来的字体装了就用原字体；没装先用软件内置的开源字体，再用 macOS 自带的同类字体
FONTS = {"SimSun": "Songti SC", "Noto Serif SC": "Songti SC", "江西拙楷": "Kaiti SC", "庞门正道真贵楷体": "Kaiti SC",
         "钟齐志莽行书": "Xingkai SC", "鸿雷板书简体": "HanziPen SC", "Oz焦糖下午茶": "Yuanti SC", "有爱魔兽圆体 CN": "Yuanti SC",
         "优设标题圆": "Yuanti SC"}
FONT_DIR = os.path.join(sys._MEIPASS if watch.FROZEN else MAC, "fonts")
BUNDLED = {  # 主题原来的字体: (内置字体文件, 大小补偿；None 沿用主题的)
    "优设标题黑": ("ZCOOLQingKeHuangYou-Regular.ttf", 1.1), "得意黑": ("SmileySans-Oblique.ttf", None), "钟齐志莽行书": ("ZhiMangXing-Regular.ttf", None),
    "锐字太空历险像素简-闪": ("FusionPixel-zh_hans.otf", 1.0), "鸿雷板书简体": ("LongCang-Regular.ttf", 1.2),
    "Oz焦糖下午茶": ("ZCOOLKuaiLe-Regular.ttf", 1.0), "庞门正道真贵楷体": ("MaShanZheng-Regular.ttf", 1.15)}
swap(glyphs, CANDIDATES=("PingFang SC", "PingFang TC", "Hiragino Sans GB", "Hiragino Sans", "Apple SD Gothic Neo", "Songti SC", "Songti TC",
                         "Hiragino Mincho ProN", "Kaiti SC", "Kaiti TC", "Yuanti SC", "Xingkai SC", "Helvetica Neue", "Apple Symbols", *glyphs.CANDIDATES))
_outline = glyphs.Sub.outline


def outline(self, text):
    """macOS 15 的苹方笔画互相重叠，按默认的奇偶规则填色会把重叠处挖空，看起来像一个个格子。"""
    p = _outline(self, text)
    if self.extra < 0.6: p.setFillRule(Qt.WindingFill)  # 加粗过的已经合并，没有重叠
    return p


swap(glyphs.Sub, outline=outline)
UI = '"PingFang SC"'
swap(settings, QSS=settings.QSS.replace(settings.UI_FONT, UI), MENU_QSS=settings.MENU_QSS.replace(settings.UI_FONT, UI))
ICON_FONT = "XJ Icons"


def icon_font(px): f = QFont(ICON_FONT); f.setPixelSize(px); return f


swap(settings, icon_font=icon_font); swap(lyric, icon_font=icon_font)


def load_fonts():
    QFontDatabase.addApplicationFont(os.path.join(MAC, "icons.ttf"))
    for t in lyric.THEMES.values():
        if QFontDatabase.hasFamily(t["font"]): continue
        name, scale = BUNDLED.get(t["font"], ("", None)); path = os.path.join(FONT_DIR, name)
        got = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(path)) if name and os.path.isfile(path) else []
        if got: t["font"] = got[0]; t["scale"] = scale or t["scale"]; continue
        new = FONTS.get(t["font"])
        if new and QFontDatabase.hasFamily(new): t["font"] = new


# ---------------- 歌词 ----------------
BOX = os.path.join(watch.DATA, "lyrics"); _fetch = lyric.fetch_lyrics


def wanted(title, artist):
    w = getattr(lyric, "window", None); return w is None or w.key == (title, artist)


def fetch_lyrics(title, artist, netease_id=None, prefer=None, album="", length=0.0):
    """先用本机存过的歌词；没有再联网找。搜索接口偶尔会返回空，隔一会儿再试，不会一次失败就整首没有歌词。"""
    first = sources.SOURCES[sources.order(prefer)[0]][0]
    path = os.path.join(BOX, hashlib.sha1(json.dumps([title, artist, album, round(length), first]).encode()).hexdigest() + ".json")
    try:
        with open(path, encoding="utf-8") as f: d = json.load(f)
        got = sources.Lyrics(d["lines"]); got.duration, got.source = d["duration"], d["source"]; os.utime(path); return got
    except (OSError, ValueError, KeyError): pass
    got = None
    for wait in (0, 1.5, 4, 10):
        time.sleep(wait)
        if not wanted(title, artist): return None  # 已经切歌
        got = _fetch(title, artist, netease_id, prefer, album, length)
        if got: break
    if got and length and got.source == first and abs(got.duration - length) <= 3:  # 只存确定是这个版本的
        try:
            os.makedirs(BOX, exist_ok=True)
            with open(path + ".tmp", "w", encoding="utf-8") as f: json.dump({"duration": got.duration, "source": got.source, "lines": list(got)}, f, ensure_ascii=False)
            os.replace(path + ".tmp", path)
            old = sorted((e for e in os.scandir(BOX) if e.name.endswith(".json")), key=lambda e: e.stat().st_mtime)
            for e in old[:-1000]: os.remove(e.path)
        except OSError as e: print("lyrics:", e)
    return got


swap(lyric, fetch_lyrics=fetch_lyrics)


# ---------------- 播放状态 ----------------
def clock(): return time.time()


class Player(lyric.Player):
    """从系统的「正在播放」读取，QQ 音乐、网易云等都会向它上报。"""
    SCRIPT = os.path.join(MAC, "nowplaying.js")
    SMALL = 0.3  # 系统给的进度是准的，偏差再大就直接跳到位，不慢慢追
    BLINK = 1.2  # 短于这个秒数的「暂停」或读空，先当作误报
    report = None; steady = False; gap = None  # 最近一次上报 (进度, 时刻)；此后是否一直在播放；中断从何时开始
    base = 0.0  # 上报那一刻的真实进度（估计值）
    turn = 0; aligned = False; leads = None  # 第几次上报；这次是否已听音校准；各播放器从头播放时的固有偏差
    LIFE, SILENT = 1800, 12  # 读取程序定期重启以释放内存；这么久没有输出就当作卡死

    async def _loop(self):
        while True:
            try: self.listen()
            except Exception as e: print("player:", e)
            self.lost(); time.sleep(1)

    def listen(self):
        p = subprocess.Popen(["/usr/bin/osascript", "-l", "JavaScript", self.SCRIPT], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL); end, rest = time.monotonic() + self.LIFE, b""
        try:
            while time.monotonic() < end:
                if not select.select([p.stdout], [], [], self.SILENT)[0]: raise OSError("读取程序没有响应")
                data = os.read(p.stdout.fileno(), 65536)
                if not data: raise OSError("读取程序已退出")
                *rows, rest = (rest + data).split(b"\n")
                if rows: self.feed(json.loads(rows[-1]))
        finally: p.kill(); p.wait(); p.stdout.close()

    def feed(self, d):
        if d.get("error"): print("nowplaying:", d["error"])
        key = players.identify(d.get("app")) or players.identify(d.get("parent")); playing = bool(d.get("playing"))
        if key: key = players.choose({key: playing}, self.source, self.want)
        if not key or not d.get("title"): self.pause(); return self.lost()
        if key != self.source: self.source, self.timeline, self.lost_at = key, None, None; self.anchor = (*self.anchor[:3], 0.0)
        self.session = True; self.album = d.get("album") or ""; length = float(d.get("duration") or 0)
        pos, stamp = d.get("elapsed"), d.get("stamp")
        if pos is None or not stamp: pos, when, end = 0.0, lyric.NEVER, 0.0  # 没有上报进度，自己计时
        else: pos, when, end = float(pos), dt.datetime.fromtimestamp(stamp, dt.timezone.utc), length
        new = (d["title"], d.get("artist") or "") != (self.title, self.artist); before, was = self.raw(), self.anchor
        self.sync(d["title"], d.get("artist") or "", playing, pos, when, end)
        if length: self.length = length
        if self.local: self.report = None; return
        if not new: self.anchor = was  # 进度由下面决定
        if (pos, stamp) != self.report:
            self.base = self.refine(pos, before - (max(0.0, clock() - stamp) if was[2] else 0.0), new)
            self.report, self.steady, self.gap = (pos, stamp), playing, None; self.turn += 1; self.aligned = False
            self.put(self.base, playing, not new)
        elif new: self.steady = False  # 歌名变了但进度还是上一首的，等新的上报
        if not playing:
            if self.playing: self.put(self.raw(), False)
            return self.pause()
        if self.gap and clock() - self.gap >= self.BLINK: self.steady = False  # 真的暂停过，原来的时刻不能再用
        self.gap = None
        if self.steady:
            # 播放器只在切歌、拖动、恢复播放时上报一次。每次都从那一刻重新推算，中途漏读也不会越走越慢
            now = self.base + max(0.0, clock() - stamp)
            if length > 10 and now > length + 1: now %= length  # 单曲循环
            self.put(now, True, not new)
        elif not self.playing: self.put(self.raw(), True)

    def refine(self, pos, guess, new):
        """QQ 音乐只上报整秒，小数被舍掉，直接用会慢 0 到 1 秒。guess：按之前的进度推算，此刻应该在哪。"""
        if pos == 0: return (self.leads or {}).get(self.source, 0.0)
        if self.source != "qq" or pos != int(pos): return pos
        if not new and self.aligned and abs(guess - pos - 0.5) < 1.2: return guess  # 已校准过又没有拖动，推算的更准
        if not new and abs(guess - pos - 0.5) < 0.9: return min(max(guess, pos), pos + 1.0)
        return pos + 0.5

    def tune(self, fix, turn):
        """采用听音校准的结果；期间切歌或拖动过就作废。"""
        if turn != self.turn or not self.steady: return False
        self.base += fix; self.aligned = True
        if self.report[0] == 0 and self.leads is not None:  # 记住从头播放时的偏差，下一首一开始就准
            old = self.leads.get(self.source); v = self.base if old is None else old * 0.6 + self.base * 0.4
            self.leads[self.source] = round(min(1.5, max(-1.5, v)), 3)
        return True

    def pause(self):
        if self.gap is None: self.gap = clock()

    def control(self, what):
        if not self.session: return
        code = {"prev": "5", "toggle": "2", "next": "4"}[what]
        threading.Thread(target=lambda: subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", self.SCRIPT, code], capture_output=True),
                         daemon=True).start()


# ---------------- 界面 ----------------
class LyricWindow(lyric.LyricWindow):
    def __init__(self, player, cfg):
        super().__init__(player, cfg)
        for w in (self, self.ghost): w.setAttribute(Qt.WA_MacAlwaysShowToolWindow)  # 切到别的程序时不隐藏
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        player.leads = cfg["align_lead"] = dict(cfg["align_lead"]); self.aligner = listen.Aligner(self)

    def run_morph(self):
        super().run_morph()
        if self.morph: force_topmost(self.ghost.winId())

    def showEvent(self, e): super().showEvent(e); force_topmost(self.winId())

    def contextMenuEvent(self, e): activate(); super().contextMenuEvent(e)  # 激活后点别处菜单才会收起


TEXTS = {
    "仅显示歌词时从托盘菜单解锁": "仅显示歌词时从菜单栏图标解锁",
    "会添加一个开机启动项": "会添加一个登录启动项",
    "QQ 音乐、酷狗音乐没反应": "播放器没反应",
    "在播放器的设置里开启「系统播放控件」或「系统媒体传输控件」": "先看菜单栏控制中心的「正在播放」里有没有这首歌。那里没有的，本软件也读不到",
    "背景卡片不透明时不需要调整": "需要「屏幕录制」权限，授权后重新打开本软件生效",
}


class SettingsWindow(settings.SettingsWindow):
    def __init__(self, *a):
        super().__init__(*a)
        for l in self.findChildren(QLabel):
            t = l.text()
            for old, new in TEXTS.items(): t = t.replace(old, new)
            if t != l.text(): l.setText(t)
        self.ck_auto_color.toggled.connect(self.ask_screen); self.ck_align.toggled.connect(self.ask_screen)

    def page_lyric(self):
        pg = super().page_lyric(); self.ck_align = settings.Switch(lambda on: self.apply("auto_align", on))
        self.align_text = settings.label("", "sub"); self.align_text.setWordWrap(True)
        box = self.card(("听音校准", "听播放器正在放的声音，自动把歌词对准，有把握才调整。需要「屏幕录制」权限，授权后重新打开本软件生效。"
                         "声音只在本机内存里计算，不保存、不上传", self.ck_align))
        pg.layout().insertWidget(1, box); pg.layout().insertWidget(2, self.align_text); return pg

    def show_song(self):
        super().show_song()
        if hasattr(self, "align_text"): self.align_text.setText(self.w.aligner.text); self.align_text.setVisible(bool(self.w.aligner.text))

    def load(self):
        super().load(); self.loading = True; self.ck_align.setChecked(self.w.cfg["auto_align"]); self.loading = False

    def ask_screen(self, on):
        if on and not self.loading and not Quartz.CGPreflightScreenCaptureAccess(): Quartz.CGRequestScreenCaptureAccess()


swap(lyric, SettingsWindow=SettingsWindow)
_open_settings = lyric.open_settings


def open_settings(): activate(); _open_settings()


swap(lyric, open_settings=open_settings)


class Tray(QSystemTrayIcon):
    def showMessage(self, title, text, *_):
        """Qt 用的旧通知接口在新系统上不显示，改用系统自带的命令。文字作为参数传入，不会被当成脚本执行。"""
        subprocess.Popen(["/usr/bin/osascript", "-e", "on run a", "-e", "display notification (item 2 of a) with title (item 1 of a)", "-e", "end run",
                          title, text], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    lock = watch.mutex("XiaoJinDesktopLyric")
    if lock is None: return 0
    def relaunch(): lock.close(); update.restart()
    if update.apply(): relaunch(); return 0  # 装上次下载好的新版本
    app = QApplication(sys.argv); app.setStyle("Fusion"); app.setApplicationDisplayName("小金桌面歌词")
    app.setQuitOnLastWindowClosed(False); app.setWindowIcon(icons.icon()); app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    AppKit.NSApplication.sharedApplication().setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)  # 不在程序坞显示
    awake = AppKit.NSProcessInfo.processInfo().beginActivityWithOptions_reason_(  # 不让系统把后台的歌词降速，不影响电脑睡眠
        AppKit.NSActivityUserInitiatedAllowingIdleSystemSleep, "显示同步歌词")
    load_fonts(); cfg = lyric.load_cfg()
    window = lyric.window = LyricWindow(Player(), cfg)
    menu = lyric.menu = lyric.build_menu(window, cfg)
    on_icon, idle_icon = icons.icon(), icons.icon(idle=True)
    tray = lyric.tray = Tray(idle_icon); tray.setContextMenu(menu)  # 点图标弹出菜单，设置从菜单里打开
    state = [None]; leave = watch.Leave()
    updater = window.updater = update.Updater(lambda: cfg["auto_update"]); updater.again = False; updater.start()
    def install_now(): updater.again = True; app.quit()
    updater.install_now = install_now

    def sync_tray():  # 播放时金色，暂停或未播放时灰色
        pl = window.player; st = (pl.playing, pl.title)
        if st != state[0]:
            state[0] = st; tray.setIcon(on_icon if pl.playing else idle_icon)
            tray.setToolTip(("小金桌面歌词\n" + pl.title)[:120] if pl.title else "小金桌面歌词")

    def slow():
        if cfg["follow_app"] and leave.step(watch.running(cfg["player"]), time.time()): app.quit()  # 播放器都退出后，歌词也退出
        if updater.fresh:
            updater.fresh = False; tray.showMessage("小金桌面歌词", f"新版本 {updater.ready} 已准备好，退出后自动安装")

    if cfg["follow_app"]:
        try: watch.autostart(True); watch.spawn("watch.py", "--seen")
        except OSError as e: print("autostart:", e)
    timers = []
    for fn, ms in ((sync_tray, 500), (slow, 1500)): t = QTimer(); t.timeout.connect(fn); t.start(ms); timers.append(t)
    sync_tray(); tray.show(); window.show(); window.aligner.start()
    code = app.exec(); window.hide(); tray.hide(); AppKit.NSProcessInfo.processInfo().endActivity_(awake)
    if (update.apply() or updater.again) and updater.again: relaunch()
    os._exit(code)  # 后台线程可能还在下载，直接结束


if __name__ == "__main__":
    if "--selfcheck" in sys.argv: sys.exit(0)  # 更新前的试运行：能走到这里说明各模块都能加载、适配点都还在
    sys.exit(main())
