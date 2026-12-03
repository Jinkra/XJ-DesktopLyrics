# -*- coding: utf-8 -*-
"""小金桌面歌词 Mac 版 - 启动器。

.app 里是 Python 运行环境、依赖库和一份软件代码。实际运行的代码在用户目录，自动更新只替换那里的小文件，
不改动 .app 本身：改了会破坏签名，「屏幕录制」等授权也会失效。
参数：[--app 代码文件夹] [--watch] [--selfcheck]"""
import fcntl, hashlib, json, os, runpy, shutil, subprocess, sys, traceback

RUNTIME = 1  # Mac 版运行环境版本：依赖库有变化时加一，旧的 .app 会提示下载新安装包。与 Windows 版互不相干
DATA = os.path.expanduser("~/Library/Application Support/XJDesktopLyrics")


def info(app):
    """(版本号, 需要的运行环境, 文件校验值)；文件缺失或损坏时返回 None。"""
    try:
        with open(os.path.join(app, "version.json"), encoding="utf-8") as f: m = json.load(f)
        for n, h in m["files"].items():
            with open(os.path.join(app, n), "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() != h: return None
        return tuple(map(int, m["version"].split("."))), m.get("runtime", 1), m["files"]
    except (OSError, ValueError, KeyError): return None


def prepare(seed, data=DATA):
    """返回要运行的代码文件夹。首次运行、装了更新的 .app（或同版本重新打包的）、或文件损坏时，用 .app 里自带的那份重建。"""
    app = os.path.join(data, "app"); os.makedirs(data, exist_ok=True)
    with open(os.path.join(data, ".app.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX); mine, own = info(app), info(seed)
        if mine is None or mine[1] > RUNTIME or (own and (own[0] > mine[0] or own[0] == mine[0] and own[2] != mine[2])):
            tmp, old = app + ".tmp", app + ".old"
            for p in (tmp, old): shutil.rmtree(p, ignore_errors=True)
            shutil.copytree(seed, tmp)
            if os.path.exists(app): os.rename(app, old)
            os.rename(tmp, app); shutil.rmtree(old, ignore_errors=True)
    return app


def main():
    args = sys.argv[1:]; os.environ["APPDATA"] = os.path.dirname(DATA)
    try:
        if args[:1] == ["--app"]: app, args = os.path.abspath(args[1]), args[2:]
        else: app = prepare(os.path.join(sys._MEIPASS, "app"))
        sys.xj_runtime = RUNTIME; path = os.path.join(app, "mac", "main.py")
        sys.path.insert(0, app); sys.argv = [path, *args]; os.chdir(app)
        runpy.run_path(path, run_name="__main__")
    except SystemExit: raise
    except BaseException:
        os.makedirs(DATA, exist_ok=True); log = os.path.join(DATA, "error.log")
        with open(log, "w", encoding="utf-8") as f: traceback.print_exc(file=f)
        if "--selfcheck" not in args and "--watch" not in args:
            subprocess.run(["/usr/bin/osascript", "-e", "on run a", "-e", 'display alert "小金桌面歌词启动失败" message (item 1 of a)', "-e", "end run",
                            f"详细信息已保存到：\n{log}"], capture_output=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
