# -*- coding: utf-8 -*-
"""小金桌面歌词 - 在线歌词：网易云、酷狗（都带逐字和翻译）、LRCLIB。"""
import base64, json, re, zlib
from difflib import SequenceMatcher
import requests

UA = {"User-Agent": "Mozilla/5.0", "Referer": "https://music.163.com/"}
CREDIT = re.compile(r"^[^:：]{1,14}\s*[:：]|^[【（(]?\s*未经.*(许可|授权)")


class Lyrics(list):
    """歌词行列表，附带歌曲时长（秒，未知为 0）和来源。"""
    duration = 0.0; source = ""


# ---------------- 解析 ----------------
def parse_lrc(text):
    out = []
    for line in (text or "").splitlines():
        tags = re.findall(r"\[(\d+):(\d+(?:\.\d+)?)\]", line)
        words = re.sub(r"\[[^\]]*\]", "", line).replace("​", "").replace("\xa0", " ").strip()
        for m, s in tags:
            out.append((round(int(m) * 60 + float(s), 2), words))
    out.sort()
    return out


def parse_yrc(text):
    """网易云逐字：[行起点ms,时长](字起点ms,时长,0)字..."""
    out = []
    for line in (text or "").splitlines():
        m = re.match(r"^\[(\d+),(\d+)\](.*)", line)
        if not m: continue
        words = [(int(a) / 1000, int(b) / 1000, w)
                 for a, b, w in re.findall(r"\((\d+),(\d+),\d+\)([^(]*)", m.group(3))]
        out.append(dict(t=int(m.group(1)) / 1000, end=(int(m.group(1)) + int(m.group(2))) / 1000,
                        text="".join(w for *_, w in words).strip(), words=words))
    return out


def parse_krc(text):
    """酷狗逐字：[行起点ms,时长]<相对行首ms,时长,0>字...；翻译在 language 标签里，与行一一对应。"""
    out, trans = [], []
    m = re.search(r"^\[language:([^\]]+)\]", text, re.M)
    if m:
        try:
            for c in json.loads(base64.b64decode(m.group(1)))["content"]:
                if c.get("type") == 1: trans = ["".join(x).strip() for x in c["lyricContent"]]
        except (ValueError, KeyError, TypeError): pass
    for line in text.splitlines():
        m = re.match(r"^\[(\d+),(\d+)\](.*)", line)
        if not m: continue
        t, d = int(m.group(1)) / 1000, int(m.group(2)) / 1000
        words = [(t + int(a) / 1000, int(b) / 1000, w)
                 for a, b, w in re.findall(r"<(\d+),(\d+),\d+>([^<]*)", m.group(3))]
        n = len(out)
        out.append(dict(t=t, end=t + d, text="".join(w for *_, w in words).strip(), words=words,
                        trans=trans[n] if n < len(trans) else ""))
    return out


def finish(lines):
    """去掉署名行，补上结束时间。"""
    lines = [l for l in lines if l["text"] and not CREDIT.match(l["text"])]
    for i, l in enumerate(lines):
        l.setdefault("trans", "")
        if l["end"] is None: l["end"] = lines[i + 1]["t"] if i + 1 < len(lines) else l["t"] + 5
    return Lyrics(lines) or None


def build_lines(lrc, yrc, tlrc):
    trans = {round(t, 1): w for t, w in parse_lrc(tlrc) if w}
    stamps = parse_lrc(lrc)
    lines = parse_yrc(yrc) or [dict(t=t, end=None, text=w, words=None) for t, w in stamps]
    for l in lines:  # 翻译按时间就近匹配
        best = min(stamps, key=lambda x: abs(x[0] - l["t"]), default=None)
        l["trans"] = trans.get(round(best[0], 1), "") if best and abs(best[0] - l["t"]) < 1.5 else ""
    return finish(lines)


# ---------------- 匹配 ----------------
def norm(s): return re.sub(r"[\W_]+", "", (s or "").lower())
def base(s): return norm(re.sub(r"[(（\[【].*?[)）\]】]|\s(?:feat|ft)\.?\s.*$", "", s or "", flags=re.I))
def people(s): return [x for x in map(norm, re.split(r"[、/&,，;；|]|\s(?:feat|ft)\.?\s", s or "", flags=re.I)) if x]


def score(title, artist, t, a):
    """3 歌名歌手都对；2 去掉括号后对得上，或歌手对、歌名很像（繁简体等）；1 只有歌名完全相同；0 不采用。"""
    same_artist = any(x in y or y in x for x in people(artist) for y in people(a))
    exact = norm(title) == norm(t) != ""
    if same_artist:
        if exact: return 3
        b, c = base(title), base(t)
        if b and (b == c or SequenceMatcher(None, b, c).ratio() >= 0.6): return 2
    return 1 if exact else 0


def get(url, **params): return requests.get(url, params=params, headers=UA, timeout=6).json()


def ne_lyric(song_id):
    d = get("https://music.163.com/api/song/lyric/v1", id=song_id, lv=1, tv=1, yv=1)
    pick = lambda k: (d.get(k) or {}).get("lyric")
    return build_lines(pick("lrc"), pick("yrc"), pick("tlyric"))


def ne_search(q):
    d = get("https://music.163.com/api/search/get", s=q, type=1, limit=10)
    return [(s["name"], "/".join(a["name"] for a in s.get("artists", [])), s.get("duration", 0) / 1000, s["id"])
            for s in (d.get("result") or {}).get("songs", [])]


KRC_KEY = bytes((64, 71, 97, 119, 94, 50, 116, 71, 81, 54, 49, 45, 206, 210, 110, 105))


def kg_search(q):
    d = get("http://mobilecdn.kugou.com/api/v3/search/song", format="json", keyword=q, page=1, pagesize=10)
    return [(s["songname"], s["singername"], s["duration"], (s["hash"], s["duration"]))
            for s in (d.get("data") or {}).get("info") or []]


def kg_lyric(ref):
    c = get("https://krcs.kugou.com/search", ver=1, man="yes", client="mobi", keyword="",
            duration=int(ref[1] * 1000), hash=ref[0]).get("candidates")
    if not c: return None
    d = get("https://lyrics.kugou.com/download", ver=1, client="pc", id=c[0]["id"], accesskey=c[0]["accesskey"],
            fmt="krc", charset="utf8")
    raw = base64.b64decode(d.get("content") or "")[4:]
    text = zlib.decompress(bytes(v ^ KRC_KEY[i % 16] for i, v in enumerate(raw))).decode("utf-8", "replace")
    return finish(parse_krc(text))


def lrclib_search(q):
    return [(s.get("trackName"), s.get("artistName"), s.get("duration") or 0, s.get("syncedLyrics"))
            for s in get("https://lrclib.net/api/search", q=q) if s.get("syncedLyrics")]


SOURCES = (("网易云音乐", ne_search, ne_lyric), ("酷狗音乐", kg_search, kg_lyric),
           ("LRCLIB", lrclib_search, lambda lrc: build_lines(lrc, None, None)))


def fetch_lyrics(title, artist, netease_id=None):
    """已知网易云歌曲 ID 时直接取词；否则按歌名歌手逐个来源查找，先要准确匹配，再接受只有歌名相同的。"""
    if netease_id:
        try:
            got = ne_lyric(netease_id)
            if got: got.source = "网易云音乐"; return got
        except Exception as e: print("163 id:", e)
    q, spare = " ".join([title, *re.split(r"[、/&,;]", artist or "")[:1]]).strip(), []
    for name, search, load in SOURCES:
        try:
            hits = [(score(title, artist, t, a), -i, d, ref) for i, (t, a, d, ref) in enumerate(search(q))]
        except Exception as e:
            print(name, e); continue
        hits.sort(key=lambda h: h[:2], reverse=True)
        spare += [(name, load, d, ref) for s, _, d, ref in hits if s == 1][:1]
        for s, _, d, ref in [h for h in hits if h[0] >= 2][:3]:
            got = attempt(name, load, d, ref, title)
            if got: return got
    for item in spare:
        got = attempt(*item, title)
        if got: return got
    return None


def attempt(name, load, duration, ref, title):
    try: got = load(ref)
    except Exception as e:
        print(name, e); return None
    if not got: return None
    if len(got) > 1 and " - " in got[0]["text"] and base(title) and base(title) in norm(got[0]["text"]):
        del got[0]  # 酷狗首行常是「歌名 - 歌手」
    got.duration, got.source = duration, name
    return got
