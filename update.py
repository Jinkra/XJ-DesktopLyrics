# -*- coding: utf-8 -*-
"""小金桌面歌词 - 自动更新。

加速线路是第三方服务，不能信任它们传来的内容，所以分两步：
1. 版本清单（版本号和每个文件的 SHA-256）只从 GitHub 官方或 jsDelivr 官方域名获取；
2. 文件本身从测速最快的线路下载，逐个核对 SHA-256，对不上就换下一条线路。
下载完先在临时文件夹里试运行，通过后才在退出或下次启动时替换，旧文件保留在 .update/old。"""
import hashlib, json, os, re, shutil, subprocess, sys, threading, time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, TimeoutError as PoolTimeout, as_completed, wait
import requests
import watch

REPO = "Jinkra/XJ-DesktopLyrics"
HERE = os.path.dirname(os.path.abspath(__file__))
RAW = "https://raw.githubusercontent.com/{repo}/{ref}/{path}"
JSD = "https://{host}/gh/{repo}@{ref}/{path}"

# 清单来源：只用官方域名
OFFICIAL = (
    RAW, "https://api.github.com/repos/{repo}/contents/{path}?ref={ref}",
    *(JSD.replace("{host}", h) for h in ("cdn.jsdelivr.net", "fastly.jsdelivr.net", "gcore.jsdelivr.net")),
)
# 下载线路：名称 → 地址模板
LINES = {
    "GitHub 直连": RAW,
    "ghfast.top": "https://ghfast.top/" + RAW,
    "gh-proxy.com": "https://gh-proxy.com/" + RAW,
    "gh-proxy.com 香港": "https://hk.gh-proxy.com/" + RAW,
    "gh-proxy.com CDN": "https://cdn.gh-proxy.com/" + RAW,
    "gh.idayer.com": "https://gh.idayer.com/" + RAW,
    "geekertao.top": "https://ghfile.geekertao.top/" + RAW,
    "jsDelivr": JSD.replace("{host}", "cdn.jsdelivr.net"),
    "jsDelivr Fastly": JSD.replace("{host}", "fastly.jsdelivr.net"),
    "jsDelivr Gcore": JSD.replace("{host}", "gcore.jsdelivr.net"),
    "jsDelivr 国内镜像": JSD.replace("{host}", "jsd.onmicrosoft.cn"),
}
PROBE = "icon.ico"  # 测速用的小文件
MAX_FILE = 8 << 20
NAME = re.compile(r"^(?!.*\.\.)[A-Za-z0-9_][A-Za-z0-9_.\-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.\-]*)*$")


class UpdateError(Exception): pass


def ver(s):
    if not re.fullmatch(r"\d+\.\d+\.\d+", str(s)): raise UpdateError("版本号格式不对")
    return tuple(map(int, s.split(".")))


def sha(b): return hashlib.sha256(b).hexdigest()


def current(root=HERE):
    try:
        with open(os.path.join(root, "version.json"), encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError): return {"version": "0.0.0", "files": {}}


def http(url, timeout=8, limit=MAX_FILE):
    """下载并限制大小；总时长超时也会中断，避免被极慢的线路拖住。"""
    end = time.monotonic() + timeout * 3
    with requests.get(url, timeout=timeout, stream=True, headers={
            "User-Agent": "XJ-DesktopLyrics", "Accept": "application/vnd.github.raw+json, */*"}) as r:
        r.raise_for_status(); out = bytearray()
        for part in r.iter_content(16384):
            out += part
            if len(out) > limit: raise UpdateError("文件过大")
            if time.monotonic() > end: raise UpdateError("下载超时")
        return bytes(out)


def check_manifest(m):
    """清单格式不合要求就拒绝，尤其是会写到文件夹外面的路径。"""
    ver(m["version"])
    if not m["files"] or "lyric.py" not in m["files"] or PROBE not in m["files"]: raise UpdateError("清单不完整")
    for name, h in m["files"].items():
        if not NAME.match(name) or name == "config.json" or not re.fullmatch(r"[0-9a-f]{64}", h): raise UpdateError(f"清单有误：{name}")
    return m


def latest():
    """同时询问各官方来源，取版本最高的一份（CDN 可能有缓存，会给出旧版本）。"""
    def one(t): return check_manifest(json.loads(http(t.format(repo=REPO, ref="main", path="version.json"), 8, 1 << 18)))
    best, got = None, None; pool = ThreadPoolExecutor(len(OFFICIAL)); begin = time.monotonic()
    try:
        left = {pool.submit(one, t) for t in OFFICIAL}
        while left:  # 最多等 20 秒；已经有结果后，再给其他来源 4 秒
            now = time.monotonic(); limit = min(begin + 20, got + 4 if got else begin + 20)
            if now >= limit: break
            done, left = wait(left, limit - now, FIRST_COMPLETED)
            for f in done:
                try: m = f.result()
                except Exception: continue
                got = got or time.monotonic()
                if best is None or ver(m["version"]) > ver(best["version"]): best = m
    finally: pool.shutdown(wait=False, cancel_futures=True)
    if best is None: raise UpdateError("连不上 GitHub 和 jsDelivr，请稍后再试")
    return best


def speed(ref, digest, report=lambda name, ms: None):
    """同时测所有线路，返回 [(名称, 毫秒)]，由快到慢；内容不对或超时的不要。"""
    def one(name):
        t = time.monotonic(); data = http(LINES[name].format(repo=REPO, ref=ref, path=PROBE), 6, 1 << 20)
        if digest and sha(data) != digest: raise UpdateError("内容不符")
        return round((time.monotonic() - t) * 1000)
    good = []; pool = ThreadPoolExecutor(len(LINES)); jobs = {pool.submit(one, n): n for n in LINES}
    try:
        for f in as_completed(jobs, timeout=10):
            try: ms = f.result(); good.append((jobs[f], ms))
            except Exception: ms = None
            report(jobs[f], ms)
    except PoolTimeout: pass
    finally: pool.shutdown(wait=False, cancel_futures=True)
    return sorted(good, key=lambda g: g[1])


def fetch(ref, name, digest, lines):
    for line in lines:
        try: data = http(LINES[line].format(repo=REPO, ref=ref, path=name))
        except Exception: continue
        if sha(data) == digest: return data
    raise UpdateError(f"{name} 下载失败，所有线路都试过了")


def python(): return os.path.join(os.path.dirname(sys.executable), "python.exe")


def quiet(args, cwd, timeout):
    return subprocess.run(args, cwd=cwd, timeout=timeout, capture_output=True, creationflags=0x08000000).returncode == 0


def install_deps(path):
    base = [python(), "-m", "pip", "install", "--disable-pip-version-check", "-q", "-r", path]
    for extra in ([], ["-i", "https://pypi.tuna.tsinghua.edu.cn/simple"]):  # 官方源不通时用清华镜像
        try:
            if quiet(base + extra, HERE, 900): return
        except subprocess.TimeoutExpired: pass
    raise UpdateError("新版本需要的依赖安装失败")


def stage(m, lines, root=HERE, progress=lambda i, n: None, trial=True):
    """下载并核对全部文件，在临时文件夹试运行，通过后标记为待安装。"""
    box = os.path.join(root, ".update"); new = os.path.join(box, "new")
    shutil.rmtree(new, ignore_errors=True); os.makedirs(new)
    try: os.remove(os.path.join(box, "ready"))
    except FileNotFoundError: pass
    ref, files = "v" + m["version"], m["files"]
    with ThreadPoolExecutor(4) as pool:
        jobs = {pool.submit(fetch, ref, n, h, lines): n for n, h in files.items()}
        for i, f in enumerate(as_completed(jobs), 1):
            p = os.path.join(new, *jobs[f].split("/")); data = f.result(); os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as o: o.write(data)
            progress(i, len(files))
    with open(os.path.join(new, "version.json"), "w", encoding="utf-8") as o: json.dump(m, o, ensure_ascii=False, indent=1)
    if trial:
        if watch.FROZEN: check = [sys.executable, "--app", new, "--selfcheck"]
        else: check = [python(), "-B", "lyric.py", "--selfcheck"]
        if not watch.FROZEN and files.get("requirements.txt") != current(root)["files"].get("requirements.txt"): install_deps(os.path.join(new, "requirements.txt"))
        if not quiet(check, new, 90): raise UpdateError("新版本试运行没有通过，已放弃")
    with open(os.path.join(box, "ready"), "w") as o: o.write(m["version"])


def pending(root=HERE):
    """已下载好、等待安装的版本号。"""
    try:
        with open(os.path.join(root, ".update", "ready")) as f: v = f.read().strip()
        return v if ver(v) > ver(current(root)["version"]) else None
    except (OSError, UpdateError): return None


def apply(root=HERE):
    """替换文件。先重新核对，再备份；中途出错就还原。返回是否装上了新版本。"""
    if not pending(root): return False
    box = os.path.join(root, ".update"); new, old = os.path.join(box, "new"), os.path.join(box, "old")
    at = lambda base, n: os.path.join(base, *n.split("/")); done = []
    try:
        m = check_manifest(current(new)); names = [*m["files"], "version.json"]
        for n, h in m["files"].items():
            with open(at(new, n), "rb") as f:
                if sha(f.read()) != h: raise UpdateError(f"{n} 已损坏")
        shutil.rmtree(old, ignore_errors=True)
        for n in names:
            if os.path.exists(at(root, n)): os.makedirs(os.path.dirname(at(old, n)), exist_ok=True); shutil.copy2(at(root, n), at(old, n))
        for n in names:
            os.makedirs(os.path.dirname(at(root, n)), exist_ok=True); tmp = at(root, n) + ".tmp"
            shutil.copyfile(at(new, n), tmp); done.append(n); os.replace(tmp, at(root, n))
        ok = True
    except (OSError, KeyError, UpdateError) as e:
        print("update:", e); ok = False
        for n in done:
            try:
                if os.path.exists(at(old, n)): shutil.copy2(at(old, n), at(root, n))
                elif os.path.exists(at(root, n)): os.remove(at(root, n))
            except OSError: pass
    try: os.remove(os.path.join(box, "ready"))
    except OSError: pass
    shutil.rmtree(new, ignore_errors=True)
    return ok


class Updater:
    """后台检查和下载；界面定时读取 text / lines / busy 等字段。"""
    EVERY = 6 * 3600

    def __init__(self, auto=lambda: True, root=HERE):
        self.auto, self.root = auto, root
        self.busy, self.text, self.notes, self.found = False, "", [], None
        self.page = ""  # 需要手动下载安装包时的网页
        self.lines = {}; self.line = ""; self.ready = pending(root); self.fresh = False  # fresh：刚准备好，待提示
        self.source_tree = os.path.isdir(os.path.join(root, ".git"))

    def start(self):
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        time.sleep(20)
        while True:
            if self.auto() and not self.ready: self.run(False)
            time.sleep(self.EVERY)

    def check(self):
        """手动检查，有新版本就下载。"""
        if not self.busy: threading.Thread(target=self.run, args=(True,), daemon=True).start()

    def run(self, manual):
        if self.busy: return
        self.busy = True
        try:
            self.text = "正在检查更新…"; m = latest(); mine = current(self.root)["version"]
            if ver(m["version"]) <= ver(mine): self.text = "已经是最新版本"; self.found = None; return
            self.found, self.notes = m["version"], [str(n)[:200] for n in m.get("notes", [])][:12]
            if watch.FROZEN and m.get("runtime", 1) > getattr(sys, "xj_runtime", 1):  # 依赖库有变化，只换代码不够
                self.page = f"https://github.com/{REPO}/releases/tag/v{self.found}"
                self.text = f"新版本 {self.found} 需要重新下载安装包，设置会保留"; return
            if self.source_tree:
                self.text = f"发现新版本 {self.found}。当前是 Git 源码文件夹，请用 git pull 更新"; return
            self.text = "正在测速，选择最快的线路…"; self.lines = {}
            good = speed("v" + m["version"], m["files"][PROBE], lambda n, ms: self.lines.__setitem__(n, ms))
            if not good: raise UpdateError("所有下载线路都连不上，请稍后再试")
            self.line = good[0][0]
            def progress(i, n): self.text = f"正在通过 {self.line} 下载 {i}/{n}"
            stage(m, [n for n, _ in good], self.root, progress)
            self.ready, self.fresh = m["version"], True; self.text = f"新版本 {self.ready} 已准备好，退出后自动安装"
        except UpdateError as e: self.text = f"更新失败：{e}"
        except Exception as e: self.text = f"更新失败：{type(e).__name__}"; print("update:", e)
        finally: self.busy = False

    def test_lines(self):
        """只测速，不更新。"""
        if self.busy: return
        def go():
            self.busy = True; self.text = "正在测速…"; self.lines = {}
            try:
                good = speed("main", None, lambda n, ms: self.lines.__setitem__(n, ms))
                self.line = good[0][0] if good else ""; self.text = f"最快的线路：{self.line}" if good else "所有线路都连不上"
            finally: self.busy = False
        threading.Thread(target=go, daemon=True).start()


def restart():
    """装上新版本后重新启动歌词。"""
    watch.spawn("lyric.py")
