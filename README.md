# ennead

Ennead（九柱神）本地漫画阅读器 — 从 [manganato.gg/manga/ennead](https://www.manganato.gg/manga/ennead) 抓取的全章节离线版。

**235 章 / 8275 页**，图片全部在 `images/`，用 `index.html` 直接读。

## 打开方式

- **在线**：仓库开启 GitHub Pages 后访问 `https://<用户名>.github.io/ennead/`
- **本地（推荐）**：双击 `启动阅读器.bat` → 起本地服务并打开浏览器（`http://127.0.0.1:8765/index.html`）。
  用本地服务打开时浏览器一定允许 `localStorage`，阅读进度保存最可靠。
  也可以直接双击 `index.html`（部分浏览器会限制 `file://` 页面的本地存储，此时进度可能只在本页有效）。

## 功能

- 滚动 / 单页双模式，条漫连续阅读或整页翻页
- 记忆阅读位置：章节 + 页码 + 模式 + 列宽，下次打开自动跳回
- 目录侧栏、章节搜索、已读标记、进度条
- 深链书签：`index.html#/c/120/p/5`、`index.html?ch=120&page=5`
- 快捷键：`←/→` 翻页、`J/K` 切章、`M` 切模式、`L` 目录、`R` 续读、`F` 全屏

## 目录结构

```
ennead/
├─ index.html          阅读器（零依赖单文件）
├─ data.js             章节索引（235 章 / 8275 页，含每页宽高）
├─ images/             <序号>_<slug>/<页码>.webp，共 235 个目录
├─ data/
│  ├─ chapters.json    章节清单（章节名、slug、页面 URL、本地路径）
│  ├─ sizes.json       每页宽高缓存（滚动定位不跳动）
│  └─ _chapters_from_api.json  站点 API 的章节原始清单
├─ scrape.py           从站点抓章节页 + 下载图片（断点续抓、多镜像回退）
├─ restore.py          CDN 直连恢复：站点被 Cloudflare 拦截时按章号直接抓图
├─ repair.py           修补缺失/损坏页面
├─ build_reader.py     生成 data.js（纯标准库解析 webp/jpg/png 尺寸）
├─ serve.py            本地静态服务器
└─ 启动阅读器.bat       一键启动
```

## 更新

```powershell
python scrape.py        # 站点可访问时：补新章节、补缺图（已下载的会跳过）
python repair.py        # 少数页面在各镜像间不一致时修补
python build_reader.py  # 重新生成 data.js
```

站点被 Cloudflare 拦截（章节页 403）时，图片 CDN 通常仍可用，走备用链路：

```powershell
# 章节清单可从 API 经只读代理取得，然后按章号直接从 CDN 抓图
python restore.py
python build_reader.py
```

## 说明

- 图片来源 manganato.gg 的 2xstorage CDN，同一页在 `imgs-2` / `img-r1` 等镜像上不完全一致，脚本会逐个镜像重试。
- `data.js` 里写好了每页宽高，滚动模式下未加载的图片也占正确高度，恢复阅读位置不会错位。
- 阅读进度键：`localStorage['ennead.reader.v1']`，清掉即重置进度。
