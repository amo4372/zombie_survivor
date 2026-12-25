#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把历史 Release 里的 Windows 绿色版换成「不含内部资料」的替换版。

背景：v2.19.4 之前的绿色版把仓库整棵树打了进去，里面有技术设计文档 (.docx)、
几十份 changelog、平衡表、开发/发布脚本。这些是内部资料，不该发给玩家。
这里对指定的 release 就地替换同名资产（删除旧的 → 上传新的），版本号与游戏内容
都不动，只换掉包里被多带进去的文件。

用法：
    python3 packaging/win-portable/repair_portable_assets.py 2.19.3 2.19.4
    python3 packaging/win-portable/repair_portable_assets.py --all   # 扫所有 release
选项：
    --dry-run   只报告会删掉哪些文件，不上传
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from clean_payload import strip_zip, list_zip  # noqa: E402

REPO = "amo4372/zombie_survivor"
ASSET_NAME = "ZombieSurvivor-windows-x64.zip"


def git_token():
    url = subprocess.check_output(["git", "remote", "get-url", "origin"], text=True).strip()
    m = re.match(r"https://([^@]+)@github\.com/", url)
    if not m:
        sys.exit("无法从 origin 取到 token")
    cred = m.group(1)
    return cred.split(":", 1)[-1] if ":" in cred else cred


def api(url, token, data=None, ctype="application/json", method=None, raw=False):
    headers = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json"}
    if ctype:
        headers["Content-Type"] = ctype
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=600) as r:
        if raw:
            return r.read()
        body = r.read()
        return json.loads(body) if body else {}


def download(url, path):
    req = urllib.request.Request(url, headers={"Accept": "application/octet-stream"})
    with urllib.request.urlopen(req, timeout=600) as r, open(path, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
    return os.path.getsize(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("versions", nargs="*", help="要修的版本号，如 2.19.3")
    ap.add_argument("--all", action="store_true", help="扫描所有 release")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--keep", default="/tmp/repair_portable", help="修好的替换包存放目录")
    args = ap.parse_args()

    token = git_token()
    releases = api(f"https://api.github.com/repos/{REPO}/releases?per_page=100", token)
    targets = []
    for rel in releases:
        tag = rel["tag_name"].lstrip("v")
        if not args.all and tag not in args.versions:
            continue
        for a in rel["assets"]:
            if a["name"] == ASSET_NAME:
                targets.append((tag, a, rel["id"]))
                break
    if not targets:
        sys.exit("没找到要修的 Windows 资产")

    os.makedirs(args.keep, exist_ok=True)
    for tag, asset, rel_id in targets:
        print(f"== v{tag}  asset {asset['id']}  {asset['size']} bytes ==")
        tmp_in = os.path.join(args.keep, f"v{tag}_old.zip")
        if not os.path.exists(tmp_in) or os.path.getsize(tmp_in) != asset["size"]:
            download(asset["browser_download_url"], tmp_in)
        dirty = list_zip(tmp_in)
        print(f"   内部文件 {len(dirty)} 项（示例：{', '.join(dirty[:3])}）")
        if args.dry_run:
            continue
        out = os.path.join(args.keep, f"ZombieSurvivor-windows-x64_v{tag}_clean.zip")
        removed = strip_zip(tmp_in, out)
        print(f"   已剔除 {len(removed)} 项 -> {out}  {os.path.getsize(out)} bytes")

        # 先把旧资产改名（防止上传失败时整包消失），再上传新的，最后删掉旧的占位
        api(f"https://api.github.com/repos/{REPO}/releases/assets/{asset['id']}",
            token, data=json.dumps({"name": ASSET_NAME + ".deprecated"}).encode(),
            method="PATCH")
        print(f"   旧资产已改名为 {ASSET_NAME}.deprecated")

        url = (f"https://uploads.github.com/repos/{REPO}/releases/{rel_id}"
               f"/assets?name={ASSET_NAME}")
        new_asset = api(url, token, data=open(out, "rb").read(),
                        ctype="application/octet-stream")
        print(f"   新资产 {new_asset['id']}  {new_asset['size']} bytes  "
              f"{new_asset['browser_download_url']}")

        api(f"https://api.github.com/repos/{REPO}/releases/assets/{asset['id']}",
            token, method="DELETE")
        print(f"   旧资产已删除")


if __name__ == "__main__":
    main()
