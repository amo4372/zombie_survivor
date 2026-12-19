# -*- coding: utf-8 -*-
"""HTTPS 证书链适配（v2.16.6）

背景：安卓启动器里的 CPython 是自带 OpenSSL 的交叉编译版，它不读系统的
CA 证书库（也没有 `certifi`），所以 `urllib` 一发 HTTPS 请求就报

    [SSL: CERTIFICATE_VERIFY_FAILED] unable to get local issuer certificate

自动更新、节点测速、公告拉取全都会失败。桌面 Windows/Linux 一般没这个问题，
但 Windows 便携版（随身 CPython）同样可能缺 CA。

做法：随包放一份完整的 CA 库 `assets/certs/cacert.pem`，启动时把它写进
`SSL_CERT_FILE` / `SSL_CERT_DIR` 两个环境变量。Python 的
`ssl.create_default_context()`（也就是 urllib 默认用的那个）在
`set_default_verify_paths()` 时会读这两个变量，所以所有 `urllib.request.urlopen`
都不用改代码就自动生效。
"""

import os
import ssl

_BUNDLE_REL = os.path.join("assets", "certs", "cacert.pem")
_installed_path = None


def ca_bundle_path():
    """返回随包 CA 库的绝对路径；不存在返回 None。"""
    try:
        import platform_utils
        root = platform_utils.code_root()
    except Exception:
        root = os.path.dirname(os.path.abspath(__file__))
    p = os.path.join(root, _BUNDLE_REL)
    return p if os.path.isfile(p) else None


def install_ca_bundle(force=False):
    """把随包 CA 库注入环境变量。返回生效的路径（没有则 None）。

    幂等：已经设置过且文件存在时直接返回，重复调用无副作用。
    """
    global _installed_path
    if _installed_path and not force and os.environ.get("SSL_CERT_FILE") == _installed_path:
        return _installed_path

    path = ca_bundle_path()
    if not path:
        return None

    # 用户/环境已经显式指定了可用的 CA，就不要覆盖
    if not force:
        cur = os.environ.get("SSL_CERT_FILE")
        if cur and os.path.isfile(cur):
            _installed_path = cur
            return cur

    os.environ["SSL_CERT_FILE"] = path
    os.environ["SSL_CERT_DIR"] = os.path.dirname(path)
    # 部分第三方库（requests / pip 风格）也会看这两个
    os.environ.setdefault("REQUESTS_CA_BUNDLE", path)
    os.environ.setdefault("CURL_CA_BUNDLE", path)
    _installed_path = path
    return path


def test_tls(host="github.com", timeout=8):
    """做一次真实握手自检，返回 (ok, 说明)。供诊断页/自测使用。"""
    path = install_ca_bundle()
    try:
        ctx = ssl.create_default_context(cafile=path) if path else ssl.create_default_context()
        with __import__("socket").create_connection((host, 443), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                cert = ssock.getpeercert() or {}
                issuer = dict(x[0] for x in cert.get("issuer", ()))
                return True, "OK %s via %s" % (issuer.get("organizationName", "?"), path or "system")
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e)
