#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补齐章中间的缺页并重排本地文件顺序，然后更新 data/chapters.json。"""
import json
import os
import re
import shutil
import sys
import urllib.request
import urllib.error

ROOT = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(ROOT, "data", "chapters.json")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Referer": "https://www.manganato.gg/",
           "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8"}
MIRRORS = ["https://imgs-2.2xstorage.com", "https://img-r1.2xstorage.com",
           "https://imgs-1.2xstorage.com", "https://img-r2.2xstorage.com"]
MAGIC = (b"RIFF", b"\xff\xd8\xff", b"\x89PNG", b"GIF8")


def num_str(num):
    s = ("%.1f" % float(num)).rstrip("0").rstrip(".")
    return s or "0"


def get(url, timeout=30):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch(num, idx):
    for _ in range(3):
        for m in MIRRORS:
            try:
                d = get("%s/ennead/%s/%d.webp" % (m, num_str(num), idx))
                if len(d) >= 32 and any(d.startswith(x) for x in MAGIC):
                    return d
            except urllib.error.HTTPError:
                continue
            except Exception:  # noqa: BLE001
                continue
    return None


def main():
    with open(MANIFEST, encoding="utf-8") as f:
        chapters = json.load(f)

    fixed = 0
    for c in chapters:
        idxs = [int(re.search(r"/(\d+)\.webp", u).group(1)) for u in c["page_urls"]]
        missing = [i for i in range(0, max(idxs) + 1) if i not in idxs]
        if not missing:
            continue
        folder = os.path.join(ROOT, os.path.dirname(c["pages"][0]).replace("/", os.sep))
        src_map = dict(zip(idxs, c["pages"]))
        for i in missing:
            data = fetch(c["num"], i)
            if not data:
                print("  补页失败 %s idx=%d" % (c["slug"], i))
                continue
            src_map[i] = data  # bytes 直接放进映射，稍后落盘
            fixed += 1
            print("  补页成功 %s idx=%d" % (c["slug"], i))

        # 重排：按源索引升序重写 001..N
        tmp = folder + "__tmp"
        os.makedirs(tmp, exist_ok=True)
        new_pages = []
        for n, i in enumerate(sorted(src_map), 1):
            val = src_map[i]
            name = "%03d.webp" % n
            dst = os.path.join(tmp, name)
            if isinstance(val, bytes):
                with open(dst, "wb") as f:
                    f.write(val)
            else:
                shutil.copyfile(os.path.join(ROOT, val.replace("/", os.sep)), dst)
            new_pages.append("images/%s/%s" % (os.path.basename(folder), name))
        shutil.rmtree(folder)
        os.replace(tmp, folder)
        c["pages"] = new_pages
        c["page_urls"] = ["%s/ennead/%s/%d.webp" % (MIRRORS[0], num_str(c["num"]), i)
                          for i in sorted(src_map)]
        c["page_count"] = len(new_pages)
        print("  %s -> %d 页" % (c["slug"], len(new_pages)))

    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(chapters, f, ensure_ascii=False, indent=1)

    total = sum(len(c["pages"]) for c in chapters)
    print("补齐 %d 页；现在共 %d 章 / %d 页" % (fixed, len(chapters), total))


if __name__ == "__main__":
    sys.exit(main())
