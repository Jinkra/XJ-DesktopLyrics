# -*- coding: utf-8 -*-
"""小金桌面歌词 - QQ 音乐逐字歌词（QRC）解码。

算法移植自 Lyricify Lyrics Helper（https://github.com/WXRIW/Lyricify-Lyrics-Helper），
Copyright 2023 XY Wang, WXRIW，Apache License 2.0（http://www.apache.org/licenses/LICENSE-2.0）。
本文件为 Python 重写版，改用预先计算的查找表。"""
import html, re, zlib

KEY = b"!@#)(*$%123ZXC!@!@#)(NHL"
BOX = (
    "e4d12fb83a6c59070f74e2d1a6cb953841e8d62bfc973a50fc8249175b3ea06d",
    "f18e6b34972dc05a3d47f28fc01a69b50e7ba4d158c6932fd8a13f42b67c05e9",
    "a09e63f51dc7b428d709346a285ecbf1d6498f30b12c5ae71ad069874fe3b52c",
    "7de3069a1285bc4fd8b56f03472c1ae9a690cb7df13e52843f06aad8945bc72e",
    "2c417ab6853fd0e9eb2c47d150fa3986421bad78f9c5630eb8c71e2d6f09a453",
    "c1af92680d34e75baf427c9561de0b389ef528c3704a1db6432c95fabe17608d",
    "4b2ef08d3c975a61d0b7491ae35c2f8614bdc37eaf6805926bd814a7950fe23c",
    "d2846fb1a93e50c71fd8a374c56b0e927b419ce206adf35821e74a8dfc90356b",
)  # 与标准 DES 的 S 盒略有不同
PBOX = (15, 6, 19, 20, 28, 11, 27, 16, 0, 14, 22, 25, 4, 17, 30, 9, 1, 7, 23, 13, 31, 26, 2, 8, 18, 12, 29, 5, 21, 10, 3, 24)
SHIFT = (1, 1, 2, 2, 2, 2, 2, 2, 1, 2, 2, 2, 2, 2, 2, 1)
PC_C = (56, 48, 40, 32, 24, 16, 8, 0, 57, 49, 41, 33, 25, 17, 9, 1, 58, 50, 42, 34, 26, 18, 10, 2, 59, 51, 43, 35)
PC_D = (62, 54, 46, 38, 30, 22, 14, 6, 61, 53, 45, 37, 29, 21, 13, 5, 60, 52, 44, 36, 28, 20, 12, 4, 27, 19, 11, 3)
PICK = (13, 16, 10, 23, 0, 4, 2, 27, 14, 5, 20, 9, 22, 18, 11, 3, 25, 7, 15, 6, 26, 19, 12, 1,
        40, 51, 30, 36, 46, 54, 29, 39, 50, 44, 32, 47, 43, 48, 38, 55, 33, 52, 45, 41, 49, 35, 28, 31)


def _bit(b, n): return b[n // 32 * 4 + 3 - n % 32 // 8] >> (7 - n % 8) & 1


def _schedule(key, decrypt):
    """16 轮密钥，每轮拆成 8 个 6 位数。"""
    c = [_bit(key, n) for n in PC_C]; d = [_bit(key, n) for n in PC_D]; out = []
    for s in SHIFT:
        c, d = c[s:] + c[:s], d[s:] + d[:s]
        # 原实现中 D 的下标减 27（而不是 28），第 28 位恒为 0
        bits = [c[n] if i < 24 and n < 28 else (d + [0] * 4)[n - 27] for i, n in enumerate(PICK)]
        out.append(tuple(int("".join(map(str, bits[i:i + 6])), 2) for i in range(0, 48, 6)))
    return out[::-1] if decrypt else out


def _tables():
    sp = []
    for i, box in enumerate(BOX):
        row = []
        for v in range(64):
            x = int(box[v & 0x20 | (v & 0x1f) >> 1 | (v & 1) << 4], 16) << (28 - 4 * i)
            row.append(sum((x >> (31 - n) & 1) << (31 - k) for k, n in enumerate(PBOX)))
        sp.append(tuple(row))
    # 初始置换 / 逆置换：按字节查表
    src = [57 - 8 * (k % 8) + 2 * (k // 8) for k in range(32)] + [56 - 8 * (k % 8) + 2 * (k // 8) for k in range(32)]
    ip = [[0] * 256 for _ in range(8)]; inv = [[0] * 256 for _ in range(8)]
    for k, n in enumerate(src):
        byte, sh = n // 32 * 4 + 3 - n % 32 // 8, 7 - n % 8
        for v in range(256):
            if v >> sh & 1: ip[byte][v] |= 1 << (63 - k)
            if v >> (7 - k % 8) & 1: inv[k // 8][v] |= 1 << (8 * (7 - byte) + sh)
    return sp, ip, inv


SP, IP, INV = _tables()
KEYS = (_schedule(KEY[16:24], True), _schedule(KEY[8:16], False), _schedule(KEY[:8], True))


def decrypt(data):
    s0, s1, s2, s3, s4, s5, s6, s7 = SP; out = bytearray()
    for p in range(0, len(data) - 7, 8):
        x = 0
        for t, v in zip(IP, data[p:p + 8]): x |= t[v]
        a, b = x >> 32, x & 0xffffffff
        for keys in KEYS:
            for k0, k1, k2, k3, k4, k5, k6, k7 in keys:
                e = (b & 1) << 33 | b << 1 | b >> 31
                a, b = b, a ^ (s0[e >> 28 & 63 ^ k0] | s1[e >> 24 & 63 ^ k1] | s2[e >> 20 & 63 ^ k2] | s3[e >> 16 & 63 ^ k3]
                               | s4[e >> 12 & 63 ^ k4] | s5[e >> 8 & 63 ^ k5] | s6[e >> 4 & 63 ^ k6] | s7[e & 63 ^ k7])
            a, b = b, a  # 最后一轮不交换
        x = a << 32 | b; r = 0
        for i, t in enumerate(INV): r |= t[x >> (56 - 8 * i) & 255]
        out += r.to_bytes(8, "big")
    return bytes(out)


def decode(hexed):
    """接口返回的十六进制文本 → 歌词正文。逐字歌词外面包着一层 XML，取出其中的内容。"""
    if not hexed: return ""
    text = zlib.decompressobj().decompress(decrypt(bytes.fromhex(hexed))).decode("utf-8-sig", "replace")
    m = re.search(r'LyricContent="(.*)"\s*/>', text, re.S)
    return html.unescape(m.group(1)) if m else text
