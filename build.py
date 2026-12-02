# -*- coding: utf-8 -*-
"""打包工具（只给维护者用）：生成独立 exe、免安装压缩包和安装程序。

用法：先 python release.py 版本号 更新说明…，再 python build.py
需要 Python 3.12（64 位）和 NSIS（找 PATH 或 electron-builder 的缓存）。依赖装在独立的构建环境，不影响系统。"""
import glob, json, os, shutil, subprocess, sys, zipfile
import update

HERE = update.HERE
WORK = os.path.join(os.environ["LOCALAPPDATA"], "XJ-build")
NAME = "小金桌面歌词"
DROP = ("opengl32sw.dll", "Qt6Pdf*", "Qt6Qml*", "Qt6Quick*", "Qt6VirtualKeyboard*", "Qt6Svg*", "Qt6Network*", "Qt6OpenGL*", "QtNetwork*",
        "translations", "qtvirtualkeyboard*", "tls", "networkinformation", "platforminputcontexts", "iconengines", "imageformats", "generic")
NO_STD = {"tkinter", "_tkinter", "turtle", "turtledemo", "idlelib", "lib2to3", "ensurepip", "test", "antigravity", "this", "venv", "pydoc_data"}


def run(*a, **k): print(">", " ".join(map(str, a))[:200], flush=True); subprocess.run(a, check=True, **k)


def blob(n): return subprocess.run(["git", "show", f":{n}"], cwd=HERE, capture_output=True, check=True).stdout


def nsis():
    found = shutil.which("makensis")
    cache = glob.glob(os.path.join(os.environ["LOCALAPPDATA"], "electron-builder", "Cache", "nsis", "**", "Bin", "makensis.exe"), recursive=True) \
        + glob.glob(os.path.join(os.environ["LOCALAPPDATA"], "electron-builder", "Cache", "nsis*", "**", "Bin", "makensis.exe"), recursive=True)
    return found or (cache and cache[0]) or sys.exit("没有找到 NSIS")


def main():
    m = update.current(); v = m["version"]; os.makedirs(WORK, exist_ok=True)
    py = os.path.join(WORK, "venv", "Scripts", "python.exe")
    if not os.path.exists(py): run(sys.executable, "-m", "venv", os.path.join(WORK, "venv"))
    run(py, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", os.path.join(HERE, "requirements.txt"), "pyinstaller")

    ver = os.path.join(WORK, "version.txt"); t = tuple(map(int, v.split("."))) + (0,)
    with open(ver, "w", encoding="utf-8") as f:
        f.write(f"""VSVersionInfo(ffi=FixedFileInfo(filevers={t}, prodvers={t}), kids=[StringFileInfo([StringTable('080404b0', [
StringStruct('CompanyName', 'Jinkra'), StringStruct('FileDescription', '{NAME}'), StringStruct('ProductName', '{NAME}'),
StringStruct('FileVersion', '{v}'), StringStruct('ProductVersion', '{v}'), StringStruct('OriginalFilename', '{NAME}.exe')])]),
VarFileInfo([VarStruct('Translation', [0x0804, 1200])])])""")
    # 软件代码在 exe 外面，打包工具看不到它用了哪些库：标准库整体带上，第三方库逐个指明
    std = [n for n in sorted(sys.stdlib_module_names) if n not in NO_STD and not n.startswith("_")]
    hidden = std + ["PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets", "requests", "concurrent.futures", "concurrent.futures.thread",
                    "http.server", "urllib.request", "xml.etree.ElementTree", "ctypes.wintypes", "encodings.idna", "logging.handlers"]
    args = [py, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--onedir", "--noupx", "--name", NAME,
            "--icon", os.path.join(HERE, "icon.ico"), "--version-file", ver, "--collect-all", "winrt",
            "--distpath", os.path.join(WORK, "dist"), "--workpath", os.path.join(WORK, "work"), "--specpath", WORK]
    for h in hidden: args += ["--hidden-import", h]
    for x in NO_STD: args += ["--exclude-module", x]
    run(*args, os.path.join(HERE, "launcher.py"), cwd=WORK)

    out = os.path.join(WORK, "dist", NAME); qt = os.path.join(out, "_internal", "PySide6")
    for base in (qt, os.path.join(qt, "plugins")):
        for pat in DROP:
            for p in glob.glob(os.path.join(base, pat)): shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    app = os.path.join(out, "app"); os.makedirs(app)
    for n in [*m["files"], "version.json"]:
        with open(os.path.join(app, n), "wb") as f: f.write(blob(n))
    for n, h in m["files"].items():
        with open(os.path.join(app, n), "rb") as f:
            if update.sha(f.read()) != h: sys.exit(f"{n} 与 version.json 不一致，请先运行 release.py")
    run(os.path.join(out, NAME + ".exe"), "--selfcheck")

    dist = os.path.join(HERE, "dist"); os.makedirs(dist, exist_ok=True)
    z = os.path.join(dist, f"XJ-DesktopLyrics-{v}-portable.zip"); setup = os.path.join(dist, f"XJ-DesktopLyrics-{v}-setup.exe")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as f:
        for d, _, names in os.walk(out):
            for n in names:
                if "__pycache__" in d: continue
                p = os.path.join(d, n); f.write(p, os.path.join(NAME, os.path.relpath(p, out)))
    shutil.rmtree(os.path.join(app, "__pycache__"), ignore_errors=True)
    run(nsis(), "/V2", "/INPUTCHARSET", "UTF8", f"/DVERSION={v}", f"/DSRC={out}", f"/DOUT={setup}", os.path.join(HERE, "installer.nsi"))
    for p in (z, setup): print(os.path.basename(p), round(os.path.getsize(p) / 1e6, 1), "MB", flush=True)
    with open(os.path.join(dist, "SHA256.txt"), "w", encoding="utf-8") as f:
        for p in (z, setup): f.write(f"{update.sha(open(p, 'rb').read())}  {os.path.basename(p)}\n")


if __name__ == "__main__":
    main()
