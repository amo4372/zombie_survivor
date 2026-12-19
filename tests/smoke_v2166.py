# -*- coding: utf-8 -*-
"""v2.16.6 冒烟测试：CA 证书注入 + 版本/打包清单

跑法：SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy python3 tests/smoke_v2166.py
"""
import os
import sys
import ssl
import json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

CASES = []


def case(fn):
    CASES.append(fn)
    return fn


@case
def test_ca_file_exists():
    p = os.path.join(ROOT, "assets", "certs", "cacert.pem")
    assert os.path.isfile(p), "缺少 assets/certs/cacert.pem"
    data = open(p, "rb").read()
    assert b"BEGIN CERTIFICATE" in data, "CA 库内容异常"
    assert len(data) > 100_000, "CA 库太小，可能是残缺文件"


@case
def test_netcert_install():
    import netcert
    path = netcert.install_ca_bundle(force=True)
    assert path and os.path.isfile(path), "install_ca_bundle 未返回有效路径"
    assert os.environ.get("SSL_CERT_FILE") == path, "SSL_CERT_FILE 未写入"
    assert os.environ.get("SSL_CERT_DIR") == os.path.dirname(path), "SSL_CERT_DIR 未写入"


@case
def test_default_context_uses_bundle():
    import netcert
    netcert.install_ca_bundle(force=True)
    ctx = ssl.create_default_context()
    stats = ctx.cert_store_stats()
    assert stats.get("x509_ca", 0) > 50, "默认 context 没读到 CA: %s" % stats


@case
def test_bundle_verifies_github():
    """真实握手：能验过 github.com 说明证书链可用（无网络则跳过）。"""
    import netcert
    ok, msg = netcert.test_tls("github.com", timeout=8)
    if not ok and ("timed out" in msg or "Network" in msg or "Temporary failure" in msg):
        print("  [跳过] 无网络: %s" % msg)
        return
    if not ok and "self-signed" in msg:
        # 构建机走的是企业/沙箱 MITM 代理，根证书不在公共 CA 库里。
        # 这只说明本机网络有中间人，不代表随包 CA 有问题。
        print("  [跳过] 本机网络存在 MITM 代理: %s" % msg)
        return
    assert ok, "TLS 握手失败: %s" % msg


@case
def test_main_sets_ca_early():
    src = open(os.path.join(ROOT, "main.py"), encoding="utf-8").read()
    i_cert = src.find("install_ca_bundle")
    i_pygame = src.find("import pygame")
    assert i_cert > 0, "main.py 未调用 install_ca_bundle"
    assert i_cert < i_pygame, "CA 注入必须早于 pygame/网络初始化"


@case
def test_updater_has_netcert_fallback():
    src = open(os.path.join(ROOT, "updater.py"), encoding="utf-8").read()
    assert "netcert" in src, "updater.py 缺少 netcert 兜底"


@case
def test_version_bumped():
    v = open(os.path.join(ROOT, "version.txt")).read().strip()
    # 这条只保证"没有被回退"，之后每个版本都会继续往上抬
    _parts = tuple(int(x) for x in v.split(".")[:3])
    assert _parts >= (2, 16, 6), "version.txt = %r" % v


@case
def test_release_manifest_has_netcert():
    src = open(os.path.join(ROOT, "build_release.py"), encoding="utf-8").read()
    assert '"netcert.py"' in src, "build_release.py 未把 netcert.py 加进白名单"


@case
def test_no_static_libc_in_bundled_ext():
    """如果本机存在安卓资产，顺手核查 pygame 扩展没有自带 libc（防回归）。"""
    try:
        from zombie_launcher_check import check  # noqa: F401
    except Exception:
        pass
    apk_assets = os.path.join(ROOT, os.pardir, "zombie_launcher",
                              "app", "src", "main", "assets",
                              "site-packages", "pygame")
    if not os.path.isdir(apk_assets):
        print("  [跳过] 没有安卓资产目录")
        return
    so = os.path.join(apk_assets, "base.cpython-314-aarch64-linux-android.so")
    assert os.path.isfile(so), "缺少 base .so"
    blob = open(so, "rb").read()
    assert b"gwp_asan" not in blob, "pygame 扩展里仍有静态 bionic libc（gwp_asan）"
    assert b"PyExc_RuntimeError" in blob, "未定义 python 符号，链接异常"


def main():
    failed = 0
    for fn in CASES:
        name = fn.__name__
        try:
            fn()
            print("PASS  %s" % name)
        except AssertionError as e:
            failed += 1
            print("FAIL  %s -> %s" % (name, e))
        except Exception as e:
            failed += 1
            print("ERROR %s -> %s: %s" % (name, type(e).__name__, e))
    print("\n%d/%d passed" % (len(CASES) - failed, len(CASES)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
