# -*- coding: utf-8 -*-
"""小金桌面歌词 Mac 版 - 听音校准：听播放器正在放的声音，和歌词每个字的时间比对，算出歌词快慢。
只在内存里计算，不保存、不上传声音。没有把握时不做任何调整。"""
import numpy as np

RATE, HOP, WIN = 16000, 160, 1024  # 每 10 毫秒一个点
REACH = 2.0  # 最多调整这么多秒


def features(pcm):
    """pcm: (2, n) 双声道。返回 (起音强度, 人声能量)，每 10 毫秒一个值。人声一般在正中间，左右不同的部分是伴奏。"""
    n = (pcm.shape[1] - WIN) // HOP + 1
    if n < 10: return np.zeros(0), np.zeros(0)
    idx = np.arange(WIN)[None, :] + HOP * np.arange(n)[:, None]; w = np.hanning(WIN); k = np.arange(WIN // 2 + 1) * RATE / WIN
    band = (k >= 220) & (k <= 4200); mid, side = (pcm[0] + pcm[1]) / 2, (pcm[0] - pcm[1]) / 2
    spec = lambda x: np.concatenate([np.abs(np.fft.rfft(x[idx[i:i + 500]] * w, axis=1))[:, band] for i in range(0, n, 500)])
    v = np.maximum(0, spec(mid) - spec(side)); v = np.log1p(20 * v / (np.percentile(v, 95) + 1e-9))
    rise = np.zeros(n); rise[3:] = np.maximum(0, v[3:] - v[:-3]).sum(1)
    return flat(rise), v.mean(1)


def flat(x, size=100):
    """减去附近的平均值，再归一化：响的段落和轻的段落同样重要。"""
    box = np.ones(size) / size; m = np.convolve(x, box, "same"); s = np.sqrt(np.convolve((x - m) ** 2, box, "same")) + x.std() * 0.2 + 1e-9
    return np.clip((x - m) / s, -1, 4)


def smooth(x, sd):
    r = int(sd * 4); g = np.exp(-0.5 * (np.arange(-r, r + 1) / sd) ** 2); return np.convolve(x, g / g.sum(), "same")


def starts(lines):
    """歌词里每个字的起点和权重；停顿之后的第一个字最容易听出来。"""
    out, end = [], -9.0
    for l in lines:
        for s, d, t in l["words"] or [(l["t"], max(0.3, l["end"] - l["t"]), l["text"])]:
            if t.strip(): out.append((s, s + d, 2.0 if s - end > 0.6 else 1.0)); end = s + d
    return np.array(out).reshape(-1, 3)


def curve(rise, voice, at, words):
    """每个候选偏差的得分。at：第一个点对应的歌词时间。"""
    shifts = np.arange(-REACH, REACH + 0.001, 0.01); t = at + WIN / 2 / RATE  # 窗口中心
    i = np.round((words[:, 0][None, :] - shifts[:, None] - t) * RATE / HOP).astype(int); ok = (i >= 0) & (i < len(rise))
    got = np.where(ok, rise[np.clip(i, 0, len(rise) - 1)], 0) * words[:, 2]
    on = got.sum(1) / np.sqrt(np.maximum(1, (ok * words[:, 2] ** 2).sum(1)))
    grid = np.zeros(len(rise) + 800); g0 = t - 4  # 人声有无，与歌词有无字对照
    for s, e, _ in words:
        a, b = (int(round((x - g0) * RATE / HOP)) for x in (s, e)); grid[max(0, a):max(0, b)] = 1
    v = voice - voice.mean(); v /= v.std() + 1e-9; act = np.zeros(len(shifts)); step = np.round(shifts * RATE / HOP).astype(int) + 400
    if 0.05 < grid[400:400 + len(v)].mean() < 0.95:
        act = np.array([np.mean(v * grid[s:s + len(v)]) for s in step]); act = act * np.sqrt(len(v) / 100)
    return shifts, on + act * 0.5


def peak(shifts, c):
    """(最佳偏差, 比其他位置突出多少)。"""
    i = int(c.argmax()); far = np.abs(shifts - shifts[i]) > 0.15
    return shifts[i], (c[i] - c[far].max()) / (c.std() + 1e-9)


def estimate(rise, voice, at, lines):
    """返回 (偏差秒数或 None, 说明)。偏差为正表示歌词慢了。整段与前后两半各自算出的结果都一致才采用。"""
    n = len(rise); dur = n * HOP / RATE; w = starts(lines)
    w = w[(w[:, 0] > at - REACH) & (w[:, 0] < at + dur + REACH)]
    if len(w) < 16: return None, f"这一段歌词太少（{len(w)}）"
    rise = smooth(rise, 2.5); shifts, c = curve(rise, voice, at, w); best, lead = peak(shifts, c); half = n // 2; parts = []
    cut = np.median(w[:, 0]); half = int(np.clip((cut - at) * RATE / HOP, n * 0.3, n * 0.7)); cut = at + half * HOP / RATE
    for a, b, ww in ((0, half, w[w[:, 0] < cut]), (half, n, w[w[:, 0] >= cut])):
        if len(ww) < 7: return None, "前后两段不够比较"
        parts.append(peak(*curve(rise[a:b], voice[a:b], at + a * HOP / RATE, ww))[0])
    info = f"整段 {best:+.2f} 前半 {parts[0]:+.2f} 后半 {parts[1]:+.2f} 突出 {lead:.2f} 字数 {len(w)}"
    good = lead > 0.5 and all(abs(p - best) <= 0.08 for p in parts) and abs(best) < REACH - 0.1
    return (float(best) if good else None), info
