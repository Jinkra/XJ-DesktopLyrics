# -*- coding: utf-8 -*-
"""Mac 版打包工具（只给维护者用，需在 Mac 上运行）：生成 .app 和 .dmg，芯片类型与当前 Python 相同。

用法：先 python release.py 版本号 更新说明…，再 python3.12 mac/build.py
加 --dev 直接用当前文件打包测试，不需要 git 和清单；环境变量 XJ_WHEELS 指定离线依赖文件夹。"""
import json, os, platform, plistlib, shutil, subprocess, sys, tempfile
import fonts, release

ROOT = release.ROOT; WORK = os.path.expanduser("~/Library/Caches/XJ-build"); NAME = "小金桌面歌词"
ID = "com.jinkra.xjdesktoplyrics"
NO_STD = {"tkinter", "_tkinter", "turtle", "turtledemo", "idlelib", "lib2to3", "ensurepip", "test", "antigravity", "this", "venv", "pydoc_data"}


def run(*a, **k): print(">", " ".join(map(str, a))[:200], flush=True); subprocess.run(a, check=True, **k)


def fix_coremedia(app):
    """pyobjc 的 Intel 版把 CoreMedia 的函数记成来自 libswiftCoreMedia，实际在系统框架里，不处理会无法启动。
    文件头放不下更长的路径，所以放一个同名的转接库，转到系统框架。"""
    lib = "libswiftCoreMedia.dylib"; fw = os.path.join(app, "Contents", "Frameworks"); folder = os.path.join(fw, "CoreMedia")
    if any("@rpath/" + lib in subprocess.run(["otool", "-L", os.path.join(folder, n)], check=True, capture_output=True, text=True).stdout for n in os.listdir(folder) if n.endswith(".so")):
        run("clang", "-dynamiclib", "-arch", platform.machine(), "-mmacosx-version-min=13.0", "-install_name", "@rpath/" + lib, "-Wl,-reexport_framework,CoreMedia", "-x", "c", "/dev/null", "-o", os.path.join(fw, lib))


def main():
    if sys.platform != "darwin": sys.exit("只能在 Mac 上打包")
    dev = "--dev" in sys.argv; blob = (lambda n: open(os.path.join(ROOT, n), "rb").read()) if dev else (lambda n: release.git("show", f":{n}"))
    if dev:
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f: m = release.manifest(json.load(f)["version"], ["测试版"], "", blob)
    else:
        with open(release.OUT, encoding="utf-8") as f: m = json.load(f)
    v = m["version"]; arch = platform.machine(); os.makedirs(WORK, exist_ok=True)
    venv = os.path.join(WORK, f"venv-{arch}"); py = os.path.join(venv, "bin", "python")
    offline = ["--no-index", "--find-links", os.environ["XJ_WHEELS"]] if os.environ.get("XJ_WHEELS") else []
    if not os.path.exists(py): run(sys.executable, "-m", "venv", venv)
    run(py, "-m", "pip", "install", "-q", "--disable-pip-version-check", *offline, "-r", os.path.join(ROOT, "mac", "requirements.txt"), "pyinstaller")

    seed = os.path.join(WORK, "app"); shutil.rmtree(seed, ignore_errors=True)
    for n, h in m["files"].items():  # 与自动更新下载到的完全一致
        data = blob(n); p = os.path.join(seed, n); os.makedirs(os.path.dirname(p), exist_ok=True)
        if release.hashlib.sha256(data).hexdigest() != h: sys.exit(f"{n} 与 mac/version.json 不一致，请先运行 release.py")
        with open(p, "wb") as f: f.write(data)
    with open(os.path.join(seed, "version.json"), "w", encoding="utf-8") as f: json.dump(m, f, ensure_ascii=False, indent=1)

    iconset = os.path.join(WORK, "icon.iconset"); icns = os.path.join(WORK, "icon.icns")
    shutil.rmtree(iconset, ignore_errors=True); os.makedirs(iconset)
    run(py, "-c", "import sys; sys.path.insert(0, sys.argv[1])\nfrom PySide6.QtGui import QGuiApplication\napp = QGuiApplication([])\nimport icons\n"
        "for s in (16, 32, 128, 256, 512):\n  for k, x in ((1, ''), (2, '@2x')): icons.render(s * k).save(f'{sys.argv[2]}/icon_{s}x{s}{x}.png')",
        ROOT, iconset, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    run("iconutil", "-c", "icns", iconset, "-o", icns)

    # 软件代码不在打包工具的分析范围内：标准库整体带上，第三方库逐个指明
    std = [n for n in sorted(sys.stdlib_module_names) if n not in NO_STD and not n.startswith("_")]
    hidden = std + ["PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets", "requests", "objc", "AppKit", "Foundation", "Quartz", "Quartz.CoreGraphics", "CoreMedia", "ScreenCaptureKit", "numpy",
                    "concurrent.futures.thread", "http.server", "urllib.request", "xml.etree.ElementTree", "ctypes.wintypes", "encodings.idna", "logging.handlers"]
    args = [py, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--onedir", "--noupx", "--name", NAME, "--icon", icns,
            "--osx-bundle-identifier", ID, "--add-data", f"{seed}:app", "--add-data", f"{fonts.fetch()}:fonts", "--distpath", os.path.join(WORK, "dist"),
            "--workpath", os.path.join(WORK, "work"), "--specpath", WORK]
    for h in hidden: args += ["--hidden-import", h]
    for x in NO_STD: args += ["--exclude-module", x]
    run(*args, os.path.join(ROOT, "mac", "launcher.py"), cwd=WORK)

    app = os.path.join(WORK, "dist", NAME + ".app"); plist = os.path.join(app, "Contents", "Info.plist")
    with open(plist, "rb") as f: info = plistlib.load(f)
    info.update(CFBundleShortVersionString=v, CFBundleVersion=v, CFBundleDisplayName=NAME, LSUIElement=True, LSMinimumSystemVersion="13.0",
                NSHighResolutionCapable=True, NSScreenCaptureUsageDescription="用于听音校准歌词和自动变色，内容只在本机计算", CFBundleDevelopmentRegion="zh_CN", NSHumanReadableCopyright="Jinkra")
    info.pop("LSBackgroundOnly", None)
    with open(plist, "wb") as f: plistlib.dump(info, f)
    fix_coremedia(app)
    run("codesign", "--force", "--deep", "--sign", "-", app); run("codesign", "--verify", "--deep", "--strict", app)
    with tempfile.TemporaryDirectory() as t:  # 试运行，用临时副本，避免写进 .app
        shutil.copytree(seed, os.path.join(t, "app"))
        home = os.path.join(t, "home"); os.makedirs(home); err = os.path.join(home, "Library", "Application Support", "XJDesktopLyrics", "error.log")
        try: run(os.path.join(app, "Contents", "MacOS", NAME), "--app", os.path.join(t, "app"), "--selfcheck", env={**os.environ, "HOME": home})
        except subprocess.CalledProcessError:
            if os.path.exists(err): print(open(err, encoding="utf-8").read(), flush=True)
            sys.exit("打包好的软件试运行失败")

    dist = os.path.join(ROOT, "dist"); os.makedirs(dist, exist_ok=True)
    dmg = os.path.join(dist, f"XJ-DesktopLyrics-{v}-mac-{'apple' if arch == 'arm64' else 'intel'}.dmg")
    stage = os.path.join(WORK, "dmg"); shutil.rmtree(stage, ignore_errors=True); os.makedirs(stage)
    run("ditto", app, os.path.join(stage, NAME + ".app")); os.symlink("/Applications", os.path.join(stage, "Applications"))
    tmp = os.path.join(WORK, "out.dmg")  # 先在本机磁盘生成，共享文件夹上不能直接生成
    run("hdiutil", "create", "-volname", NAME, "-srcfolder", stage, "-fs", "HFS+", "-format", "UDZO", "-ov", tmp); shutil.copyfile(tmp, dmg)
    with open(dmg, "rb") as f: digest = release.hashlib.sha256(f.read()).hexdigest()
    with open(dmg + ".sha256", "w", encoding="utf-8") as f: f.write(f"{digest}  {os.path.basename(dmg)}\n")
    print(os.path.basename(dmg), round(os.path.getsize(dmg) / 1e6, 1), "MB")


if __name__ == "__main__":
    main()
