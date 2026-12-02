# -*- coding: utf-8 -*-
"""小金桌面歌词 - 播放器适配：识别播放器、网易云本地日志进度、酷狗/酷我窗口标题。"""
import ctypes, json, os, re, time
from ctypes import wintypes as W

# key: (名称, 系统媒体会话标识里的关键字)。只认这里列出的播放器，浏览器和视频软件一律忽略。
PLAYERS = {
    "qq":       ("QQ 音乐", ("qqmusic", "qq音乐")),
    "netease":  ("网易云音乐", ("cloudmusic", "网易云")),
    "kugou":    ("酷狗音乐", ("kugou", "酷狗")),
    "kuwo":     ("酷我音乐", ("kwmusic", "kuwo", "酷我")),
    "soda":     ("汽水音乐", ("sodamusic", "soda music", "汽水")),
    "spotify":  ("Spotify", ("spotify",)),
    "apple":    ("Apple Music", ("applemusic",)),
    "lx":       ("洛雪音乐", ("toside.music", "lx-music", "lxmusic")),
    "foobar":   ("foobar2000", ("foobar2000",)),
    "aimp":     ("AIMP", ("aimp",)),
    "yesplay":  ("YesPlayMusic", ("yesplaymusic",)),
    "splayer":  ("SPlayer", ("splayer",)),
    "musicfree": ("MusicFree", ("musicfree",)),
}


def identify(app_id):
    s = (app_id or "").lower()
    return next((k for k, (_, pats) in PLAYERS.items() if any(p in s for p in pats)), None)


def choose(cands, current, want="auto"):
    """cands: {key: 是否正在播放}。优先正在播放的，其中又优先当前这个；都没播放就保持当前。"""
    if want != "auto": return want if want in cands else None
    if cands.get(current): return current
    return next((k for k, on in cands.items() if on), None) or (current if current in cands else next(iter(cands), None))


# ---------------- 网易云：本地日志 ----------------
def _tick(): return _k32.GetTickCount64() / 1000


class NeteaseLog:
    """网易云不向系统上报进度，但会把加载、播放、暂停、拖动写进本地日志。只读取这几类事件。"""
    PATH = os.path.join(os.environ.get("LOCALAPPDATA", ""), "NetEase", "CloudMusic", "cloudmusic.elog")
    TABLE = bytes((((b >> 4) ^ ((b & 15) + 8) % 16) * 16 + (b >> 6) * 4 + (~(b >> 4) & 3)) & 255 for b in range(256))
    NL = TABLE.index(10)  # 换行符编码后的字节
    HEAD = re.compile(r"^\[(\d+):\d+:\d+/\d+:(\d+):")
    TAIL = 2 << 20

    def __init__(self, path=None, clock=_tick):
        self.path, self.clock = path or self.PATH, clock
        self.offset = None; self.carry = b""; self.reset()

    def reset(self):
        self.pid = None; self.song = ""; self.name = ""; self.duration = 0.0
        self.pos = 0.0; self.at = 0.0; self.playing = False

    def poll(self):
        try:
            size = os.path.getsize(self.path)
            if self.offset is None or size < self.offset:  # 首次读取，或日志被清空重写
                self.reset(); self.carry = b""; self.offset = max(0, size - self.TAIL)
            if size == self.offset: return
            with open(self.path, "rb") as f:
                f.seek(self.offset); data = f.read(size - self.offset)
            self.offset += len(data)
        except OSError:
            self.offset = None; self.reset(); return
        lines = (self.carry + data).split(bytes([self.NL])); self.carry = lines.pop()[-(1 << 20):]
        for ln in lines: self.feed(ln.translate(self.TABLE).decode("utf-8", "replace"))

    def now(self, t=None):
        p = self.pos + ((self.clock() if t is None else t) - self.at if self.playing else 0)
        return max(0.0, min(p, self.duration) if self.duration else p)

    def _mark(self, t, pos=None, playing=None):
        p = self.now(t) if pos is None else pos
        self.pos, self.at = p, t
        if playing is not None: self.playing = playing

    def feed(self, line):
        m = self.HEAD.match(line)
        if not m: return
        pid, t = m.group(1), int(m.group(2)) / 1000
        gone = re.search(r"Process (\d+) exited", line)
        if "exitApp" in line or (gone and gone.group(1) == self.pid): self.reset(); return
        if '"playOneTrackInPlayingList"' in line or '"native播放资源' in line:
            try: d = json.loads(line[line.index("{"):line.rindex("}") + 1])
            except ValueError: return
            self.pid = pid
            if "InPlayingList" in line:
                tr = d.get("track") or d
                self.song, self.name = str(tr.get("id") or ""), str(tr.get("name") or "")
                self.duration = (tr.get("duration") or 0) / 1000; self._mark(t, 0.0, False)
            else:
                sid = str(d.get("songId") or "")
                if sid != self.song: self.song, self.name, self.duration = sid, "", 0.0
                self._mark(t, 0.0, "load完成" in line)
        elif '"setPlayingPosition"' in line:
            v = re.search(r'"setPlayingPosition"\s*,\s*(\d+(?:\.\d+)?)', line)
            if v: self._mark(t, float(v.group(1)))
        elif '"native播放state"' in line:  # 0 缓冲 1 播放 2 暂停
            v = re.search(r'"native播放state"\s*,\s*(\d+)', line)
            if v: self._mark(t, None, v.group(1) == "1")


# ---------------- 没有系统媒体会话时：窗口标题 + 是否出声 ----------------
_k32 = getattr(ctypes, "windll", None) and ctypes.WinDLL("kernel32")
_u32 = getattr(ctypes, "windll", None) and ctypes.WinDLL("user32")
if _k32:
    _k32.GetTickCount64.restype = ctypes.c_uint64
    _k32.OpenProcess.restype = ctypes.c_void_p; _k32.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
    _k32.CloseHandle.argtypes = [ctypes.c_void_p]
    _k32.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, W.DWORD, W.LPWSTR, ctypes.POINTER(W.DWORD)]
    _u32.GetClassNameW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
    _u32.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, ctypes.c_int]
    _u32.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]

# key: (标题里的品牌名, 进程名前缀)。网易云的标题就是「歌名 - 歌手」，没有品牌名
BRANDS = {"netease": ("", "cloudmusic"), "kugou": ("酷狗音乐", "kugou"), "kuwo": ("酷我音乐", "kwmusic")}


def parse_title(key, title):
    """窗口标题会滚动，先转回「品牌在最前」，再拆出 (歌名, 歌手)。"""
    brand = BRANDS[key][0]
    if "桌面歌词" in title: return None
    if key == "netease":
        name, sep, artist = title.rpartition(" - ")
        return (name.strip(), artist.strip()) if sep and name.strip() and artist.strip() else None
    i = (title + title).find(brand)
    if i < 0: return None
    body = (title + title)[i + len(brand):i + len(title)].strip().rstrip("-").strip()
    if key == "kugou":  # 歌手 - 歌名
        artist, sep, name = body.partition(" - ")
    else:               # 歌名-歌手
        name, sep, artist = body.rpartition("-")
    name, artist = name.strip(), artist.strip()
    return (name, artist) if sep and name and artist else None


def proc_name(pid):
    h = _k32.OpenProcess(0x1000, False, pid)
    if not h: return ""
    buf, n = ctypes.create_unicode_buffer(520), W.DWORD(520)
    ok = _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)); _k32.CloseHandle(h)
    return os.path.basename(buf.value).lower() if ok else ""


def _main_window(key, h):
    if key != "netease": return True
    buf = ctypes.create_unicode_buffer(64); _u32.GetClassNameW(h, buf, 64)
    return buf.value == "OrpheusBrowserHost"


_WNDENUM = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)(W.BOOL, W.HWND, W.LPARAM)


def title_players():
    """返回 {key: (hwnd, 歌名, 歌手)}，只读标题。"""
    out = {}
    def cb(h, _):
        buf = ctypes.create_unicode_buffer(300)
        if _u32.GetWindowTextW(h, buf, 300):
            for key, (_b, exe) in BRANDS.items():
                if key in out: continue
                got = parse_title(key, buf.value)
                if got:
                    pid = W.DWORD(); _u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
                    if proc_name(pid.value).startswith(exe) and _main_window(key, h): out[key] = (h, *got)
        return True
    _u32.EnumWindows(_WNDENUM(cb), 0)
    return out


class _Guid(ctypes.Structure):
    _fields_ = [("b", ctypes.c_ubyte * 16)]
    def __init__(self, s):
        import uuid
        super().__init__(); self.b[:] = uuid.UUID(s).bytes_le


def _call(obj, index, *args):
    """调用 COM 对象虚表中的第 index 个方法；args 为 (类型, 值)。失败时抛出 OSError。"""
    vt = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *[a for a, _ in args])(vt[index])
    hr = fn(obj, *[v for _, v in args])
    if hr < 0: raise OSError(hr)


def _release(o):
    if o:
        vt = ctypes.cast(o, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vt[2])(o)


def peak(exe):
    """某个程序当前的输出音量峰值（0~1），用来判断它是否正在出声。"""
    P, ref = ctypes.c_void_p, ctypes.byref
    ole = ctypes.OleDLL("ole32"); ctypes.windll.ole32.CoInitializeEx(None, 0)
    held, top = [], 0.0
    def out(obj, index, *args):
        o = P(); _call(obj, index, *args, (P, ctypes.addressof(o))); held.append(o); return o
    try:
        en = P()
        ole.CoCreateInstance(ref(_Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")), None, 23,
                             ref(_Guid("A95664D2-9614-4F35-A746-DE8DB63617E6")), ref(en)); held.append(en)
        dev = out(en, 4, (ctypes.c_int, 0), (ctypes.c_int, 1))
        iid = _Guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F")
        mgr = out(dev, 3, (P, ctypes.addressof(iid)), (W.DWORD, 23), (P, None))
        ses = out(mgr, 5); n = ctypes.c_int(); _call(ses, 3, (P, ctypes.addressof(n)))
        i2, im = _Guid("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D"), _Guid("C02216F6-8C67-4B5B-9D00-D008E73E0064")
        for i in range(n.value):
            c = out(ses, 4, (ctypes.c_int, i)); c2 = out(c, 0, (P, ctypes.addressof(i2)))
            pid = W.DWORD(); _call(c2, 14, (P, ctypes.addressof(pid)))
            if pid.value and proc_name(pid.value).startswith(exe):
                m = out(c, 0, (P, ctypes.addressof(im))); v = ctypes.c_float()
                _call(m, 3, (P, ctypes.addressof(v))); top = max(top, v.value)
    finally:
        for o in reversed(held): _release(o)
    return top


class TitleWatcher:
    """把「窗口标题 + 音量」整理成 {key: (hwnd, 歌名, 歌手, 是否播放)}。"""
    QUIET = 1.2  # 连续无声这么久才算暂停，避免把歌里的停顿当成暂停

    def __init__(self): self.loud = {}

    def poll(self):
        out, t = {}, time.monotonic()
        for key, (h, name, artist) in title_players().items():
            try:
                if peak(BRANDS[key][1]) > 1e-5: self.loud[key] = t
            except OSError: pass
            out[key] = (h, name, artist, t - self.loud.get(key, -99) < self.QUIET)
        return out
