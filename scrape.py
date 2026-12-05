#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Ennead (manganato.gg) 全章节图片抓取器
- 章节列表: https://www.manganato.gg/api/manga/ennead/chapters
- 章节页:   https://www.manganato.gg/manga/ennead/chapter-x  -> var cdns / var chapterImages
- 输出:     images/<序号>_<slug>/<页码>.webp + data/chapters.json
断点续抓：已存在且校验通过的文件跳过；单页 404 时自动换镜像 CDN。
"""
import json
import os
import re
import sys
import time
import random
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = "https://www.manganato.gg"
SLUG = "ennead"
ROOT = os.path.dirname(os.path.abspath(__file__))
IMG_ROOT = os.path.join(ROOT, "images")
DATA_DIR = os.path.join(ROOT, "data")
MANIFEST = os.path.join(DATA_DIR, "chapters.json")
RAW_LIST = os.path.join(DATA_DIR, "chapters_raw.json")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
IMG_HEADERS = {
    "User-Agent": UA,
    "Referer": BASE + "/",
    "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
}
HTML_HEADERS = {
    "User-Agent": UA,
    "Referer": BASE + "/manga/" + SLUG,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}
API_HEADERS = dict(HTML_HEADERS)
API_HEADERS["X-Requested-With"] = "XMLHttpRequest"

MAGIC = (b"RIFF", b"\xff\xd8\xff", b"\x89PNG", b"GIF8")
MIRRORS = [
    "https://imgs-2.2xstorage.com",
    "https://img-r1.2xstorage.com",
    "https://imgs-1.2xstorage.com",
    "https://img-r2.2xstorage.com",
]
WORKERS = 24


def log(*a):
    print(*a, flush=True)


def fetch(url, headers, retries=4, timeout=60):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            if len(data) < 32:
                raise IOError("payload too small: %d" % len(data))
            return data
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(0.7 * (i + 1) + random.random() * 0.4)
    raise IOError("fetch failed %s: %s" % (url, last))


# ---------------------------------------------------------------- 章节列表
def get_chapters():
    os.makedirs(DATA_DIR, exist_ok=True)
    url = "%s/api/manga/%s/chapters?limit=500&offset=0" % (BASE, SLUG)
    try:
        obj = json.loads(fetch(url, API_HEADERS).decode("utf-8", "replace"))
        chs = obj["data"]["chapters"]
        if not chs:
            raise ValueError("empty chapter list")
        with open(RAW_LIST, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
        log("章节列表: 在线获取 %d 章" % len(chs))
    except Exception as e:  # noqa: BLE001
        log("在线获取失败(%s)，尝试缓存" % e)
        with open(RAW_LIST, encoding="utf-8") as f:
            chs = json.load(f)["data"]["chapters"]
        log("章节列表: 缓存 %d 章" % len(chs))
    return sorted(chs, key=lambda c: (float(c.get("chapter_num") or 0), c.get("chapter_slug", "")))


# ---------------------------------------------------------------- 章节页面
RE_CDNS = re.compile(r"var\s+cdns\s*=\s*(\[.*?\])\s*;", re.S)
RE_IMGS = re.compile(r"var\s+chapterImages\s*=\s*(\[.*?\])\s*;", re.S)
RE_IMG_TAG = re.compile(r"<img[^>]+src=['\"]([^'\"]+)['\"]", re.I)


def chapter_image_urls(chapter):
    html = fetch("%s/manga/%s/%s" % (BASE, SLUG, chapter["chapter_slug"]),
                 HTML_HEADERS).decode("utf-8", "replace")
    cdns = []
    m = RE_CDNS.search(html)
    if m:
        try:
            cdns = json.loads(m.group(1))
        except Exception:  # noqa: BLE001
            cdns = re.findall(r'"(https?:[^"]+)"', m.group(1))
    cdn = cdns[0] if cdns else MIRRORS[0]

    paths = []
    m = RE_IMGS.search(html)
    if m:
        try:
            paths = json.loads(m.group(1))
        except Exception:  # noqa: BLE001
            paths = re.findall(r'"([^"]+)"', m.group(1))

    urls = []
    if paths:
        for p in paths:
            p = p.replace("\\/", "/").lstrip("/")
            urls.append(p if p.startswith("http") else cdn.rstrip("/") + "/" + p)
        return urls

    for src in RE_IMG_TAG.findall(html):
        u = src.replace("&amp;", "&")
        if not u.startswith("http"):
            continue
        if "/img." in u or "logo" in u or "loading" in u or "avatar" in u:
            continue
        if u not in urls:
            urls.append(u)
    return urls


# ---------------------------------------------------------------- 下载
def valid_image(path):
    try:
        if os.path.getsize(path) < 32:
            return False
        with open(path, "rb") as f:
            head = f.read(16)
        return any(head.startswith(m) for m in MAGIC)
    except OSError:
        return False


def mirror_candidates(url):
    out = [url]
    i = url.find("://")
    if i < 0:
        return out
    j = url.find("/", i + 3)
    if j < 0:
        return out
    rel = url[j:]
    for m in MIRRORS:
        u = m + rel
        if u not in out:
            out.append(u)
    return out


def download_one(job):
    url, dest = job
    if valid_image(dest):
        return ("skip", dest, 0)
    tmp = dest + ".part"
    err = "no candidate"
    for cand in mirror_candidates(url):
        try:
            data = fetch(cand, IMG_HEADERS, retries=2)
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, dest)
            return ("ok", dest, len(data))
        except Exception as e:  # noqa: BLE001
            err = str(e)
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
    return ("fail", dest, err)


def main():
    os.makedirs(IMG_ROOT, exist_ok=True)
    os.makedirs(DATA_DIR, exist_ok=True)

    chapters = get_chapters()
    manifest = []
    if os.path.exists(MANIFEST):
        try:
            with open(MANIFEST, encoding="utf-8") as f:
                manifest = json.load(f)
        except Exception:  # noqa: BLE001
            manifest = []
    known = {c["id"]: c for c in manifest}

    def build_rec(idx, ch):
        cid = "%04d" % idx
        rec = known.get(cid)
        if rec and rec.get("page_urls"):
            return rec
        try:
            urls = chapter_image_urls(ch)
        except Exception as e:  # noqa: BLE001
            log("   解析失败 %s: %s" % (ch["chapter_slug"], e))
            urls = []
        return {
            "id": cid,
            "chapter": ch.get("chapter_name") or ch["chapter_slug"],
            "num": ch.get("chapter_num"),
            "slug": ch["chapter_slug"],
            "chapter_url": "%s/manga/%s/%s" % (BASE, SLUG, ch["chapter_slug"]),
            "server": "2xstorage",
            "page_urls": urls,
            "pages": [],
            "updated_at": ch.get("updated_at"),
        }

    jobs_meta = [None] * len(chapters)
    done_n = 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(build_rec, i, ch): i for i, ch in enumerate(chapters, start=1)}
        for fut in as_completed(futs):
            i = futs[fut]
            jobs_meta[i - 1] = fut.result()
            done_n += 1
            if done_n % 20 == 0 or done_n == len(chapters):
                log("  解析进度 %d/%d" % (done_n, len(chapters)))
    log("清单解析完成: %d 章, 共 %d 页" %
        (len(jobs_meta), sum(len(r["page_urls"]) for r in jobs_meta)))

    tasks = []
    for rec in jobs_meta:
        folder = os.path.join(IMG_ROOT, "%s_%s" % (rec["id"], rec["slug"]))
        os.makedirs(folder, exist_ok=True)
        rel_pages = []
        for i, u in enumerate(rec["page_urls"]):
            ext = ".webp"
            low = u.split("?")[0].lower()
            for cand in (".webp", ".jpg", ".jpeg", ".png", ".gif", ".avif"):
                if low.endswith(cand):
                    ext = cand
                    break
            name = "%03d%s" % (i + 1, ext)
            rel = "images/%s_%s/%s" % (rec["id"], rec["slug"], name)
            rel_pages.append(rel)
            tasks.append((u, os.path.join(ROOT, rel.replace("/", os.sep))))
        rec["pages"] = rel_pages

    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(jobs_meta, f, ensure_ascii=False, indent=1)

    log("开始下载: %d 个文件 (workers=%d)" % (len(tasks), WORKERS))
    ok = skip = fail = 0
    failed = []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(download_one, t) for t in tasks]
        for n, fut in enumerate(as_completed(futs), 1):
            status, dest, info = fut.result()
            if status == "ok":
                ok += 1
            elif status == "skip":
                skip += 1
            else:
                fail += 1
                failed.append(dest)
            if n % 250 == 0 or n == len(futs):
                log("  进度 %d/%d | 新下 %d 跳过 %d 失败 %d | %.0fs" %
                    (n, len(futs), ok, skip, fail, time.time() - t0))

    if failed:
        log("重试 %d 个失败文件" % len(failed))
        retry = [(u, d) for u, d in tasks if d in set(failed)]
        ok2 = 0
        with ThreadPoolExecutor(max_workers=8) as ex:
            for status, dest, info in ex.map(download_one, retry):
                if status in ("ok", "skip"):
                    ok2 += 1
                else:
                    log("  仍失败: %s (%s)" % (dest, info))
        log("重试成功 %d / %d" % (ok2, len(retry)))

    total_pages = 0
    missing_chapters = []
    for rec in jobs_meta:
        exist = sum(1 for rel in rec["pages"]
                    if valid_image(os.path.join(ROOT, rel.replace("/", os.sep))))
        rec["page_count"] = exist
        total_pages += exist
        if exist == 0:
            missing_chapters.append(rec["slug"])
    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(jobs_meta, f, ensure_ascii=False, indent=1)

    log("=" * 60)
    log("完成: 章节 %d, 已下载页面 %d, 空章节 %d" %
        (len(jobs_meta), total_pages, len(missing_chapters)))
    if missing_chapters:
        log("空章节: %s" % ", ".join(missing_chapters[:20]))


if __name__ == "__main__":
    sys.exit(main())
