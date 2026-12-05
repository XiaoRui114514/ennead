#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
按已恢复的章节清单（data/_chapters_from_api.json）从 2xstorage CDN 重抓全部页面。
图片路径规律: https://<mirror>/ennead/<章号>/<页码索引>.webp，索引从 0 连续。
输出目录: images/<序号>_<slug>/<页码>.webp  + data/chapters.json
"""
import json
import os
import sys
import time
import urllib.request
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.abspath(__file__))
IMG_ROOT = os.path.join(ROOT, "images")
DATA_DIR = os.path.join(ROOT, "data")
MANIFEST = os.path.join(DATA_DIR, "chapters.json")
SOURCE = os.path.join(DATA_DIR, "_chapters_from_api.json")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
HEADERS = {
    "User-Agent": UA,
    "Referer": "https://www.manganato.gg/",
    "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
}
MIRRORS = [
    "https://imgs-2.2xstorage.com",
    "https://img-r1.2xstorage.com",
    "https://imgs-1.2xstorage.com",
    "https://img-r2.2xstorage.com",
]
MAGIC = (b"RIFF", b"\xff\xd8\xff", b"\x89PNG", b"GIF8")
WORKERS = 32
MAX_PAGES = 220


def log(*a):
    print(*a, flush=True)


def num_str(num):
    s = ("%.1f" % float(num)).rstrip("0").rstrip(".")
    return s or "0"


def get(url, timeout=30):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def valid(data):
    return len(data) >= 32 and any(data.startswith(x) for x in MAGIC)


def fetch_page(num, idx, prefer=0):
    ns = num_str(num)
    order = MIRRORS[prefer:] + MIRRORS[:prefer]
    for m in order:
        try:
            data = get("%s/ennead/%s/%d.webp" % (m, ns, idx))
            if valid(data):
                return data, MIRRORS.index(m)
        except urllib.error.HTTPError:
            continue
        except Exception:  # noqa: BLE001
            continue
    return None, prefer


def grab_chapter(ch):
    num = float(ch["chapter_num"])
    slug = ch["chapter_slug"]
    pages = []
    miss = 0
    idx = 0
    prefer = 0
    while idx < MAX_PAGES and miss < 3:
        data, prefer = fetch_page(num, idx, prefer)
        if data:
            pages.append(data)
            miss = 0
        else:
            pages.append(None)
            miss += 1
        idx += 1
    # 丢掉尾部连续缺失
    while pages and pages[-1] is None:
        pages.pop()
    return slug, pages


def main():
    os.makedirs(IMG_ROOT, exist_ok=True)
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(SOURCE, encoding="utf-8") as f:
        chapters_meta = json.load(f)
    chapters_meta.sort(key=lambda c: float(c["chapter_num"]))
    log("待抓章节: %d" % len(chapters_meta))

    t0 = time.time()
    results = {}
    done = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = {ex.submit(grab_chapter, c): c for c in chapters_meta}
        for fut in as_completed(futs):
            slug, pages = fut.result()
            results[slug] = pages
            done += 1
            if done % 10 == 0 or done == len(futs):
                got = sum(len([p for p in v if p]) for v in results.values())
                log("  %d/%d 章，%d 页，%.0fs" % (done, len(futs), got, time.time() - t0))

    manifest = []
    total = 0
    gaps = 0
    for i, meta in enumerate(chapters_meta, 1):
        slug = meta["chapter_slug"]
        pages = results.get(slug) or []
        real = [p for p in pages if p]
        if not real:
            log("  空章节: %s" % slug)
            continue
        ch_id = "%04d" % i
        folder = os.path.join(IMG_ROOT, "%s_%s" % (ch_id, slug))
        os.makedirs(folder, exist_ok=True)
        rel_pages = []
        url_pages = []
        n = 0
        for idx, data in enumerate(pages):
            if data is None:
                gaps += 1
                continue
            n += 1
            name = "%03d.webp" % n
            with open(os.path.join(folder, name), "wb") as f:
                f.write(data)
            rel_pages.append("images/%s_%s/%s" % (ch_id, slug, name))
            url_pages.append("%s/ennead/%s/%d.webp" % (MIRRORS[0], num_str(meta["chapter_num"]), idx))
        manifest.append({
            "id": ch_id,
            "chapter": meta.get("chapter_name") or ("Chapter " + num_str(meta["chapter_num"])),
            "num": meta["chapter_num"],
            "slug": slug,
            "chapter_url": "https://www.manganato.gg/manga/ennead/" + slug,
            "server": "2xstorage",
            "page_urls": url_pages,
            "pages": rel_pages,
            "page_count": len(rel_pages),
            "updated_at": meta.get("updated_at"),
        })
        total += len(rel_pages)

    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)

    log("=" * 60)
    log("完成: %d 章 / %d 页 / 中间缺页 %d / %.0fs" %
        (len(manifest), total, gaps, time.time() - t0))
    for probe, expect in ((0.8, 30), (1.0, 38), (120.0, 42), (132.1, 80),
                          (140.0, 46), (212.5, 15), (77.1, 1)):
        hit = next((c for c in manifest if abs(float(c["num"]) - probe) < 1e-6), None)
        if hit:
            flag = "" if expect is None else ("  OK" if hit["page_count"] == expect else "  期望 %d" % expect)
            log("  校验 %-7s %3d 页%s" % (num_str(probe), hit["page_count"], flag))


if __name__ == "__main__":
    sys.exit(main())
