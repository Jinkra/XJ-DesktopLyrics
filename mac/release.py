# -*- coding: utf-8 -*-
"""生成 Mac 版的更新清单 mac/version.json。由根目录的 release.py 调用，版本号与 Windows 版相同。
校验值取自 git 暂存区，与 GitHub 上下载到的内容逐字节一致。"""
import hashlib, json, os, re, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); OUT = os.path.join(ROOT, "mac", "version.json")
SHARED = ("adapt.py", "glyphs.py", "icon.ico", "icons.py", "lyric.py", "players.py", "qrc.py", "settings.py", "sources.py", "update.py", "watch.py")
OWN = ("mac/align.py", "mac/compat.py", "mac/icons.ttf", "mac/listen.py", "mac/main.py", "mac/nowplaying.js")


def git(*a): return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, check=True).stdout


def manifest(version, notes, date, blob=lambda n: git("show", f":{n}")):
    """默认取 git 暂存区里的文件。"""
    with open(os.path.join(ROOT, "mac", "launcher.py"), encoding="utf-8") as f: runtime = int(re.search(r"^RUNTIME = (\d+)", f.read(), re.M).group(1))
    files = {n: hashlib.sha256(blob(n)).hexdigest() for n in sorted(SHARED + OWN)}
    return {"version": version, "date": date, "notes": notes, "runtime": runtime, "files": files}
