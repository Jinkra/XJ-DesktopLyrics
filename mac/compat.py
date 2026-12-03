# -*- coding: utf-8 -*-
"""小金桌面歌词 Mac 版 - 适配层。

主体代码与 Windows 版共用，根目录的文件不做任何改动；这里在加载时把其中的 Windows 专用部分换成 macOS 实现。
本文件只处理不依赖界面库的部分（后台程序也要用），界面部分在 main.py。"""
import ctypes, fcntl, os, plistlib, re, subprocess, sys

MAC = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(MAC)
if ROOT not in sys.path: sys.path.insert(0, ROOT)
if getattr(sys, "frozen", False): os.environ.setdefault("APPDATA", os.path.expanduser("~/Library/Application Support"))
import players, update, watch


class Incompatible(Exception): pass


def swap(mod, **new):
    """替换模块里的名字。原来没有这个名字说明共用代码改了结构，立刻报错，让更新前的试运行拦下来。"""
    for k, v in new.items():
        if not hasattr(mod, k): raise Incompatible(f"{mod.__name__}.{k} 已不存在，需要同步修改 mac/ 里的适配")
        setattr(mod, k, v)


# ---------------- 播放器 ----------------
EXTRA = {"netease": ("163music",), "apple": ("com.apple.music",), "soda": ("soda.music",)}
players.PLAYERS.pop("aimp", None)  # 没有 Mac 版
for _k, _ids in EXTRA.items():
    _n, _pats = players.PLAYERS[_k]; players.PLAYERS[_k] = (_n, _pats + _ids)

_bundles = {}


def bundle_id(app):
    if app not in _bundles:
        try:
            with open(os.path.join(app, "Contents", "Info.plist"), "rb") as f: _bundles[app] = str(plistlib.load(f).get("CFBundleIdentifier") or "")
        except Exception: _bundles[app] = ""
    return _bundles[app]


def paths():
    """正在运行的程序的路径。"""
    lib = ctypes.CDLL("/usr/lib/libproc.dylib"); n = lib.proc_listallpids(None, 0) + 64
    pids = (ctypes.c_int * n)(); n = lib.proc_listallpids(pids, ctypes.sizeof(pids)); buf = ctypes.create_string_buffer(4096)
    return [os.fsdecode(buf.value) for pid in pids[:max(0, n)] if lib.proc_pidpath(pid, buf, 4096) > 0]


MAIN_EXE = re.compile(r"(.+?\.app)/Contents/MacOS/[^/]+")  # 只认程序本体，不算它内部的辅助进程


def running(want="auto"):
    apps = {m.group(1) for m in map(MAIN_EXE.fullmatch, paths()) if m}
    found = {players.identify(bundle_id(a)) for a in apps} - {None}
    return {k for k in found if want in ("auto", k)}


# ---------------- 随播放器启动 ----------------
LABEL = "com.jinkra.xjdesktoplyrics.watch"
AGENT = os.path.expanduser(f"~/Library/LaunchAgents/{LABEL}.plist")


def app_path():
    """打包版 .app 的位置。"""
    return os.path.dirname(os.path.dirname(os.path.dirname(sys.executable)))


def command(script):
    if watch.FROZEN: return [sys.executable] + (["--watch"] if script == "watch.py" else [])
    return [sys.executable, os.path.join(MAC, "main.py")] + (["--watch"] if script == "watch.py" else [])


def spawn(script, *args):
    cmd = [*command(script), *args]
    # 主程序交给系统打开，这样授权记在本软件名下
    if watch.FROZEN and script != "watch.py": cmd = ["/usr/bin/open", "-n", app_path()] + (["--args", *args] if args else [])
    subprocess.Popen(cmd, cwd=os.path.expanduser("~"), close_fds=True, start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def autostart(on):
    """登记或删除登录启动项（仅当前用户）。直接从安装盘里运行时位置是临时的，不登记。"""
    if on:
        if sys.executable.startswith("/Volumes/") or "/AppTranslocation/" in sys.executable: return
        data = plistlib.dumps({"Label": LABEL, "ProgramArguments": command("watch.py"), "RunAtLoad": True, "ProcessType": "Background"})
        try:
            with open(AGENT, "rb") as f:
                if f.read() == data: return
        except OSError: pass
        os.makedirs(os.path.dirname(AGENT), exist_ok=True)
        with open(AGENT, "wb") as f: f.write(data)
    else:
        try: os.remove(AGENT)
        except FileNotFoundError: pass


def mutex(name):
    """同名的锁只有一个程序能拿到，进程结束自动释放。"""
    os.makedirs(watch.DATA, exist_ok=True); f = open(os.path.join(watch.DATA, f".{name}.lock"), "w")
    try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); return f
    except OSError: f.close(); return None


swap(watch, running=running, command=command, spawn=spawn, autostart=autostart, mutex=mutex)


def watch_main():
    """后台等播放器打开。"""
    import time
    lock = watch.mutex("XiaoJinDesktopLyricWatch")
    if lock is None: return
    stamp = os.path.join(ROOT, "lyric.py"); mtime = lambda: os.stat(stamp).st_mtime_ns
    edge = watch.Edge("--seen" in sys.argv); born = mtime()
    while True:
        on, want = watch.settings()
        if not on: return
        if not os.path.exists(sys.executable): watch.autostart(False); return  # 软件已被删除
        if edge.step(watch.running(want)): watch.spawn("lyric.py")
        try: changed = mtime() != born
        except OSError: changed = False  # 正在替换文件，下次再看
        if changed:
            lock.close(); watch.spawn("watch.py", *(["--seen"] if edge.had else [])); return
        time.sleep(2)


# ---------------- 自动更新 ----------------
# 两个平台版本号和标签相同，各读各的清单：Windows 读 version.json，Mac 读 mac/version.json
def current(root=update.HERE):
    """源码文件夹里 Mac 版的清单在 mac/ 下；安装好的软件里在最外层。"""
    import json
    for p in (os.path.join(root, "mac", "version.json"), os.path.join(root, "version.json")):
        try:
            with open(p, encoding="utf-8") as f: return json.load(f)
        except (OSError, ValueError): pass
    return {"version": "0.0.0", "files": {}}


def quiet(args, cwd, timeout):
    return subprocess.run(args, cwd=cwd, timeout=timeout, capture_output=True).returncode == 0


_check, _Updater = update.check_manifest, update.Updater


def check_manifest(m):
    if "mac/main.py" not in m.get("files", {}): raise update.UpdateError("不是 Mac 版的清单")
    return _check(m)


class Updater(_Updater):
    def __init__(self, *a, **k):
        super().__init__(*a, **k); self.source_tree = self.source_tree or not watch.FROZEN

swap(update, OFFICIAL=tuple(t.replace("{path}", "mac/{path}") for t in update.OFFICIAL), current=current, quiet=quiet,
     python=lambda: sys.executable, check_manifest=check_manifest, Updater=Updater)
