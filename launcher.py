# -*- coding: utf-8 -*-
"""小金桌面歌词 - exe 启动器。

exe 里只有 Python 运行环境和依赖库，软件自己的代码放在旁边的 app 文件夹，
这样自动更新只需要替换几个小文件，不用重新下载整个软件。
用法：小金桌面歌词.exe [--app 代码文件夹] [--watch] [其他参数]"""
import os, runpy, sys, traceback

RUNTIME = 1  # 运行环境版本：依赖库有变化时加一，旧的 exe 会提示下载新安装包
DATA = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "XJDesktopLyrics")


def main():
    args = sys.argv[1:]; app = os.path.join(os.path.dirname(sys.executable), "app"); script = "lyric.py"
    if args[:1] == ["--app"]: app, args = os.path.abspath(args[1]), args[2:]
    if "--watch" in args: script = "watch.py"; args.remove("--watch")
    sys.xj_runtime = RUNTIME; path = os.path.join(app, script)
    sys.path.insert(0, app); sys.argv = [path, *args]; os.chdir(app)
    try: runpy.run_path(path, run_name="__main__")
    except SystemExit: raise
    except BaseException:
        os.makedirs(DATA, exist_ok=True); log = os.path.join(DATA, "error.log")
        with open(log, "w", encoding="utf-8") as f: traceback.print_exc(file=f)
        if "--selfcheck" not in args and script == "lyric.py":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, f"软件启动失败，详细信息已保存到：\n{log}", "小金桌面歌词", 0x10)
        sys.exit(1)


if __name__ == "__main__":
    main()
