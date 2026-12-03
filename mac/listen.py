# -*- coding: utf-8 -*-
"""小金桌面歌词 Mac 版 - 取得播放器正在放的声音（系统的 ScreenCaptureKit，需要「屏幕录制」权限），交给 align.py 校准。
只录播放器的声音，不录麦克风和画面；声音只在内存里，算完就丢。校准记录只有结果和强弱曲线，还原不出声音。"""
import json, os, threading, time
import numpy as np
import objc, CoreMedia, Quartz, ScreenCaptureKit as SCK
from Foundation import NSObject
import align, players, watch

BOX = os.path.join(watch.DATA, "calibrate")


def host(): return time.clock_gettime(time.CLOCK_UPTIME_RAW)  # 与声音的时间戳同一个时钟


class Sink(NSObject, protocols=[objc.protocolNamed("SCStreamOutput")]):
    def stream_didOutputSampleBuffer_ofType_(self, stream, buf, kind):
        if kind != SCK.SCStreamOutputTypeAudio: return
        try:
            block = CoreMedia.CMSampleBufferGetDataBuffer(buf)
            if block is None: return
            err, data = CoreMedia.CMBlockBufferCopyDataBytes(block, 0, CoreMedia.CMBlockBufferGetDataLength(block), None)
            if err: return
            n = CoreMedia.CMSampleBufferGetNumSamples(buf); x = np.frombuffer(bytes(data), np.float32); x = x[:len(x) // n * n].reshape(-1, n)
            self.parts.append((CoreMedia.CMTimeGetSeconds(CoreMedia.CMSampleBufferGetPresentationTimeStamp(buf)), x[[0, -1]]))
        except Exception as e: self.error = repr(e)


class Tap:
    """录一个程序的声音；whole=True 时录全部系统声音。"""
    def __init__(self, source, whole=False):
        content = self.wait(lambda done: SCK.SCShareableContent.getShareableContentWithCompletionHandler_(done))
        apps = [a for a in content.applications() if players.identify(a.bundleIdentifier()) == source]
        if not apps: whole = True
        show = content.displays()[0]
        f = SCK.SCContentFilter.alloc()
        f = f.initWithDisplay_excludingWindows_(show, []) if whole else f.initWithDisplay_includingApplications_exceptingWindows_(show, apps, [])
        c = SCK.SCStreamConfiguration.alloc().init(); c.setWidth_(2); c.setHeight_(2); c.setMinimumFrameInterval_(CoreMedia.CMTimeMake(1, 1))
        c.setCapturesAudio_(True); c.setExcludesCurrentProcessAudio_(True); c.setSampleRate_(align.RATE); c.setChannelCount_(2)
        self.sink = Sink.alloc().init(); self.sink.parts = []; self.sink.error = None
        self.stream = SCK.SCStream.alloc().initWithFilter_configuration_delegate_(f, c, None)
        ok, err = self.stream.addStreamOutput_type_sampleHandlerQueue_error_(self.sink, SCK.SCStreamOutputTypeAudio, None, None)
        if not ok: raise OSError(str(err))
        self.wait(lambda done: self.stream.startCaptureWithCompletionHandler_(lambda e: done(None, e)))

    @staticmethod
    def wait(call, limit=10):
        got, ev = [], threading.Event()
        def done(value, err): got.append((value, err)); ev.set()
        call(done)
        if not ev.wait(limit): raise OSError("系统没有响应")
        if got[0][1] is not None: raise OSError(str(got[0][1].localizedDescription()))
        return got[0][0]

    def pcm(self):
        """(第一个采样的时刻, 双声道数据)；中间漏掉的补静音，保证时间不错位。"""
        if self.sink.error: raise OSError(self.sink.error)
        parts = list(self.sink.parts)
        if not parts: return 0.0, np.zeros((2, 0), np.float32)
        t0 = parts[0][0]; at = [int(round((t - t0) * align.RATE)) for t, _ in parts]
        out = np.zeros((2, max(a + x.shape[1] for a, (_, x) in zip(at, parts))), np.float32)
        for a, (_, x) in zip(at, parts):
            if a >= 0: out[:, a:a + x.shape[1]] = x
        return t0, out

    def close(self):
        self.stream.stopCaptureWithCompletionHandler_(lambda e: None); self.sink.parts = []


class Aligner:
    """每次播放器上报新进度（切歌、拖动、恢复播放）后听一段，有把握才调整。"""
    FIRST, STEP, LIMIT, TRIES = 15, 5, 75, 3

    def __init__(self, window): self.w = window; self.text = ""; self.tries = {}; self.whole = False

    def start(self): threading.Thread(target=self.loop, daemon=True).start()

    def ready(self):
        p = self.w.player
        return self.w.cfg["auto_align"] and isinstance(self.w.lines, list) and p.playing and p.steady and not p.aligned

    def loop(self):
        while True:
            time.sleep(1)
            p = self.w.player
            if not self.w.cfg["auto_align"]: self.text = ""; continue
            if not self.ready() or self.tries.get(p.turn, 0) >= self.TRIES: continue
            if not Quartz.CGPreflightScreenCaptureAccess(): self.text = "没有「屏幕录制」权限，授权后请重新打开本软件"; continue
            self.tries = {p.turn: self.tries.get(p.turn, 0) + 1}
            try:
                with objc.autorelease_pool(): self.hear()
            except Exception as e: self.text = f"听音校准失败：{e}"; print("align:", repr(e)); time.sleep(10)

    def hear(self):
        p, lines, turn = self.w.player, self.w.lines, self.w.player.turn
        self.text = "正在听音校准…"; tap = Tap(p.source, self.whole); begin = time.monotonic(); due = self.FIRST
        try:
            while True:
                time.sleep(0.5); spent = time.monotonic() - begin
                if p.turn != turn or self.w.lines is not lines or not self.ready(): self.text = ""; return  # 切歌或拖动了，重新来
                if spent < due: continue
                due += self.STEP; t0, pcm = tap.pcm()
                if pcm.shape[1] < align.RATE * 8 or np.abs(pcm).max() < 1e-4:
                    self.whole = not self.whole; self.text = "没有听到播放器的声音"; self.note(p, None, self.text, None); return
                at = p.raw() - (host() - t0); rise, voice = align.features(pcm); fix, info = align.estimate(rise, voice, at, lines)
                last = spent >= self.LIMIT
                if fix is not None or last: self.note(p, fix, f"{spent:.0f} 秒 {info}", (rise, voice, at, lines))
                if fix is not None:
                    if p.tune(fix, turn): self.text = f"已校准，这次调整 {fix:+.2f} 秒"
                    return
                if last: self.text = "这一段听不准，没有调整"; return
        finally: tap.close()

    def note(self, p, fix, info, data):
        """校准记录，用来排查问题，只留最近的。"""
        try:
            os.makedirs(BOX, exist_ok=True); stamp = time.strftime("%m%d-%H%M%S")
            row = dict(time=stamp, title=p.title, artist=p.artist, source=p.source, fix=fix, info=info, report=p.report, base=p.base, lead=self.w.cfg["align_lead"])
            log = os.path.join(BOX, "log.txt"); old = open(log, encoding="utf-8").read().splitlines()[-300:] if os.path.exists(log) else []
            with open(log, "w", encoding="utf-8") as f: f.write("\n".join([*old, json.dumps(row, ensure_ascii=False)]) + "\n")
            if data:
                rise, voice, at, lines = data
                np.savez_compressed(os.path.join(BOX, stamp + ".npz"), rise=rise.astype(np.float32), voice=voice.astype(np.float32), at=at, starts=align.starts(lines))
                for n in sorted(x for x in os.listdir(BOX) if x.endswith(".npz"))[:-20]: os.remove(os.path.join(BOX, n))
        except OSError as e: print("align:", e)
