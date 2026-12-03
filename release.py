# -*- coding: utf-8 -*-
"""发布工具（只给维护者用）：同时生成 Windows 版的 version.json 和 Mac 版的 mac/version.json，版本号相同。

用法：python release.py 1.2.0 "更新说明一" "更新说明二"
之后：git commit，git tag v1.2.0，git push origin main v1.2.0，由 GitHub Actions 打包两个平台并一起发布
文件校验值取自 git 暂存区，与 GitHub 上下载到的内容逐字节一致（不受本机换行符影响）。"""
import hashlib, importlib.util, json, os, subprocess, sys, time
import launcher, update

SKIP = {"release.py", "build.py", "launcher.py"}


def git(*a): return subprocess.run(["git", *a], cwd=update.HERE, capture_output=True, check=True).stdout


def mac_tool():
    spec = importlib.util.spec_from_file_location("mac_release", os.path.join(update.HERE, "mac", "release.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def main():
    version, notes = sys.argv[1], sys.argv[2:]
    if update.ver(version) <= update.ver(update.current()["version"]): sys.exit("版本号必须比当前的大")
    git("add", "-A")
    names = [n for n in git("-c", "core.quotepath=false", "ls-files").decode("utf-8").splitlines()
             if "/" not in n and n not in SKIP and (n.endswith(".py") or n in ("requirements.txt", "icon.ico"))]
    files = {n: hashlib.sha256(git("show", f":{n}")).hexdigest() for n in sorted(names)}
    m = update.check_manifest({"version": version, "date": time.strftime("%Y-%m-%d"), "notes": notes, "runtime": launcher.RUNTIME, "files": files})
    for path, data in (("version.json", m), ("mac/version.json", mac_tool().manifest(version, notes, m["date"]))):  # 都生成成功才写入
        with open(os.path.join(update.HERE, path), "w", encoding="utf-8", newline="\n") as f: json.dump(data, f, ensure_ascii=False, indent=1); f.write("\n")
        git("add", path); print(f"{path} 已生成：{version}，{len(data['files'])} 个文件")


if __name__ == "__main__":
    main()
