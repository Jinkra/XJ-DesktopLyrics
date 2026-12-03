# -*- coding: utf-8 -*-
"""Mac 版更新与 Windows 版互不影响的测试。不需要 Mac，也不联网：python mac/test_mac.py"""
import hashlib, importlib.util, json, os, sys, tempfile, unittest
sys.dont_write_bytecode = True
MAC = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(MAC)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


sys.path.insert(0, ROOT)
win = load("win_update", os.path.join(ROOT, "update.py"))  # 未经适配的原版，代表 Windows 客户端
sys.path.insert(0, MAC)
import compat, launcher, release, update
sha = lambda b: hashlib.sha256(b).hexdigest()


def make(version, names, runtime=1):
    data = {n: f"{n} {version}".encode() for n in names}
    return {"version": version, "notes": [], "runtime": runtime, "files": {n: sha(b) for n, b in data.items()}}, data


def write(root, m, data):
    for n, b in {**data, "version.json": json.dumps(m).encode()}.items():
        p = os.path.join(root, n); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f: f.write(b)


class Channels(unittest.TestCase):
    def setUp(self):
        self.mac, self.mdata = make("1.3.0", release.SHARED + release.OWN); self.win, self.wdata = make("9.0.0", release.SHARED)
        self.web = {}
        for tag, m, data, pre in (("v1.3.0", self.mac, self.mdata, "mac/"), ("v9.0.0", self.win, self.wdata, "")):
            self.web["main", pre + "version.json"] = json.dumps(m).encode()
            for n, b in data.items(): self.web[tag, n] = b
        self.asked = []
        def http(url, *a, **k):
            for (ref, path), b in self.web.items():
                if url.endswith((f"/{ref}/{path}", f"@{ref}/{path}", f"/contents/{path}?ref={ref}")):
                    self.asked.append((ref, path)); return b
            raise OSError(url)
        self.old = win.http, update.http; win.http = update.http = http

    def tearDown(self): win.http, update.http = self.old

    def test_each_sees_only_its_own(self):
        self.assertEqual(update.latest()["version"], "1.3.0"); self.assertEqual({p for _, p in self.asked}, {"mac/version.json"})
        self.asked.clear(); self.assertEqual(win.latest()["version"], "9.0.0"); self.assertEqual({p for _, p in self.asked}, {"version.json"})

    def test_mac_rejects_windows_manifest(self):
        with self.assertRaises(update.UpdateError): update.check_manifest(self.win)

    def test_full_mac_update(self):
        with tempfile.TemporaryDirectory() as root:
            m, data = make("1.2.0", release.SHARED + release.OWN); write(root, m, data)
            good = update.speed("v1.3.0", self.mac["files"]["icon.ico"]); self.assertTrue(good)
            update.stage(update.latest(), [n for n, _ in good], root, trial=False); self.assertEqual(update.pending(root), "1.3.0")
            self.assertEqual({r for r, _ in self.asked}, {"main", "v1.3.0"})
            self.assertTrue(update.apply(root)); self.assertEqual(update.current(root)["version"], "1.3.0")
            for n, b in self.mdata.items():
                with open(os.path.join(root, n), "rb") as f: self.assertEqual(f.read(), b)

    def test_tampered_file(self):
        self.web["v1.3.0", "mac/main.py"] = b"bad"
        with tempfile.TemporaryDirectory() as root, self.assertRaises(update.UpdateError): update.stage(self.mac, ["GitHub 直连"], root, trial=False)


class Windows(unittest.TestCase):
    def test_manifest_has_no_mac_files(self):
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f: m = json.load(f)
        self.assertFalse([n for n in m["files"] if "mac" in n]); win.check_manifest(m)

    def test_same_version(self):
        if not os.path.exists(release.OUT): self.skipTest("还没有发布过 Mac 版")
        a, b = (json.load(open(p, encoding="utf-8")) for p in (os.path.join(ROOT, "version.json"), release.OUT))
        self.assertEqual(a["version"], b["version"])


class Launcher(unittest.TestCase):
    def test_prepare(self):
        with tempfile.TemporaryDirectory() as t:
            seed, data = os.path.join(t, "seed"), os.path.join(t, "data"); write(seed, *make("1.1.0", ["lyric.py", "mac/main.py"]))
            app = launcher.prepare(seed, data); v = lambda: launcher.info(app)[0]; self.assertEqual(v(), (1, 1, 0))
            write(app, *make("1.2.0", ["lyric.py", "mac/main.py"])); launcher.prepare(seed, data); self.assertEqual(v(), (1, 2, 0))  # 保留更新
            with open(os.path.join(app, "lyric.py"), "w") as f: f.write("x")
            launcher.prepare(seed, data); self.assertEqual(v(), (1, 1, 0))  # 损坏时重建
            write(app, *make("1.2.0", ["lyric.py"], runtime=99)); launcher.prepare(seed, data); self.assertEqual(v(), (1, 1, 0))  # 换回旧的 .app
            write(seed, *make("1.4.0", ["lyric.py", "mac/main.py"])); launcher.prepare(seed, data); self.assertEqual(v(), (1, 4, 0))  # 装了新的 .app

            m, d = make("1.4.0", ["lyric.py", "mac/main.py"]); d["lyric.py"] = b"rebuilt"; m["files"]["lyric.py"] = sha(b"rebuilt")
            write(seed, m, d); launcher.prepare(seed, data); self.assertEqual(launcher.info(app)[2], m["files"])  # 同版本重新打包


if __name__ == "__main__":
    unittest.main()
