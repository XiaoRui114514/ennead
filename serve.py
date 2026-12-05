#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地静态服务器：启动后浏览器打开即用（localStorage 阅读进度可正常保存）。"""
import os
import socket
import sys
import threading
import webbrowser
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

ROOT = os.path.dirname(os.path.abspath(__file__))


def free_port(preferred=8765):
    for p in range(preferred, preferred + 40):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    return preferred


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def end_headers(self):
        self.send_header("Cache-Control", "public, max-age=86400")
        super().end_headers()

    def log_message(self, fmt, *args):
        pass


def main():
    try:
        import build_reader
        build_reader.main()
    except Exception as e:  # noqa: BLE001
        print("生成 data.js 失败：%s" % e)

    port = free_port(8765)
    url = "http://127.0.0.1:%d/index.html" % port
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print("Ennead 阅读器: %s" % url)
    print("关闭本窗口即停止服务。")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
    finally:
        srv.server_close()


if __name__ == "__main__":
    sys.exit(main())
