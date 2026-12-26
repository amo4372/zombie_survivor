# GitHub Actions 冒烟流水线（待启用）

`smoke.yml` 不能直接用当前 PAT 推送（令牌缺 `workflow` scope，GitHub 会拒绝创建/更新
`.github/workflows/*`）。启用方式二选一：

1. 网页上添加：GitHub → 仓库 → Add file → Create new file，路径填 `.github/workflows/smoke.yml`，
   把本目录 `smoke.yml` 内容粘进去即可。
2. 换一个有 `workflow` scope 的 Personal Access Token，然后：
   `mkdir -p .github/workflows && cp packaging/github-workflows/smoke.yml .github/workflows/`

跑的内容：无头模式下 import 冒烟 + `tests/smoke_v2220` / `smoke_v2210` / `smoke_v2202`。
