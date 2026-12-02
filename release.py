# -*- coding: utf-8 -*-
"""发布工具（只给维护者用）：生成 version.json，提交后打标签。

用法：python release.py 1.2.0 "更新说明一" "更新说明二"
之后：git commit，git tag v1.2.0，git push origin main v1.2.0
文件校验值取自 git 暂存区，与 GitHub 上下载到的内容逐字节一致（不受本机换行符影响）。"""
import hashlib, json, subprocess, sys, time
import launcher, update

SKIP = {"release.py", "build.py", "launcher.py"}


def git(*a): return subprocess.run(["git", *a], cwd=update.HERE, capture_output=True, check=True).stdout


def main():
    version, notes = sys.argv[1], sys.argv[2:]
    if update.ver(version) <= update.ver(update.current()["version"]): sys.exit("版本号必须比当前的大")
    git("add", "-A")
    names = [n for n in git("-c", "core.quotepath=false", "ls-files").decode("utf-8").splitlines()
             if "/" not in n and n not in SKIP and (n.endswith(".py") or n in ("requirements.txt", "icon.ico"))]
    files = {n: hashlib.sha256(git("show", f":{n}")).hexdigest() for n in sorted(names)}
    m = update.check_manifest({"version": version, "date": time.strftime("%Y-%m-%d"), "notes": notes, "runtime": launcher.RUNTIME, "files": files})
    with open("version.json", "w", encoding="utf-8", newline="\n") as f: json.dump(m, f, ensure_ascii=False, indent=1); f.write("\n")
    git("add", "version.json"); print(f"version.json 已生成：{version}，{len(files)} 个文件")


if __name__ == "__main__":
    main()
