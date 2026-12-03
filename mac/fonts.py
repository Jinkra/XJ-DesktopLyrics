# -*- coding: utf-8 -*-
"""下载 Mac 版内置的主题字体（打包时用）。全部是 SIL OFL 1.1 许可，原样附带字体和许可文件。
字体只放进 .app，不进代码仓库和更新清单：仓库变大会影响 jsDelivr 线路，自动更新也不必每次重下。
用法：python mac/fonts.py"""
import hashlib, io, os, urllib.request, zipfile

DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
GF = "https://raw.githubusercontent.com/google/fonts/659809eda7ec80537c26fcc286990c183a71dab0/ofl/"
PIXEL = "https://github.com/TakWolf/fusion-pixel-font/releases/download/2026.11.10/fusion-pixel-font-12px-proportional-otf-v2026.11.10.zip"
SMILEY = "https://github.com/atelier-anchor/smiley-sans/"
# 文件名: (地址, 压缩包内的文件, SHA-256)
FILES = {
    "ZhiMangXing-Regular.ttf": (GF + "zhimangxing/ZhiMangXing-Regular.ttf", "", "644e0cae9b40f0b10ab729a01bd32032e3973bac22be3dccae01bf6ae7fde969"),
    "ZhiMangXing-OFL.txt": (GF + "zhimangxing/OFL.txt", "", "10947328199e369a3e6b4a67e8e5507ed99d5bbb264a1f156415aa9b665e4d15"),
    "MaShanZheng-Regular.ttf": (GF + "mashanzheng/MaShanZheng-Regular.ttf", "", "6d2546bb189c732a8ca29af9e22457b152387d158aa459e4ac2ce1e51788b7fb"),
    "MaShanZheng-OFL.txt": (GF + "mashanzheng/OFL.txt", "", "d7bdb1cee215b689e23c2f95672a6084c790542170648267a55114103d756a08"),
    "ZCOOLKuaiLe-Regular.ttf": (GF + "zcoolkuaile/ZCOOLKuaiLe-Regular.ttf", "", "812a6fc1fe54b6d73a419245c32dfeba8aa33104d5be90d1cf6af082007cb71d"),
    "ZCOOLKuaiLe-OFL.txt": (GF + "zcoolkuaile/OFL.txt", "", "538078469839b4a2e7ad22bef4ebe41681a4e53749bb2a072144024f1d6d703d"),
    "ZCOOLQingKeHuangYou-Regular.ttf": (GF + "zcoolqingkehuangyou/ZCOOLQingKeHuangYou-Regular.ttf", "", "54f0c0df4308cd74cd0f2fd3494ae054dbc4a1fd6fa7d71f4807eb4cdd8b4136"),
    "ZCOOLQingKeHuangYou-OFL.txt": (GF + "zcoolqingkehuangyou/OFL.txt", "", "f1bce31b817dee01c1e4ef8bc45d8ecb95f01f4abbf0a985007cb3cd0fd8123d"),
    "LongCang-Regular.ttf": (GF + "longcang/LongCang-Regular.ttf", "", "e5bf2c3f24ef2327c6f136d8f73e2f9dfdf44896fdbeb35a9515f44777bb91bc"),
    "LongCang-OFL.txt": (GF + "longcang/OFL.txt", "", "603546b7219a94bb59bf8294458194a5010119486354092b66a09a3fd61aeacc"),
    "FusionPixel-zh_hans.otf": (PIXEL, "fusion-pixel-12px-proportional-zh_hans.otf", "61238f5225e9625110e253ec901133d48b945ff30529b4af98b2f0e320ede4fe"),
    "FusionPixel-OFL.txt": (PIXEL, "OFL.txt", "bc518cf64b8032c07690f33cc270c35c179255a6ac8efa7c165ebae7e8f76a63"),
    "FusionPixel-ark-pixel-OFL.txt": (PIXEL, "LICENSES/ark-pixel/OFL.txt", "3ab41567e68e3988ba1ef16dd2644eca95ca5648ea12e7d46e6287fc0bbe5aee"),
    "FusionPixel-cubic-11-OFL.txt": (PIXEL, "LICENSES/cubic-11/OFL.txt", "2b6e5938e5cffa0b9e183bd05f8c363e174e7ebed1a0556e2855fd1707fa2188"),
    "FusionPixel-galmuri-OFL.txt": (PIXEL, "LICENSES/galmuri/LICENSE.txt", "86a3ee9495f942f0243f18c103da9faca27adb88142613edb8bb852e56c892c1"),
    "SmileySans-Oblique.ttf": (SMILEY + "releases/download/v2.0.1/smiley-sans-v2.0.1.zip", "SmileySans-Oblique.ttf", "b447d7e781f08bc95c4c9f23ba71ed2b8ebb639aa7184485c71c4ca5afcd25c4"),
    "SmileySans-OFL.txt": ("https://raw.githubusercontent.com/atelier-anchor/smiley-sans/v2.0.1/LICENSE", "", "9401f4050f1b66c26b6ccdc8b0e14a3c1cc37aac122eda84386f25854a9bec72"),
}


def good(path, digest):
    try:
        with open(path, "rb") as f: return hashlib.sha256(f.read()).hexdigest() == digest
    except OSError: return False


def fetch(out=DIR):
    """已有且校验一致的跳过。"""
    os.makedirs(out, exist_ok=True); got = {}
    for name, (url, member, digest) in FILES.items():
        path = os.path.join(out, name)
        if good(path, digest): continue
        if url not in got:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "XJ-DesktopLyrics"}), timeout=120) as r: got[url] = r.read()
        data = zipfile.ZipFile(io.BytesIO(got[url])).read(member) if member else got[url]
        if hashlib.sha256(data).hexdigest() != digest: raise SystemExit(f"{name} 校验不一致")
        with open(path, "wb") as f: f.write(data)
        print("字体", name, flush=True)
    return out


if __name__ == "__main__":
    fetch()
