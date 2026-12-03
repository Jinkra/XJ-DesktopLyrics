# -*- coding: utf-8 -*-
"""听音校准的真实测试（会放出声音，只在 GitHub 的 Mac 上运行）：python mac/hear_test.py 结果文件夹 软件.app
假播放器真的放一段人声加伴奏，软件按平时的流程读取进度、录音、校准，再与播放器自己的进度比较。"""
import json, os, plistlib, subprocess, sys, tempfile, time, wave
OUT, APP = (os.path.abspath(x) for x in sys.argv[1:3]); sys.argv = sys.argv[:1]; os.makedirs(OUT, exist_ok=True)
TMP = tempfile.mkdtemp(); os.environ["HOME"] = TMP; sys.dont_write_bytecode = True
MAC = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, MAC)
import numpy as np
SR = 44100; R = np.random.default_rng(11); bad = 0


def say(*a): print(*a, flush=True); print(*a, file=open(os.path.join(OUT, "hear.txt"), "a", encoding="utf-8"))


def voice(text, name):
    p = os.path.join(TMP, "v"); subprocess.run(["say", *(["-v", name] if name else []), "-o", p + ".aiff", text], check=True)
    subprocess.run(["afconvert", "-f", "WAVE", "-d", f"LEI16@{SR}", "-c", "1", p + ".aiff", p + ".wav"], check=True)
    with wave.open(p + ".wav") as w: x = np.frombuffer(w.readframes(w.getnframes()), np.int16) / 32768
    loud = np.abs(x) > 0.05 * np.abs(x).max(); i = np.flatnonzero(loud); return x[i[0]:i[-1]] if len(x) and x.any() else x[:0]


def song():
    """人声在中间，鼓在固定节拍上，和弦分在左右。返回 (文件, 歌词)。"""
    rows = [l.split("#")[0].rsplit(None, 1) for l in subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout.splitlines()]
    zh = list("春风吹过山河你我看花开落天明月光照"); en = "sun moon day night love star blue rain time home light dream road song heart sky".split()
    picks = [(n, zh) for n, c in rows if c == "zh_CN"] + [(n, en) for n in ("Samantha", "Alex", "Daniel", "Fred", "Albert", "Kathy", "")]
    for name, texts in picks:  # 列出来的语音不一定装了
        try: clips = [voice(t, name) for t in texts]
        except subprocess.CalledProcessError: continue
        if all(len(c) > SR * 0.05 for c in clips): break
    else: say("失败 | 没有能用的语音"); os._exit(1)
    say("人声", name or "系统默认"); n = SR * 110; mid, l, r = np.zeros(n), np.zeros(n), np.zeros(n)
    lines, t = [], 4.0
    while t < 104:
        words = []
        for _ in range(int(R.integers(6, 11))):
            k = int(R.integers(len(clips))); d = float(R.choice([0.25, 0.25, 0.5, 0.5, 0.75])) + float(R.normal(0, 0.02)); x = clips[k][:int(d * SR)].copy()
            x[-400:] *= np.linspace(1, 0, 400); i = int(t * SR); mid[i:i + len(x)] += x * 0.6; words.append((t, d, texts[k])); t += d
        lines.append(dict(t=words[0][0], end=t, text="".join(w[2] for w in words), words=words, trans="")); t += float(R.uniform(0.4, 1.6))
    k = np.arange(int(SR * 0.2)) / SR
    for j, b in enumerate(np.arange(0.0, 109, 0.5)):
        i = int(b * SR); mid[i:i + len(k)] += 0.25 * np.sin(2 * np.pi * 70 * k) * np.exp(-k * 18); h = R.normal(size=len(k)) * np.exp(-k * 60) * 0.08; l[i:i + len(k)] += h; r[i:i + len(k)] += h * 0.4
    tt = np.arange(n) / SR
    for f, a, b in ((220, 1, .3), (277, .3, 1), (330, .8, .5)): s = 0.05 * np.sin(2 * np.pi * f * tt); l += s * a; r += s * b
    x = np.stack([mid + l, mid + r], 1); x = x / np.abs(x).max() * 0.8; p = os.path.join(TMP, "song.wav")
    with wave.open(p, "wb") as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((x * 32767).astype("<i2").tobytes())
    return p, lines


def player():
    app = os.path.join(TMP, "QQMusic.app", "Contents"); exe = os.path.join(app, "MacOS", "QQMusic"); os.makedirs(os.path.dirname(exe))
    with open(os.path.join(app, "Info.plist"), "wb") as f: plistlib.dump(dict(CFBundleIdentifier="com.tencent.QQMusicMac", CFBundleExecutable="QQMusic", CFBundleName="QQMusic", CFBundlePackageType="APPL"), f)
    subprocess.run(["clang", "-fobjc-arc", os.path.join(MAC, "fakeqq.m"), "-o", exe, *sum((["-framework", x] for x in ("AppKit", "AVFoundation", "MediaPlayer")), [])], check=True)
    subprocess.run(["codesign", "--force", "--sign", "-", os.path.dirname(app)], check=True); return os.path.dirname(app)


def play(app, *a): subprocess.run(["open", "-n", app, "--args", *map(str, a)], check=True)


def stop(): subprocess.run(["pkill", "-x", "QQMusic"]); time.sleep(2)


import main as M
import Quartz
say("屏幕录制权限", bool(Quartz.CGPreflightScreenCaptureAccess())); wav, lines = song(); fake = player(); pos = os.path.join(TMP, "pos.txt")


class Window:
    def __init__(self, p): self.player, self.lines, self.cfg = p, lines, dict(auto_align=True, align_lead={})


p = M.Player(); w = Window(p); p.leads = w.cfg["align_lead"]; a = M.listen.Aligner(w); a.start()


def truth():
    t, x = map(float, open(pos).read().split("\n")[-2].split()); return x + M.listen.host() - t


for name, start, report in (("只报整秒，实际多 0.9 秒", 10.9, 10), ("上报慢了 1.3 秒", 20.3, 19), ("上报快了 0.8 秒", 15.2, 16), ("从头播放", 0, 0)):
    turn = p.turn; play(fake, wav, start, report, "测试" + name, "测试", 110, pos); begin = time.time(); first = None
    while time.time() - begin < 80:
        time.sleep(0.5)
        if p.turn == turn: continue  # 还是上一首
        if first is None and p.steady and time.time() - begin > 4: first = p.raw() - truth()
        if p.aligned: break
    if first is None:  # 分清是系统没有给，还是软件没有读到
        q = subprocess.Popen(["/usr/bin/osascript", "-l", "JavaScript", M.Player.SCRIPT], stdout=subprocess.PIPE, stderr=subprocess.PIPE); time.sleep(3); q.kill(); o, e = q.communicate()
        say("重新读取：", o.decode()[-400:], e.decode()[-300:], "| 播放器进程", subprocess.run(["pgrep", "-lx", "QQMusic"], capture_output=True, text=True).stdout, "| 进度", open(pos).read()[-40:] if os.path.exists(pos) else "无")
    if not (p.source == "qq" and first is not None): say("失败", name, "没有读到播放进度", p.source, p.title, a.text); bad += 1; stop(); continue
    time.sleep(1); err = p.raw() - truth(); ok = p.aligned and abs(err) < 0.12; bad += not ok
    say("通过" if ok else "失败", "|", name, f"| 校准前 {first:+.2f} 秒，校准后 {err:+.2f} 秒，用时 {time.time() - begin:.0f} 秒 | {a.text}"); stop()
log = os.path.join(M.listen.BOX, "log.txt"); say(open(log, encoding="utf-8").read() if os.path.exists(log) else "没有校准记录")
w.cfg["auto_align"] = False

# 安装包里的软件：按真实歌名显示歌词，截下整个屏幕
data = os.path.join(TMP, "Library/Application Support/XJDesktopLyrics"); os.makedirs(data, exist_ok=True)
with open(os.path.join(data, "config.json"), "w") as f: json.dump({"follow_app": False, "auto_update": False, "rev": 2}, f)
play(fake, wav, 30, 30, "晴天", "周杰伦", 269, pos)
q = subprocess.Popen([os.path.join(APP, "Contents/MacOS", os.path.basename(APP)[:-4])], stdout=open(os.path.join(OUT, "app.txt"), "w"), stderr=subprocess.STDOUT)
for i in (1, 2): time.sleep(12); subprocess.run(["screencapture", "-x", os.path.join(OUT, f"screen-{i}.png")])
ok = q.poll() is None; bad += not ok; say("通过" if ok else "失败", "| 安装包里的软件播放时运行正常"); q.kill(); stop()
say("失败", bad, "项"); os._exit(bool(bad))
