# v2.16.6 · 移动端网络与运行时修复

这一版没有动战斗数值，全部在补「手机/便携版跑不起来」的坑。

## 修复

- **安卓版一进游戏就崩（pygame 载入失败）**
  之前打包进去的 pygame 扩展库是把 bionic 的静态 libc（含 `malloc`、`pthread_create`、
  `gwp_asan`、静态 TLS 布局）整块链进了每一个 `.so`，安卓加载器因此拒绝：
  先报 `cannot locate symbol 'PyExc_RuntimeError'`，补上 `libpython` 依赖后又报
  `TLS symbol ... using IE access model`。现在改用 NDK clang 重新交叉编译全部 45 个模块，
  只依赖 `libc.so / libdl.so / libSDL2.so`，不再自带一份 libc。

- **自动更新报 SSL 证书错误**
  交叉编译的 CPython 不读系统 CA 库，`urllib` 直接 `CERTIFICATE_VERIFY_FAILED`。
  现在随包放一份完整 CA 库 `assets/certs/cacert.pem`，启动时写入
  `SSL_CERT_FILE` / `SSL_CERT_DIR`，所有 `urlopen` 自动生效，无需改调用点。
  新增 `netcert.py`（含 `test_tls()` 握手自检）。

## 兼容

- 热更新包结构与上一版一致，覆盖解压即可。
- 存档、模组、数值库格式未变。
