#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 data/chapters.json 编译成阅读器用的 data.js（章节 + 本地图片路径 + 尺寸）。"""
import json
import os
import struct
import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(ROOT, "data", "chapters.json")
SIZES = os.path.join(ROOT, "data", "sizes.json")
OUT = os.path.join(ROOT, "data.js")


def webp_size(d):
    if d[:4] != b"RIFF" or d[8:12] != b"WEBP":
        return None
    fmt = d[12:16]
    try:
        if fmt == b"VP8 ":
            w, h = struct.unpack("<HH", d[26:30])
            return w & 0x3FFF, h & 0x3FFF
        if fmt == b"VP8L":
            b = int.from_bytes(d[21:25], "little")
            return (b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1
        if fmt == b"VP8X":
            w = int.from_bytes(d[24:27], "little") + 1
            h = int.from_bytes(d[27:30], "little") + 1
            return w, h
    except Exception:  # noqa: BLE001
        return None
    return None


def jpeg_size(d):
    i, n = 2, len(d)
    while i < n - 9:
        if d[i] != 0xFF:
            i += 1
            continue
        m = d[i + 1]
        if m in (0xD8, 0xD9) or 0xD0 <= m <= 0xD7:
            i += 2
            continue
        seg = int.from_bytes(d[i + 2:i + 4], "big")
        if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h, w = struct.unpack(">HH", d[i + 5:i + 9])
            return w, h
        i += 2 + seg
    return None


def png_size(d):
    if d[:8] == b"\x89PNG\r\n\x1a\n" and d[12:16] == b"IHDR":
        w, h = struct.unpack(">II", d[16:24])
        return w, h
    return None


def gif_size(d):
    if d[:4] == b"GIF8":
        w, h = struct.unpack("<HH", d[6:10])
        return w, h
    return None


def image_size(path):
    try:
        with open(path, "rb") as f:
            head = f.read(65536)
    except OSError:
        return 0, 0
    for fn in (webp_size, png_size, jpeg_size, gif_size):
        try:
            r = fn(head)
        except Exception:  # noqa: BLE001
            r = None
        if r and r[0] > 0 and r[1] > 0:
            return int(r[0]), int(r[1])
    return 0, 0


def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:  # noqa: BLE001
            return default
    return default


def main():
    raw = load_json(MANIFEST, [])
    if not raw:
        print("缺少 data/chapters.json，请先运行 scrape.py")
        return

    cache = load_json(SIZES, {})
    chapters = []
    total_pages = 0
    for c in raw:
        pages = []
        for p in c.get("pages", []):
            full = os.path.join(ROOT, p.replace("/", os.sep))
            if not os.path.exists(full):
                continue
            if p in cache and cache[p][0] > 0:
                w, h = cache[p]
            else:
                w, h = image_size(full)
                cache[p] = [w, h]
            pages.append({"s": p, "w": w, "h": h})
        if not pages:
            continue
        chapters.append({
            "id": c["id"],
            "chapter": c.get("chapter") or c["slug"],
            "num": c.get("num"),
            "slug": c["slug"],
            "pages": pages,
        })
        total_pages += len(pages)

    with open(SIZES, "w", encoding="utf-8") as f:
        json.dump(cache, f)

    payload = {
        "title": "Ennead",
        "source": "https://www.manganato.gg/manga/ennead",
        "generatedAt": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "chapterCount": len(chapters),
        "pageCount": total_pages,
        "chapters": chapters,
    }

    with open(OUT, "w", encoding="utf-8") as f:
        f.write("/* 由 build_reader.py 自动生成，请勿手改 */\n")
        f.write("window.ENNEAD_DATA = ")
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")

    print("data.js: %d chapters / %d pages / %.0f KB" % (
        len(chapters), total_pages, os.path.getsize(OUT) / 1024))
    if chapters:
        print("first: %s (%d p) | last: %s (%d p)" % (
            chapters[0]["chapter"], len(chapters[0]["pages"]),
            chapters[-1]["chapter"], len(chapters[-1]["pages"])))
        unknown = sum(1 for c in chapters for p in c["pages"] if not p["w"])
        print("size-unknown pages: %d" % unknown)


if __name__ == "__main__":
    main()
