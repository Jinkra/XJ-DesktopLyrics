# -*- coding: utf-8 -*-
"""Mac 真机自测：python mac/smoke.py 结果文件夹 [.app 路径]
逐项检查并写出 report.txt 和截图。使用临时的用户文件夹，不改动个人设置，不添加启动项，不控制播放器。"""
import json, os, platform, shutil, subprocess, sys, tempfile, time, traceback
OUT = os.path.abspath(sys.argv[1]); APP = os.path.abspath(sys.argv[2]) if len(sys.argv) > 2 else None
os.makedirs(OUT, exist_ok=True); log = open(os.path.join(OUT, "report.txt"), "w", encoding="utf-8"); bad = 0
HOME = tempfile.mkdtemp(); os.environ["HOME"] = HOME; sys.dont_write_bytecode = True; sys.argv = sys.argv[:1]
MAC = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, MAC)


def say(*a): s = " ".join(map(str, a)); print(s, flush=True); log.write(s + "\n"); log.flush()


def check(name, fn):
    global bad
    try: r = fn(); ok = r is not False
    except BaseException: r, ok = traceback.format_exc(), False
    bad += not ok; say("通过" if ok else "失败", "|", name, "|", r if r not in (True, False, None) else "")


say("macOS", platform.mac_ver()[0], platform.machine(), "Python", platform.python_version())


def launch():
    """用临时用户文件夹启动打包好的软件，10 秒内不退出、没有错误日志才算通过。"""
    data = os.path.join(HOME, "Library/Application Support/XJDesktopLyrics"); os.makedirs(data, exist_ok=True)
    with open(os.path.join(data, "config.json"), "w") as f: json.dump({"follow_app": False, "auto_update": False, "rev": 2}, f)
    exe = os.path.join(APP, "Contents/MacOS", os.path.basename(APP)[:-4]); err = os.path.join(OUT, "app-output.txt")
    with open(err, "w") as f:
        p = subprocess.Popen([exe], stdout=f, stderr=f); time.sleep(10); code = p.poll()
        again = subprocess.run([exe], stdout=f, stderr=f, timeout=30).returncode if code is None else None  # 第二个应自动退出
        p.kill(); p.wait()
    e = os.path.join(data, "error.log")
    if os.path.exists(e): raise RuntimeError(open(e, encoding="utf-8").read())
    if code is not None: raise RuntimeError(f"提前退出，代码 {code}")
    assert again == 0, f"重复启动返回 {again}"
    assert os.path.exists(os.path.join(data, "app", "mac", "main.py"))
    import fonts; lack = [n for n, v in fonts.FILES.items() if not fonts.good(os.path.join(APP, "Contents", "Resources", "fonts", n), v[2])]
    assert not lack, f"软件里缺少字体：{lack}"
    subprocess.run(["codesign", "--verify", "--deep", "--strict", APP], check=True)  # 运行后签名仍完整
    return "运行 10 秒正常，重复启动自动退出，签名完整"


if APP: check("启动打包好的软件", launch)
state = {}


def load():
    import main; state["m"] = main
check("载入软件", load); M = state.get("m")
if M:
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QFontDatabase, QFontInfo
    import AppKit, Quartz
    app = QApplication([]); app.setStyle("Fusion"); app.setQuitOnLastWindowClosed(False)
    AppKit.NSApplication.sharedApplication().setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)

    def spin(s):
        end = time.time() + s
        while time.time() < end: app.processEvents(); time.sleep(0.01)

    def media():
        p = subprocess.Popen(["/usr/bin/osascript", "-l", "JavaScript", M.Player.SCRIPT], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        time.sleep(4); p.kill(); out, err = p.communicate(); rows = [json.loads(x) for x in out.decode().splitlines() if x.endswith("}")]
        assert len(rows) > 3, (len(rows), err.decode()); assert not rows[-1].get("error"), rows[-1]
        a, b = rows[0], rows[-1]
        return f"{len(rows)} 行；首行 {json.dumps(a, ensure_ascii=False)}；末行 {json.dumps(b, ensure_ascii=False)}" + ("" if b.get("title") else "（当前没有播放任何内容）")
    check("读取系统正在播放", media)
    check("识别运行中的播放器", lambda: str(sorted(M.watch.running())))
    check("系统程序路径读取", lambda: f"{len(M.compat.paths())} 个" if len(M.compat.paths()) > 20 else False)

    def fonts():
        M.load_fonts(); assert QFontInfo(M.icon_font(16)).family() == M.ICON_FONT, QFontInfo(M.icon_font(16)).family()
        assert QFontDatabase.hasFamily("PingFang SC"), "没有苹方"; miss = [n for n, (f, _) in M.BUNDLED.items() if any(t["font"] == n for t in M.lyric.THEMES.values()) and not QFontDatabase.hasFamily(n)]
        assert not miss, f"内置字体没有载入：{miss}"; M.lyric.resolve_fonts()
        return "；".join(f"{t['name']}={t['font']}" for t in M.lyric.THEMES.values())
    check("字体", fonts)

    def shapes():
        """歌词用的是字形轮廓，不是普通文字绘制：确认每个主题真的用了自己的字体。"""
        from PySide6.QtGui import QFont, QPainterPath, QRawFont; from PySide6.QtCore import QPointF; G = M.glyphs; lost = []
        for n in ("PingFang SC", "PingFang TC", "Hiragino Sans GB", "Heiti SC", "STHeiti", "Songti SC", "Kaiti SC", "Yuanti SC"):
            f = G.make_font(n, QFont.Bold); p = QPainterPath(); p.addText(QPointF(0, 0), f, "句"); r = G.Face.get(n).raw; g = r.glyphIndexesForString("句")
            say("  字体", n, QFontDatabase.hasFamily(n), "| 实际", QFontInfo(f).family(), r.familyName(), r.styleName(), "| 支持", r.supportsCharacter(ord("句")), list(g),
                "| 轮廓点", [r.pathForGlyph(x).elementCount() for x in g], p.elementCount(), "| 采用", G.Face.get(n).has("句"))
        for t in M.lyric.THEMES.values():
            for wt in (QFont.Normal, QFont.DemiBold, QFont.Bold):
                got = {c: G.Kit.get(t["font"], wt).pick(c).font.family() for c in "下句歌词风我"}
                if set(got.values()) != {t["font"]}: lost.append((t["name"], t["font"], int(wt), got))
        pix = next((t["font"] for t in M.lyric.THEMES.values() if "Pixel" in t["font"]), None)
        def outline(n): p = QPainterPath(); p.addText(QPointF(0, 0), G.make_font(n, QFont.Bold), "句歌"); return p.elementCount(), round(p.boundingRect().width(), 1)
        same = sorted({t["name"] for t in M.lyric.THEMES.values() if pix and t["font"] != pix and outline(t["font"]) == outline(pix)})
        assert not lost and not same, f"换了字体 {lost[:6]}；画成像素字 {same}"
    check("歌词字形", shapes)

    def window():
        cfg = dict(M.lyric.DEFAULT_CFG, over={}, song_offsets={}); M.lyric.save_cfg = lambda c: None
        M.lyric.fetch_lyrics = lambda *a: [dict(t=0, end=12, text="这是一句测试歌词 Summer Night", words=[], trans="这里是翻译"),
                                           dict(t=12, end=99, text="下一句歌词", words=[], trans="")]
        p = M.Player(start=False); state["p"] = p
        p.feed(dict(app="com.tencent.QQMusicMac", title="测试歌曲", artist="测试", duration=200, elapsed=5, stamp=time.time(), playing=True))
        w = M.lyric.window = state["w"] = M.LyricWindow(p, cfg); M.lyric.menu = M.lyric.build_menu(w, cfg); M.lyric.tray = M.Tray()
        w.show(); spin(1.5); n = M.ns_window(w.winId())
        info = dict(level=n.level(), spaces=n.collectionBehavior(), hides=bool(n.hidesOnDeactivate()), through=bool(n.ignoresMouseEvents()), size=(w.width(), w.height()))
        assert info["level"] == AppKit.NSStatusWindowLevel and info["spaces"] == M.SPACES and not info["hides"], info
        M.set_click_through(w.winId(), False); a = n.ignoresMouseEvents(); M.set_click_through(w.winId(), True); b = n.ignoresMouseEvents()
        assert not a and b, (a, b); assert w.isVisible() and n.isVisible(); return str(info)
    check("歌词窗口置顶、全空间显示、鼠标穿透", window)

    def steady():
        p = M.Player(start=False); t = time.time(); d = dict(app="com.tencent.QQMusicMac", title="a", artist="b", duration=200, elapsed=20.25, stamp=t - 10, playing=True)
        p.feed(d); p.feed({}); time.sleep(0.6); p.feed(d); a = p.now() - (time.time() - t) - 30.25
        p.feed({**d, "playing": False}); time.sleep(0.6); p.feed(d); b = p.now() - (time.time() - t) - 30.25
        assert abs(a) < 0.1 and abs(b) < 0.1, (a, b)
        assert AppKit.NSProcessInfo.processInfo().beginActivityWithOptions_reason_(AppKit.NSActivityUserInitiatedAllowingIdleSystemSleep, "测试")
        return f"误差 {a:.2f} / {b:.2f} 秒"
    check("漏读后进度不变慢", steady)

    def hearing():
        """用合成的节奏验证算法；有权限时再真的录 3 秒，确认录音接口能用。"""
        import numpy as np; A = M.listen.align; r = np.random.default_rng(3); at = np.cumsum(r.uniform(0.18, 0.7, 60)); x = r.normal(size=(2, A.RATE * 25)) * 0.003
        for s in at[at < 24]: i = int(s * A.RATE); k = np.arange(2000) / A.RATE; x[:, i:i + 2000] += np.sin(2 * np.pi * 600 * k) * np.exp(-k * 25)
        fix, info = A.estimate(*A.features(x), -0.4, [dict(t=s, end=s + 0.15, text="字", words=[(s, 0.15, "字")]) for s in at])
        assert fix is not None and abs(fix - 0.4) < 0.08, (fix, info)
        if not Quartz.CGPreflightScreenCaptureAccess(): return f"算法正常（{fix:+.2f}）；没有屏幕录制权限，跳过真实录音"
        tap = M.listen.Tap("qq"); time.sleep(3); t0, pcm = tap.pcm(); late = M.listen.host() - t0; tap.close()
        assert pcm.shape[1] > A.RATE * 1.5 and 1.5 < late < 8, (pcm.shape, late); return f"算法正常；录到 {pcm.shape[1] / A.RATE:.1f} 秒，音量 {np.abs(pcm).max():.3f}，起点在 {late:.1f} 秒前"
    check("听音校准", hearing)

    def shots():
        w = state["w"]; w.update_hit = lambda: None; w.hover = True; spin(0.3); w.grab().save(os.path.join(OUT, "lyric.png"))
        for d in ("left", "right", "top", "float"): w.set_dock(d); spin(0.7); w.grab().save(os.path.join(OUT, f"dock-{d}.png"))
        assert w.dock == "float"
        M.lyric.open_settings(); s = M.lyric.settings_win; spin(0.5); assert s.isVisible()
        for i, b in enumerate(s.nav): s.go(i); spin(0.3); s.grab().save(os.path.join(OUT, f"settings-{i}.png"))
        M.lyric.menu.popup(s.geometry().center()); spin(0.4); M.lyric.menu.grab().save(os.path.join(OUT, "menu.png")); M.lyric.menu.hide(); s.hide()
    check("停靠切换、设置窗口、菜单", shots)

    def colour():
        if not Quartz.CGPreflightScreenCaptureAccess(): return "没有屏幕录制权限，跳过（不会弹出申请）"
        w = state["w"]; M.lyric.u32.GetWindowRect(M.ctypes.c_void_p(int(w.winId())), M.ctypes.byref(M.lyric.wintypes.RECT()))
        d = w.devicePixelRatioF(); px = M.sample(round(w.x() * d), round(w.y() * d), round(w.width() * d), round(w.height() * d))
        return str((len(px), M.adapt.analyse(px))) if px else False
    check("自动变色取样", colour)

    def agent():
        M.watch.autostart(True); p = subprocess.run(["plutil", "-lint", M.compat.AGENT], capture_output=True, text=True); M.watch.autostart(False)
        assert p.returncode == 0 and not os.path.exists(M.compat.AGENT); assert M.compat.AGENT.startswith(HOME); return "临时文件夹内"
    check("登录启动项文件", agent)

    def net():
        import sources; r = sources.fetch_lyrics("晴天", "周杰伦", None, "qq", "", 269); return f"{len(r)} 行，来自{r.source}" if r else False
    check("在线查找歌词", net)
    check("测速下载线路", lambda: str(M.update.speed("main", None)) if M.update.speed("main", None) else False)
shutil.rmtree(HOME, ignore_errors=True); say("完成，失败", bad, "项"); log.close(); os._exit(bool(bad))
