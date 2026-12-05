#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""修补缺失/损坏页面：对每个失败页在多镜像 CDN 上逐个尝试，直到拿到合法图片。"""
import json
import os
import sys
import time
import random
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(ROOT, "data", "chapters.json")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
HEADERS = {"User-Agent": UA, "Referer": "https://www.manganato.gg/",
           "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8"}
CDNS = [
    "https://imgs-2.2xstorage.com",
    "https://img-r1.2xstorage.com",
    "https://imgs-1.2xstorage.com",
    "https://img-r2.2xstorage.com",
]
MAGIC = (b"RIFF", b"\xff\xd8\xff", b"\x89PNG", b"GIF8")


def log(*a):
    print(*a, flush=True)


def valid(path):
    try:
        if os.path.getsize(path) < 32:
            return False
        with open(path, "rb") as f:
            head = f.read(16)
        return any(head.startswith(m) for m in MAGIC)
    except OSError:
        return False


def rel_of(url):
    for c in CDNS:
        if url.startswith(c):
            return url[len(c):]
    i = url.find("://")
    j = url.find("/", i + 3)
    return url[j:] if j > 0 else url


def fetch(url, timeout=45):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fix_one(job):
    dest, rel_url, page_url = job
    for _ in range(2):
        for cdn in CDNS:
            try:
                data = fetch(cdn + rel_url)
                if len(data) < 32:
                    continue
                with open(dest + ".part", "wb") as f:
                    f.write(data)
                os.replace(dest + ".part", dest)
                return ("fixed", dest, cdn + rel_url)
            except Exception:  # noqa: BLE001
                continue
        time.sleep(0.5 + random.random() * 0.5)
    return ("fail", dest, page_url)


def main():
    with open(MANIFEST, encoding="utf-8") as f:
        chapters = json.load(f)

    jobs = []
    for c in chapters:
        for i, rel in enumerate(c.get("pages", [])):
            dest = os.path.join(ROOT, rel.replace("/", os.sep))
            if valid(dest):
                continue
            page_url = c["page_urls"][i] if i < len(c.get("page_urls", [])) else ""
            if not page_url:
                page_url = CDNS[0] + "/" + rel
            jobs.append((dest, rel_of(page_url), page_url))

    log("待修补: %d 页" % len(jobs))
    if not jobs:
        return

    fixed = failed = 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        for status, dest, info in (f.result() for f in as_completed(
                [ex.submit(fix_one, j) for j in jobs])):
            if status == "fixed":
                fixed += 1
            else:
                failed += 1
                log("  仍未修复: %s" % os.path.basename(dest))
    log("修补完成: 成功 %d, 失败 %d" % (fixed, failed))

    total = 0
    for c in chapters:
        ok = [p for p in c.get("pages", [])
              if valid(os.path.join(ROOT, p.replace("/", os.sep)))]
        c["page_count"] = len(ok)
        total += len(ok)
    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(chapters, f, ensure_ascii=False, indent=1)
    log("全部有效页面: %d" % total)


if __name__ == "__main__":
    sys.exit(main())
