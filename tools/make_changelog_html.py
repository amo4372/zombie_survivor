#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把结构化更新日志 JSON 生成单文件、离线、手机适配的 HTML。

用法：
    python3 tools/make_changelog_html.py \
        docs/changelog/changelog.json \
        docs/changelog/丧尸幸存者_更新日志.html

设计：深色游戏风、无外部 CDN/字体/图片，双击即可打开，也能直接发到手机。
"""
from __future__ import annotations

import argparse
import datetime
import html
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CATS = {
    "fix":    ("修复", "#ff6b6b", "🛠️"),
    "add":    ("新增", "#4dabf7", "✨"),
    "improve":("优化", "#69db7c", "⚡"),
    "remove": ("移除", "#ffa94d", "🗑️"),
    "pack":   ("打包/兼容", "#b197fc", "📦"),
    "test":   ("测试", "#63e6be", "🧪"),
    "tool":   ("工具", "#74c0fc", "🧰"),
    "security":("安全", "#f783ac", "🔒"),
}

STATUS = {
    "release": ("已交付测试 · 未发布", "#ffd43b"),
    "dev": ("内部开发中 · 未发布", "#ff8787"),
    "published": ("已发布", "#51cf66"),
}


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""))


def render_section(sec: dict) -> str:
    cat = sec.get("cat", "improve")
    label, color, icon = CATS.get(cat, (sec.get("title", "更新"), "#adb5bd", "•"))
    items = []
    for it in sec.get("items", []):
        if isinstance(it, str):
            it = {"text": it}
        # 把类别写到每个 item，供筛选
        it["_cat"] = cat
        text = esc(it.get("text", ""))
        detail = it.get("detail")
        if detail:
            items.append(
                '<li class="item" data-cat="%s">'
                '<div class="item-text">%s</div>'
                '<details class="detail"><summary>详情</summary><div>%s</div></details>'
                '</li>' % (cat, text, esc(detail))
            )
        else:
            items.append('<li class="item" data-cat="%s">%s</li>' % (cat, text))
    return (
        '<section class="block" data-cat="%s">'
        '<h3><span class="cat-dot" style="background:%s"></span>'
        '<span class="cat-icon">%s</span>%s</h3>'
        '<ul class="items">%s</ul></section>'
        % (cat, color, icon, esc(sec.get("title") or label), "".join(items))
    )


def render_version(v: dict) -> str:
    status = v.get("status", "")
    tone = v.get("status_tone", "release")
    s_label, s_color = STATUS.get(tone, (status, "#adb5bd"))
    highlights = ""
    if v.get("highlights"):
        cards = []
        for h in v["highlights"]:
            cards.append(
                '<div class="hl-card"><div class="hl-icon">%s</div>'
                '<div class="hl-title">%s</div><div class="hl-desc">%s</div></div>'
                % (esc(h.get("icon", "•")), esc(h.get("title", "")), esc(h.get("desc", "")))
            )
        highlights = '<div class="hl-grid">%s</div>' % "".join(cards)

    sections = "".join(render_section(s) for s in v.get("sections", []))
    return (
        '<article class="version" id="v-%s">'
        '<header class="v-head">'
        '<div class="v-title-row"><h2>v%s</h2>'
        '<span class="badge" style="color:%s;border-color:%s">%s</span></div>'
        '<div class="v-meta">%s</div>'
        '<p class="v-summary">%s</p>'
        '</header>%s<div class="sections">%s</div></article>'
        % (
            esc(v.get("version", "")), esc(v.get("version", "")),
            s_color, s_color, esc(s_label),
            esc(v.get("date", "")),
            esc(v.get("summary", "")),
            highlights, sections,
        )
    )


def build_filter(versions: list) -> str:
    used = []
    for v in versions:
        for s in v.get("sections", []):
            c = s.get("cat", "improve")
            if c not in used:
                used.append(c)
    buttons = ['<button class="chip active" data-filter="all">全部</button>']
    for c in used:
        label, color, icon = CATS.get(c, (c, "#adb5bd", "•"))
        buttons.append(
            '<button class="chip" data-filter="%s" style="--chip:%s">%s %s</button>'
            % (c, color, icon, esc(label))
        )
    return '<div class="filter" id="filter">%s</div>' % "".join(buttons)


def render(data: dict) -> str:
    versions = data.get("versions", [])
    latest = data.get("latest") or (versions[0]["version"] if versions else "")
    body = "".join(render_version(v) for v in versions)
    today = datetime.date.today().isoformat()

    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>%s · 更新日志</title>
<style>
:root{
  --bg:#0d1016; --bg2:#141a23; --card:#171e29; --line:#253040;
  --txt:#e8edf4; --muted:#9aa7b8; --accent:#ff5c5c; --accent2:#ffb454;
  --ok:#51cf66; --radius:16px;
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:
  radial-gradient(1200px 500px at 80%% -10%%, rgba(255,92,92,.14), transparent 60%%),
  radial-gradient(900px 420px at -10%% 0%%, rgba(177,151,252,.10), transparent 55%%),
  var(--bg);
  color:var(--txt);
  font-family:"PingFang SC","Microsoft YaHei","Noto Sans CJK SC",system-ui,-apple-system,"Segoe UI",sans-serif;
  line-height:1.75;-webkit-font-smoothing:antialiased;padding-bottom:64px;}
.wrap{max-width:980px;margin:0 auto;padding:0 18px;}
.hero{padding:54px 0 22px;border-bottom:1px solid var(--line);margin-bottom:22px;}
.hero .kicker{color:var(--accent2);font-weight:700;letter-spacing:.18em;font-size:13px;text-transform:uppercase;}
.hero h1{font-size:clamp(30px,6vw,46px);margin:8px 0 6px;line-height:1.15;
  background:linear-gradient(90deg,#fff,#ffd0d0 55%%,#ffb454);-webkit-background-clip:text;background-clip:text;color:transparent;}
.hero p{color:var(--muted);margin:6px 0 0;font-size:15px;}
.hero .latest{display:inline-flex;align-items:center;gap:8px;margin-top:16px;
  background:var(--card);border:1px solid var(--line);border-radius:999px;padding:8px 16px;font-size:14px;}
.hero .latest b{color:var(--accent);font-size:16px;}
.filter{position:sticky;top:0;z-index:20;display:flex;gap:8px;flex-wrap:wrap;
  padding:12px 0;margin:0 -18px 18px;padding-left:18px;padding-right:18px;
  background:linear-gradient(180deg,rgba(13,16,22,.96) 70%%,rgba(13,16,22,0));backdrop-filter:blur(6px);}
.chip{appearance:none;border:1px solid var(--line);background:var(--bg2);color:var(--muted);
  border-radius:999px;padding:7px 14px;font-size:13px;cursor:pointer;transition:.15s;font-family:inherit;}
.chip:hover{color:var(--txt);border-color:var(--chip,var(--accent));}
.chip.active{color:#0d1016;background:var(--chip,var(--accent));border-color:var(--chip,var(--accent));font-weight:700;}
.version{background:linear-gradient(180deg,var(--card),#141a24);border:1px solid var(--line);
  border-radius:var(--radius);padding:24px 24px 10px;margin:0 0 26px;box-shadow:0 18px 50px rgba(0,0,0,.28);}
.v-head{border-bottom:1px dashed var(--line);padding-bottom:16px;margin-bottom:18px;}
.v-title-row{display:flex;align-items:center;gap:14px;flex-wrap:wrap;}
.v-title-row h2{margin:0;font-size:clamp(24px,4.4vw,32px);letter-spacing:.5px;}
.badge{font-size:12.5px;font-weight:700;border:1px solid;border-radius:999px;padding:4px 11px;white-space:nowrap;}
.v-meta{color:var(--muted);font-size:13.5px;margin-top:6px;}
.v-summary{margin:10px 0 0;color:#cfd8e6;font-size:15px;}
.hl-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin:18px 0 6px;}
.hl-card{background:var(--bg2);border:1px solid var(--line);border-radius:13px;padding:14px 15px;}
.hl-icon{font-size:22px;}
.hl-title{font-weight:700;margin:6px 0 4px;font-size:15px;}
.hl-desc{color:var(--muted);font-size:13.5px;line-height:1.65;}
.block{margin:18px 0;}
.block h3{display:flex;align-items:center;gap:9px;font-size:17px;margin:0 0 10px;}
.cat-dot{width:10px;height:10px;border-radius:50%%;box-shadow:0 0 12px currentColor;}
.cat-icon{font-size:16px;}
.items{list-style:none;margin:0;padding:0;}
.item{position:relative;padding:9px 0 9px 22px;border-bottom:1px solid rgba(37,48,64,.55);font-size:14.5px;}
.item:last-child{border-bottom:none;}
.item::before{content:"";position:absolute;left:4px;top:18px;width:7px;height:7px;border-radius:2px;
  background:var(--accent);opacity:.75;transform:rotate(45deg);}
.item-text{color:#e3e9f2;}
.detail{margin-top:7px;background:var(--bg2);border:1px solid var(--line);border-radius:10px;padding:8px 12px;font-size:13.5px;color:var(--muted);}
.detail summary{cursor:pointer;color:#c3cdda;font-weight:600;outline:none;}
.detail[open] summary{margin-bottom:6px;}
.detail div{padding-top:4px;}
.version.hidden,.block.hidden,.item.hidden{display:none;}
footer{color:var(--muted);text-align:center;font-size:12.5px;margin-top:30px;line-height:1.9;}
footer .sep{opacity:.4;margin:0 8px;}
@media (max-width:600px){
  .version{padding:18px 16px 6px;border-radius:14px;}
  .hero{padding:38px 0 16px;}
  .item{font-size:14px;}
}
</style>
</head>
<body>
<div class="wrap">
  <header class="hero">
    <div class="kicker">ZOMBIE SURVIVOR · PATCH NOTES</div>
    <h1>%s 更新日志</h1>
    <p>版本变动、严重修复与内部开发记录。本页面为单文件离线 HTML，可直接保存或发到手机查看。</p>
    <div class="latest">最新版本 <b>v%s</b><span class="sep">|</span>生成于 %s</div>
  </header>
  %s
  <main id="versions">%s</main>
  <footer>
    丧尸幸存者 · 内部更新日志（未发布版本仅供开发验收）<br>
    生成器 tools/make_changelog_html.py · 数据 docs/changelog/changelog.json
  </footer>
</div>
<script>
(function(){
  var bar=document.getElementById('filter');
  if(!bar) return;
  var chips=bar.querySelectorAll('.chip');
  chips.forEach(function(chip){
    chip.addEventListener('click',function(){
      chips.forEach(function(c){c.classList.remove('active');});
      chip.classList.add('active');
      var f=chip.getAttribute('data-filter');
      document.querySelectorAll('.version').forEach(function(v){
        var any=false;
        v.querySelectorAll('.block').forEach(function(sec){
          var cat=sec.getAttribute('data-cat');
          var showSec=(f==='all'||cat===f);
          var visible=0;
          sec.querySelectorAll('.item').forEach(function(it){
            var show=showSec && (f==='all'||it.getAttribute('data-cat')===f);
            it.classList.toggle('hidden',!show);
            if(show) visible++;
          });
          sec.classList.toggle('hidden',!(showSec&&visible>0));
          if(showSec&&visible>0) any=true;
        });
        v.classList.toggle('hidden',!any);
      });
    });
  });
})();
</script>
</body>
</html>
""" % (
        esc(data.get("game", "丧尸幸存者")),
        esc(data.get("game", "丧尸幸存者")),
        esc(latest),
        today,
        build_filter(versions),
        body,
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?", default=os.path.join(ROOT, "docs", "changelog", "changelog.json"))
    ap.add_argument("output", nargs="?", default=os.path.join(ROOT, "docs", "changelog", "丧尸幸存者_更新日志.html"))
    args = ap.parse_args(argv)

    with open(args.input, "r", encoding="utf-8") as f:
        data = json.load(f)
    out = render(data)
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        f.write(out)
    print("[OK] HTML 更新日志 -> %s (%d 字节, %d 个版本)"
          % (os.path.relpath(args.output, ROOT), len(out.encode("utf-8")),
             len(data.get("versions", []))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
