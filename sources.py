# -*- coding: utf-8 -*-
"""小金桌面歌词 - 在线歌词：QQ 音乐、网易云、酷狗（都带逐字和翻译）、LRCLIB。"""
import base64, json, re, time, zlib
from difflib import SequenceMatcher
import requests
import qrc

UA = {"User-Agent": "Mozilla/5.0", "Referer": "https://music.163.com/"}
NOTICE = re.compile(r"未经.*(许可|授权)|^[【\[（(].*(授权|版权|翻唱|著作权).*[】\])）]$")
ROLE = re.compile(r"词|曲|编|唱|制作|监制|混音|母带|录音|和声|吉他|贝斯|鼓|键盘|钢琴|弦乐|出品|发行|企划|统筹|策划|推广|版权|公司|工作室|"
                  r"\b(?:OP|SP|lyric|compos|arrang|produc|mix|master|record|vocal|guitar|bass|drum|piano|string|publish|engineer)", re.I)
SINGER = re.compile(r"^(?:男|女|合|童|众|齐|男声|女声|旁白|独白)$|[说道问讲喊答叫]$")  # 「男：」「他说：」是歌词，不是署名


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
    """去掉空行，补上结束时间。"""
    lines = [l for l in lines if l["text"]]
    for i, l in enumerate(lines):
        l.setdefault("trans", "")
        if l["end"] is None: l["end"] = lines[i + 1]["t"] if i + 1 < len(lines) else l["t"] + 5
    return Lyrics(lines) or None


def clean(lines, title, artist):
    """去掉版权声明，以及开头和结尾连续的歌名、制作信息；中间的歌词一句不动。"""
    def extra(l):
        t = l["text"]; n = norm(t); m = re.match(r"^([^:：]{1,40}?)\s*[:：]", t)
        if base(title) and base(title) in n and (n == norm(title) or any(p in n for p in people(artist))): return True  # 歌名 - 歌手
        return bool(m) and not SINGER.search(m.group(1).strip()) and (len(m.group(1)) <= 14 or bool(ROLE.search(m.group(1))))
    keep = [l for l in lines if not NOTICE.search(l["text"])]; a, b = 0, len(keep)
    while a < b and extra(keep[a]): a += 1
    while b > a and extra(keep[b - 1]) and ROLE.search(keep[b - 1]["text"]): b -= 1
    lines[:] = keep[a:b]
    return lines or None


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


# QQ 音乐：两个搜索入口互为备用，前者信息全但偶尔拒绝访问
QQ_HEAD = {"User-Agent": "Mozilla/5.0", "Referer": "https://y.qq.com/"}


def qq_call(module, method, param):
    r = requests.post("https://u.y.qq.com/cgi-bin/musicu.fcg", headers=QQ_HEAD, timeout=6, json={
        "comm": {"ct": "19", "cv": "1859", "uin": "0"}, "req": {"module": module, "method": method, "param": param}})
    return r.json()["req"].get("data") or {}


def qq_search(q):
    for wait in (0, 0.7):  # 偶尔会拒绝访问，稍等再试一次
        time.sleep(wait)
        try:
            d = qq_call("music.search.SearchCgiService", "DoSearchForQQMusicDesktop",
                        {"query": q, "num_per_page": 10, "page_num": 1, "search_type": 0})
            hits = [(x.get("title") or x["name"], "/".join(a["name"] for a in x["singer"]), x.get("interval", 0), (x["id"], x["mid"]),
                     x.get("album", {}).get("name", "")) for x in d["body"]["song"]["list"]]
            if hits: return hits
        except (KeyError, TypeError, ValueError, requests.RequestException): pass
    out = []
    for key in dict.fromkeys((q, re.sub(r"[(（].*?[)）]", " ", q).strip())):
        d = requests.get("https://c.y.qq.com/splcloud/fcgi-bin/smartbox_new.fcg", params={"key": key, "format": "json"},
                         headers=QQ_HEAD, timeout=6).json()
        out += [(x["name"], x["singer"], 0, (int(x["id"]), x["mid"])) for x in ((d.get("data") or {}).get("song") or {}).get("itemlist", [])]
    try:  # 这个入口不带时长和专辑，用歌曲 ID 补上
        ids = [x[3][0] for x in out]
        info = {t["id"]: t for t in qq_call("music.trackInfo.UniformRuleCtrl", "CgiGetTrackInfo",
                                            {"ids": ids, "types": [0] * len(ids)})["tracks"]} if ids else {}
        out = [(n, a, info[r[0]]["interval"], r, info[r[0]]["album"]["name"]) if r[0] in info else (n, a, d, r) for n, a, d, r in out]
    except (KeyError, TypeError, ValueError, requests.RequestException): pass
    return out


def parse_qrc(text):
    """QQ 音乐逐字：[行起点ms,时长]字(字起点ms,时长)字(...)..."""
    out = []
    for line in text.splitlines():
        m = re.match(r"^\[(\d+),(\d+)\](.*)", line)
        if not m: continue
        t, d = int(m.group(1)) / 1000, int(m.group(2)) / 1000
        words = [(int(a) / 1000, int(b) / 1000, w) for w, a, b in re.findall(r"(.*?)\((\d+),(\d+)\)", m.group(3))]
        out.append(dict(t=t, end=t + d, text="".join(w for *_, w in words).strip(), words=words))
    return out


def qq_lyric(ref):
    d = qq_call("music.musichallSong.PlayLyricInfo", "GetPlayLyricInfo", {
        "songID": ref[0], "songMID": ref[1], "crypt": 1, "lrc_t": 0, "qrc": 1, "qrc_t": 0, "roma": 0, "roma_t": 0,
        "trans": 1, "trans_t": 0, "type": 0, "ct": 19, "cv": 1859})
    text, trans = qrc.decode(d.get("lyric")), qrc.decode(d.get("trans"))
    lines = parse_qrc(text) or [dict(t=t, end=None, text=w, words=None) for t, w in parse_lrc(text)]
    tr = [(t, w) for t, w in parse_lrc(trans) if w and w != "//"]
    for l in lines:
        best = min(tr, key=lambda x: abs(x[0] - l["t"]), default=None)
        l["trans"] = best[1] if best and abs(best[0] - l["t"]) < 0.8 else ""
    return finish(lines)


SOURCES = {"netease": ("网易云音乐", ne_search, ne_lyric), "qq": ("QQ 音乐", qq_search, qq_lyric),
           "kugou": ("酷狗音乐", kg_search, kg_lyric),
           "lrclib": ("LRCLIB", lrclib_search, lambda lrc: build_lines(lrc, None, None))}


def order(prefer):
    """听谁的先用谁的歌词；其他播放器按默认顺序。"""
    first = prefer if prefer in SOURCES else "kugou" if prefer == "kuwo" else "qq"
    return [first] + [k for k in ("qq", "netease", "kugou", "lrclib") if k != first]


def fetch_lyrics(title, artist, netease_id=None, prefer=None, album="", length=0.0):
    """prefer 为正在使用的播放器。逐个来源查找，按可靠程度分三档：
    歌名歌手对且时长一致 → 歌名歌手对但时长不同（多半是另一个版本，时间会偏）→ 只有歌名相同。
    length 为歌曲实际时长（秒），未知为 0。网易云播放时已知歌曲 ID，直接取词。"""
    seq = order(prefer)
    if netease_id and seq[0] == "netease":
        try:
            got = ne_lyric(netease_id); got = got and clean(got, title, artist)
            if got: got.source = "网易云音乐"; got.duration = length; return got
        except Exception as e: print("163 id:", e)
    who = re.sub(r"[(（].*?[)）]", "", re.split(r"[、/&,;]", artist or "")[0]).strip()  # 歌手名里的括号会让搜索落空
    asks, other, spare = list(dict.fromkeys([f"{title} {who}".strip(), title])), [], []
    for name, search, load in (SOURCES[k] for k in seq):
        for q in asks:  # 先搜「歌名 歌手」，没有准确匹配再只搜歌名
            try: found = search(q)
            except Exception as e:
                print(name, e); continue
            hits = []
            for i, (t, a, d, ref, *more) in enumerate(found):
                sc = score(title, artist, t, a); off = abs(d - length) if d and length else None
                # 同名歌曲有多个版本时，依次看时长、专辑
                if sc: hits.append((sc, off is not None and off <= 1.5, bool(album and more and norm(more[0]) == norm(album)), -i, off, d, ref))
            hits.sort(key=lambda h: h[:4], reverse=True)
            good = [h for h in hits if h[0] >= 2 and (h[4] is None or h[4] <= 3)]
            other += [(h[4], name, load, h[5], h[6]) for h in hits if h[0] >= 2 and h not in good][:2]
            spare += [(h[4] if h[4] is not None else 99, name, load, h[5], h[6]) for h in hits if h[0] == 1 and (h[4] is None or h[4] <= 3)][:1]
            for h in good[:3]:
                got = attempt(name, load, h[5], h[6], title, artist)
                if got: return got
            if any(h[0] == 3 for h in good): break  # 找到了这首歌，只是没有歌词
    for _, *item in sorted(other, key=lambda o: o[0]) + sorted(spare, key=lambda o: o[0]):
        got = attempt(*item, title, artist)
        if got: return got
    return None


def attempt(name, load, duration, ref, title, artist):
    try: got = load(ref)
    except Exception as e:
        print(name, e); return None
    got = got and clean(got, title, artist)
    if got: got.duration, got.source = duration, name
    return got or None
