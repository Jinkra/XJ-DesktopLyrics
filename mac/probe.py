# -*- coding: utf-8 -*-
"""诊断播放进度：python mac/probe.py 输出文件。记录播放器向系统上报的内容，并请用户报出播放器上显示的时间作对照。
只读取：不控制播放器，不改设置。歌词缓存只记录文件名和大小。"""
import json, os, subprocess, sys, threading, time
MAC = os.path.dirname(os.path.abspath(__file__)); out = open(sys.argv[1], "w", encoding="utf-8"); lock = threading.Lock()


def put(kind, data):
    with lock: out.write(json.dumps({"t": round(time.time(), 3), "kind": kind, "data": data}, ensure_ascii=False) + "\n"); out.flush()


def listen():
    last = None; p = subprocess.Popen(["/usr/bin/osascript", "-l", "JavaScript", os.path.join(MAC, "nowplaying.js")], stdout=subprocess.PIPE, text=True, encoding="utf-8")
    for row in p.stdout:
        if row != last: last = row; put("report", json.loads(row))


def dump():
    r = subprocess.run(["/usr/bin/osascript", "-l", "JavaScript", os.path.join(MAC, "probe.js")], capture_output=True, text=True); put("dump", r.stdout.strip() or r.stderr)


def step(text, mark=True):
    put("step", text); input(f"\n▶ {text}\n  完成后按回车 ")
    put("done", text); time.sleep(1.5)
    if mark:
        input("  看着播放器的时间，秒数刚跳到一个新数字时立刻按回车 "); at = time.time()
        put("mark", {"at": at, "shown": input("  刚才显示的是多少（例如 1:23）：").strip()})


def caches():
    home = os.path.expanduser("~"); n = 0
    for base in ("Library/Containers/com.tencent.QQMusicMac/Data", "Library/Application Support/QQMusicMac", "Library/Caches/com.tencent.QQMusicMac", "Music/QQMusic"):
        top = os.path.join(home, base)
        try: put("folder", [base, sorted(os.listdir(top))[:60]])
        except OSError as e: put("folder", [base, type(e).__name__]); continue
        for d, _, files in os.walk(top):
            for f in files:
                if (f.lower().endswith((".qrc", ".lrc", ".krc")) or "lyric" in (d + f).lower()) and n < 300:
                    n += 1; s = os.stat(os.path.join(d, f)); put("lyric-file", [os.path.relpath(os.path.join(d, f), home), s.st_size, int(s.st_mtime)])


threading.Thread(target=listen, daemon=True).start(); time.sleep(1)
step("用 QQ 音乐从头播放一首歌词对不准的歌，等它唱过 15 秒"); dump()
step("按暂停，等 3 秒", mark=False); step("继续播放")
step("把进度条拖到歌曲中间"); step("切到下一首，等它唱过 10 秒"); dump()
print("\n正在查找 QQ 音乐的歌词缓存（系统若询问是否允许访问其他 App 的数据，可以允许，也可以拒绝）…"); caches()
put("notes", input("\n哪些歌找不到歌词？写上歌名和歌手，没有就直接回车：").strip()); put("offset", input("歌词一般是快了还是慢了，大约几秒：").strip())
print("\n录制完成。"); out.close(); os._exit(0)
