#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v2.19.3 发布上传器：一次把「更新包 + APK + Windows 绿色版 + 源代码」全传到 GitHub Release。

用法（在仓库根目录）：
    python3 packaging/upload_release.py --version 2.19.3 \
        --changelog changelog_v2.19.3.md \
        --files releases/zombie_survivor_v2.19.3_update.zip \
                /path/zombie_survivor_android_v2.19.3.apk \
                /path/ZombieSurvivor-windows-x64.zip \
                releases/zombie_survivor_v2.19.3_source.zip

token 从 git remote url 里取（与历史流程一致），不落盘、不打印。
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.request

REPO = "amo4372/zombie_survivor"


def git_token():
    url = subprocess.check_output(["git", "remote", "get-url", "origin"], text=True).strip()
    m = re.match(r"https://([^@]+)@github\.com/", url)
    if not m:
        sys.exit("无法从 origin 取到 token")
    cred = m.group(1)
    return cred.split(":", 1)[-1] if ":" in cred else cred


def api(url, token, data=None, ctype="application/json", method=None):
    headers = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json"}
    if ctype:
        headers["Content-Type"] = ctype
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.load(r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True)
    ap.add_argument("--changelog", required=True)
    ap.add_argument("--files", nargs="+", required=True)
    ap.add_argument("--name", default="")
    args = ap.parse_args()

    token = git_token()
    ver = args.version
    body = open(args.changelog, encoding="utf-8").read()
    title = args.name or f"v{ver}"
    rel = api(f"https://api.github.com/repos/{REPO}/releases", token,
              data=json.dumps({
                  "tag_name": f"v{ver}",
                  "target_commitish": "main",
                  "name": title,
                  "body": body,
                  "draft": False,
                  "prerelease": False,
              }).encode())
    rid = rel["id"]
    print(f"release {rid}  v{ver}")
    for path in args.files:
        if not os.path.exists(path):
            sys.exit(f"缺少产物: {path}")
        name = os.path.basename(path)
        asset = api(
            f"https://uploads.github.com/repos/{REPO}/releases/{rid}/assets?name={name}",
            token, data=open(path, "rb").read(), ctype="application/octet-stream")
        print(f"  asset {asset['id']}  {name}  {asset['size']} bytes")
    print("done")


if __name__ == "__main__":
    main()
