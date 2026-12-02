# -*- coding: utf-8 -*-
"""小金桌面歌词 - 随播放器启动：开机后在后台等播放器打开，打开时启动歌词。不依赖界面库，占用很小。
在设置里关闭「随播放器启动和关闭」后，本程序自动退出，开机启动项也会删除。"""
import ctypes, json, os, sys, time
from ctypes import wintypes as W

HERE = os.path.dirname(os.path.abspath(__file__))
FROZEN = bool(getattr(sys, "frozen", False))  # 是否为独立 exe 版
# exe 版的设置放在用户目录，升级和重装都不会丢；源码版放在同目录
DATA = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "XJDesktopLyrics") if FROZEN else HERE
CFG = os.path.join(DATA, "config.json")
RUN, NAME = r"Software\Microsoft\Windows\CurrentVersion\Run", "XiaoJinDesktopLyric"

EXES = {
    "qq": "qqmusic.exe", "netease": "cloudmusic.exe", "kugou": "kugou.exe", "kuwo": "kwmusic.exe",
    "soda": "sodamusic.exe", "spotify": "spotify.exe", "apple": "applemusic.exe", "lx": "lx-music-desktop.exe",
    "foobar": "foobar2000.exe", "aimp": "aimp.exe", "yesplay": "yesplaymusic.exe", "splayer": "splayer.exe",
    "musicfree": "musicfree.exe",
}


class _Entry(ctypes.Structure):
    _fields_ = [("size", W.DWORD), ("usage", W.DWORD), ("pid", W.DWORD), ("heap", ctypes.c_void_p), ("module", W.DWORD),
                ("threads", W.DWORD), ("parent", W.DWORD), ("pri", W.LONG), ("flags", W.DWORD), ("exe", W.WCHAR * 260)]


def running(want="auto"):
    """正在运行的播放器 {key}；want 为固定的播放器时只看它。"""
    k = ctypes.WinDLL("kernel32"); k.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    for f in (k.Process32FirstW, k.Process32NextW): f.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.CreateToolhelp32Snapshot(2, 0); e = _Entry(); e.size = ctypes.sizeof(e); names = set()
    ok = k.Process32FirstW(h, ctypes.byref(e))
    while ok:
        names.add(e.exe.lower()); ok = k.Process32NextW(h, ctypes.byref(e))
    k.CloseHandle(h)
    return {key for key, exe in EXES.items() if exe in names and want in ("auto", key)}


def settings():
    """(是否随播放器启动, 跟随哪个播放器)。读不到时按默认值。"""
    try:
        with open(CFG, encoding="utf-8") as f: c = json.load(f)
        return bool(c.get("follow_app", True)), c.get("player", "auto")
    except (OSError, ValueError): return True, "auto"


def pythonw():
    p = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return p if os.path.exists(p) else sys.executable


def command(script):
    if FROZEN: return [sys.executable] + (["--watch"] if script == "watch.py" else [])
    return [pythonw(), os.path.join(HERE, script)]


def spawn(script, *args):
    import subprocess
    subprocess.Popen([*command(script), *args], cwd=HERE, close_fds=True,
                     creationflags=0x00000008 | 0x00000200)  # 独立进程


def autostart(on):
    """登记或删除开机启动项（仅当前用户）。"""
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as k:
        if on: winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, " ".join(a if a.startswith("--") else f'"{a}"' for a in command("watch.py")))
        else:
            try: winreg.DeleteValue(k, NAME)
            except FileNotFoundError: pass


def mutex(name):
    k = ctypes.WinDLL("kernel32", use_last_error=True); k.CreateMutexW.restype = ctypes.c_void_p
    h = k.CreateMutexW(None, False, name)
    return h if ctypes.get_last_error() != 183 else None


class Edge:
    """只在「没有播放器 → 有播放器」时触发一次，所以手动退出歌词后不会马上又弹出来。"""
    def __init__(self, seen=False): self.had = seen

    def step(self, now):
        fire = bool(now) and not self.had; self.had = bool(now)
        return fire


class Leave:
    """见过播放器、且它们全部退出超过 grace 秒后返回 True。手动打开歌词时不会因为没开播放器就退出。"""
    def __init__(self, grace=4.0): self.grace, self.seen, self.gone = grace, False, None

    def step(self, now, t):
        if now: self.seen, self.gone = True, None
        elif self.seen:
            if self.gone is None: self.gone = t
            return t - self.gone >= self.grace
        return False


def main():
    lock = mutex("XiaoJinDesktopLyricWatch")
    if lock is None: return
    os.chdir(os.path.expanduser("~"))  # 不占用软件所在文件夹
    edge = Edge("--seen" in sys.argv); me = os.path.abspath(__file__); born = os.path.getmtime(me)
    while True:
        on, want = settings()
        if not on: return
        if edge.step(running(want)): spawn("lyric.py")
        try: changed = os.path.getmtime(me) != born
        except OSError: changed = False
        if changed:  # 本文件被更新：换成新版本继续
            k = ctypes.WinDLL("kernel32"); k.CloseHandle.argtypes = [ctypes.c_void_p]; k.CloseHandle(lock)
            spawn("watch.py", *(["--seen"] if edge.had else [])); return
        time.sleep(2)


if __name__ == "__main__":
    main()
