#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
UWB Lab 报告构建器（零依赖，仅 Python 标准库）
================================================
职责：
  1. 把 weekly/*.md 转换为统一版式的单文件 HTML（内联 CSS，可独立打开/分享）；
     若同名 .html 已存在则跳过，不覆盖每周任务手写的新周报。
  2. 生成/刷新 weekly/_template.html —— 每周新周报的 HTML 版式骨架。
  3. 生成/刷新 uwb-lab/index.html —— 总览首页（期次、实践、图表、讨论问题索引）。

用法： python tools/build_reports.py
"""

import os
import re
import json
import glob
import html
import datetime
from string import Template

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEEKLY = os.path.join(ROOT, "weekly")
PRACTICE = os.path.join(ROOT, "practice")
TEMPLATE_PATH = os.path.join(WEEKLY, "_template.html")
INDEX_PATH = os.path.join(ROOT, "index.html")

# ---------------------------------------------------------------- 视觉规范
REPORT_CSS = r"""
:root{
  --bg:#f4f7f9; --panel:#ffffff; --ink:#16232b; --muted:#5c6f7a;
  --line:#dde6eb; --brand:#0c6a75; --brand-soft:#e4f2f3;
  --accent:#c2620d; --warn:#fff3e0; --warn-ink:#8a4b08;
  --ok:#0d7a55; --code-bg:#eef3f5; --shadow:0 1px 3px rgba(16,40,50,.07),0 8px 28px rgba(16,40,50,.05);
}
@media (prefers-color-scheme:dark){
  :root{ --bg:#111a20; --panel:#18242c; --ink:#e6eef2; --muted:#95a9b4;
    --line:#2a3a44; --brand:#5ec6cf; --brand-soft:#173038;
    --accent:#e8a35c; --warn:#3a2a14; --warn-ink:#f0c48a;
    --ok:#66cfa6; --code-bg:#22313a; --shadow:0 1px 3px rgba(0,0,0,.3),0 8px 28px rgba(0,0,0,.25); }
}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);
  font:16px/1.78 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;
  -webkit-font-smoothing:antialiased}
a{color:var(--brand);text-decoration:none;border-bottom:1px solid rgba(12,106,117,.28)}
a:hover{border-bottom-color:var(--brand)}
.wrap{max-width:1180px;margin:0 auto;padding:0 24px 72px}
.topbar{background:var(--panel);border-bottom:1px solid var(--line);position:sticky;top:0;z-index:20;
  backdrop-filter:blur(8px)}
.topbar .wrap{display:flex;align-items:center;gap:14px;padding-top:12px;padding-bottom:12px;flex-wrap:wrap}
.brandmark{display:inline-flex;align-items:center;gap:9px;font-weight:700;letter-spacing:.02em;color:var(--ink)}
.brandmark i{width:11px;height:11px;border-radius:50%;background:var(--brand);
  box-shadow:0 0 0 5px var(--brand-soft);display:inline-block}
.topbar .spacer{flex:1}
.pill{font-size:12px;color:var(--muted);border:1px solid var(--line);border-radius:999px;padding:4px 11px;white-space:nowrap}
.hero{padding:46px 0 26px;border-bottom:1px solid var(--line);margin-bottom:30px}
.eyebrow{font-size:12px;letter-spacing:.16em;text-transform:uppercase;color:var(--brand);font-weight:700;margin:0 0 12px}
h1{font-size:34px;line-height:1.3;margin:0 0 14px;letter-spacing:-.01em}
h1 .sub{display:block;font-size:17px;font-weight:500;color:var(--muted);margin-top:9px;letter-spacing:0}
.meta{display:flex;flex-wrap:wrap;gap:9px;margin-top:18px}
.meta span{font-size:13px;background:var(--panel);border:1px solid var(--line);border-radius:8px;
  padding:6px 11px;color:var(--muted);box-shadow:var(--shadow)}
.meta b{color:var(--ink);font-weight:600}
.layout{display:grid;grid-template-columns:200px minmax(0,1fr);gap:36px;align-items:start}
@media(max-width:900px){.layout{grid-template-columns:1fr;gap:0}.toc{position:static!important;margin-bottom:28px}}
.toc{position:sticky;top:70px;font-size:13.5px}
.toc h4{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--muted);margin:0 0 12px}
.toc a{display:block;padding:7px 0 7px 12px;border-left:2px solid var(--line);color:var(--muted);border-bottom:0}
.toc a:hover,.toc a.on{color:var(--brand);border-left-color:var(--brand);background:linear-gradient(90deg,var(--brand-soft),transparent)}
.content{min-width:0}
section{scroll-margin-top:76px}
h2{font-size:22px;line-height:1.4;margin:44px 0 18px;padding-bottom:11px;border-bottom:1px solid var(--line);
  display:flex;align-items:baseline;gap:12px}
h2 .num{font-size:12px;font-weight:700;color:var(--brand);background:var(--brand-soft);
  border-radius:6px;padding:3px 9px;letter-spacing:.06em;white-space:nowrap}
h3{font-size:17.5px;margin:28px 0 10px;color:var(--ink)}
h3::before{content:"";display:inline-block;width:5px;height:15px;background:var(--accent);
  border-radius:2px;margin-right:9px;vertical-align:-2px}
h4{font-size:15px;margin:20px 0 8px}
p{margin:11px 0}
ul,ol{margin:11px 0;padding-left:24px}
li{margin:6px 0}
li::marker{color:var(--brand)}
hr{border:0;border-top:1px dashed var(--line);margin:36px 0}
code{font:13px/1.6 "SFMono-Regular",Consolas,"Liberation Mono",monospace;background:var(--code-bg);
  padding:2px 6px;border-radius:5px;color:var(--accent);word-break:break-word}
pre{background:var(--code-bg);border:1px solid var(--line);border-radius:10px;padding:15px 17px;overflow:auto}
pre code{background:none;padding:0;color:var(--ink)}
blockquote{margin:18px 0;padding:12px 18px;border-left:3px solid var(--brand);background:var(--brand-soft);
  border-radius:0 9px 9px 0;color:var(--ink)}
blockquote p{margin:4px 0}
.tablewrap{overflow-x:auto;margin:18px 0;border:1px solid var(--line);border-radius:10px;background:var(--panel);box-shadow:var(--shadow)}
table{border-collapse:collapse;width:100%;font-size:14px;min-width:520px}
th,td{padding:11px 14px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}
thead th{background:var(--brand-soft);color:var(--ink);font-weight:700;font-size:13px;white-space:nowrap}
tbody tr:last-child td{border-bottom:0}
tbody tr:nth-child(even){background:rgba(127,160,175,.055)}
tbody tr:hover{background:var(--brand-soft)}
td.r,th.r{text-align:right;font-variant-numeric:tabular-nums}
td.c,th.c{text-align:center}
.tag{display:inline-block;font-size:11px;font-weight:700;letter-spacing:.04em;padding:2px 7px;border-radius:5px;
  vertical-align:1px;white-space:nowrap}
.tag-warn{background:var(--warn);color:var(--warn-ink);border:1px solid rgba(194,98,13,.28)}
.tag-ok{background:var(--brand-soft);color:var(--brand);border:1px solid rgba(12,106,117,.25)}
.questions{counter-reset:q;list-style:none;padding:0;margin:20px 0;display:grid;gap:12px}
.questions li{counter-increment:q;background:var(--panel);border:1px solid var(--line);border-left:3px solid var(--accent);
  border-radius:9px;padding:14px 18px 14px 52px;position:relative;box-shadow:var(--shadow);margin:0}
.questions li::before{content:counter(q);position:absolute;left:15px;top:13px;width:24px;height:24px;
  border-radius:50%;background:var(--warn);color:var(--warn-ink);font-size:12px;font-weight:700;
  display:grid;place-items:center}
.note{background:var(--panel);border:1px dashed var(--line);border-radius:9px;padding:13px 17px;
  font-size:13.5px;color:var(--muted);margin:18px 0}
img{max-width:100%;height:auto;border:1px solid var(--line);border-radius:9px;background:var(--panel)}
figure{margin:20px 0}
figcaption{font-size:12.5px;color:var(--muted);margin-top:7px;text-align:center}
.footer{margin-top:56px;padding-top:20px;border-top:1px solid var(--line);font-size:12.5px;color:var(--muted);
  display:flex;gap:14px;flex-wrap:wrap;justify-content:space-between}
/* 首页组件 */
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:26px 0 8px}
@media(max-width:760px){.stats{grid-template-columns:repeat(2,1fr)}}
.stat{background:var(--panel);border:1px solid var(--line);border-radius:11px;padding:16px 18px;box-shadow:var(--shadow)}
.stat b{display:block;font-size:28px;line-height:1.2;color:var(--brand);font-variant-numeric:tabular-nums}
.stat span{font-size:12.5px;color:var(--muted)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:16px;margin:18px 0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:11px;padding:18px 20px;
  box-shadow:var(--shadow);display:flex;flex-direction:column;gap:8px;transition:transform .15s,border-color .15s}
.card:hover{transform:translateY(-2px);border-color:var(--brand)}
.card .k{font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--brand);font-weight:700}
.card h3{margin:0;font-size:16.5px;line-height:1.45}
.card h3::before{display:none}
.card p{margin:0;font-size:13.5px;color:var(--muted);flex:1}
.card .foot{font-size:12px;color:var(--muted);display:flex;justify-content:space-between;align-items:center;gap:8px}
.card a{font-weight:600}
.bars{margin:16px 0 6px;display:grid;gap:9px}
.bar{display:grid;grid-template-columns:150px minmax(0,1fr) 62px;gap:12px;align-items:center;font-size:13px}
.bar .track{background:var(--code-bg);border-radius:6px;height:15px;overflow:hidden}
.bar .fill{height:100%;background:linear-gradient(90deg,var(--brand),#3fa9ad);border-radius:6px}
.bar .v{text-align:right;font-variant-numeric:tabular-nums;color:var(--muted)}
@media(max-width:560px){.bar{grid-template-columns:110px minmax(0,1fr) 56px}}
.gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:14px;margin:18px 0}
.gallery figure{margin:0}
.gallery img{width:100%;aspect-ratio:4/3;object-fit:contain;background:var(--panel)}
.gallery figcaption{font-size:11.5px;line-height:1.5}
.timeline{border-left:2px solid var(--line);margin:18px 0 18px 8px;padding-left:22px}
.timeline .item{position:relative;margin-bottom:18px}
.timeline .item::before{content:"";position:absolute;left:-28px;top:8px;width:10px;height:10px;
  border-radius:50%;background:var(--brand);box-shadow:0 0 0 4px var(--brand-soft)}
.timeline .d{font-size:12px;color:var(--brand);font-weight:700;letter-spacing:.04em}
.timeline .t{font-size:14px;margin-top:3px}
/* 方向制周报组件（2026-12-25 改版） */
.tldr{background:var(--panel);border:1px solid var(--line);border-left:4px solid var(--brand);
  border-radius:0 12px 12px 0;padding:18px 22px;margin:0 0 24px;box-shadow:var(--shadow)}
.tldr .lbl{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--brand);font-weight:700}
.tldr .big{font-size:18px;line-height:1.62;margin:8px 0 6px;font-weight:600}
.tldr p{margin:6px 0 0;font-size:14px;color:var(--muted)}
.board{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px;margin:0 0 18px}
.board a{display:block;border:1px solid var(--line);border-radius:10px;padding:13px 15px;background:var(--panel);
  box-shadow:var(--shadow);color:var(--ink);border-bottom:2px solid var(--line)}
.board a:hover{border-color:var(--brand);transform:translateY(-2px)}
.board .rk{font-size:11px;color:var(--muted);letter-spacing:.08em}
.board .nm{font-size:14px;font-weight:650;line-height:1.45;margin:5px 0 9px;display:block}
.board .sc{font-variant-numeric:tabular-nums;font-size:12px;color:var(--muted)}
.rate{display:inline-block;font-size:11px;font-weight:700;letter-spacing:.03em;padding:3px 9px;border-radius:999px;white-space:nowrap}
.r-a{background:#fde8e6;color:#a1271d;border:1px solid #f0b9b4}
.r-b{background:#fff0dc;color:#8a4b08;border:1px solid #f0cd9a}
.r-c{background:var(--brand-soft);color:var(--brand);border:1px solid rgba(12,106,117,.25)}
.r-d{background:var(--code-bg);color:var(--muted);border:1px solid var(--line)}
@media (prefers-color-scheme:dark){
  .r-a{background:#4a1f1c;color:#ffb3aa;border-color:#7a3530}
  .r-b{background:#3a2a14;color:#f0c48a;border-color:#6b4a20}
}
.direction{background:var(--panel);border:1px solid var(--line);border-radius:14px;
  padding:22px 26px;margin:0 0 28px;box-shadow:var(--shadow);scroll-margin-top:76px}
.direction>.dh{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap;border-bottom:1px solid var(--line);padding-bottom:14px;margin-bottom:16px}
.direction>.dh .id{font-size:12px;font-weight:700;color:var(--brand);background:var(--brand-soft);border-radius:6px;padding:3px 9px;letter-spacing:.06em}
.direction>.dh h2{font-size:21px;line-height:1.4;margin:0;border:0;padding:0;display:block}
.verdict{background:var(--brand-soft);border-radius:10px;padding:13px 17px;font-size:15px;line-height:1.65;margin:0 0 6px}
.verdict b{color:var(--brand)}
.blk{margin:20px 0}
.blk>.bt{font-size:12px;font-weight:700;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);
  margin:0 0 9px;display:flex;align-items:center;gap:8px}
.blk>.bt::before{content:"";width:14px;height:2px;background:var(--accent);display:inline-block}
.score{display:grid;gap:7px;margin:12px 0}
.score .row{display:grid;grid-template-columns:110px minmax(0,1fr) 30px;gap:10px;align-items:center;font-size:13px}
.score .track{background:var(--code-bg);border-radius:5px;height:9px;overflow:hidden}
.score .fill{height:100%;background:linear-gradient(90deg,var(--brand),#3fa9ad);border-radius:5px}
.score .v{text-align:right;font-variant-numeric:tabular-nums;color:var(--muted)}
@media(max-width:560px){.score .row{grid-template-columns:88px minmax(0,1fr) 26px}}
.decision{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:14px 0}
@media(max-width:760px){.decision{grid-template-columns:1fr}}
.decision .cell{border:1px solid var(--line);border-radius:10px;padding:13px 16px;background:var(--bg)}
.decision .cell h4{margin:0 0 7px;font-size:13px;color:var(--brand);letter-spacing:.04em}
.decision .cell p,.decision .cell li{font-size:13.5px;margin:4px 0}
details.evidence{border:1px dashed var(--line);border-radius:10px;padding:0 16px;margin:14px 0;background:var(--bg)}
details.evidence>summary{cursor:pointer;padding:11px 0;font-size:13.5px;font-weight:600;color:var(--brand);list-style:none}
details.evidence>summary::-webkit-details-marker{display:none}
details.evidence>summary::before{content:"▸ ";display:inline-block}
details.evidence[open]>summary::before{content:"▾ "}
details.evidence .inner{padding:4px 0 16px;border-top:1px solid var(--line)}
.qbox{border-left:3px solid var(--accent);background:var(--warn);border-radius:0 9px 9px 0;
  padding:11px 16px;margin:18px 0 0;font-size:14px}
.qbox .ql{font-size:11px;font-weight:700;letter-spacing:.1em;color:var(--warn-ink);text-transform:uppercase}
.qbox p{margin:5px 0 0}
.pick{background:var(--panel);border:2px solid var(--brand);border-radius:14px;padding:20px 24px;margin:0 0 28px}
.pick ol{margin:10px 0 0;padding-left:22px}
.pick li{margin:9px 0}
"""

REPORT_HTML = Template(r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>$title · UWB Lab</title>
<style>$css</style>
</head>
<body>
<div class="topbar"><div class="wrap">
  <span class="brandmark"><i></i> UWB Lab</span>
  <span class="spacer"></span>
  <span class="pill">每周一 09:00 自动更新</span>
  <span class="pill"><a href="../index.html">← 总览</a></span>
</div></div>
<div class="wrap">
  <header class="hero">
    <p class="eyebrow">UWB / 雷达信号处理 · 技术周报</p>
    <h1>$title$subtitle</h1>
    <div class="meta">$meta</div>
  </header>
  <div class="layout">
    <nav class="toc"><h4>本期目录</h4>$toc</nav>
    <article class="content">
$body
      <div class="footer">
        <span>UWB Lab · 行业动态 / 论文 / 开源 / 可运行实践</span>
        <span>生成于 $generated · 绝对路径 uwb-lab/weekly/</span>
      </div>
    </article>
  </div>
</div>
</body>
</html>
""")

INDEX_HTML = Template(r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>UWB Lab · 技术周报与实践总览</title>
<style>$css</style>
</head>
<body>
<div class="topbar"><div class="wrap">
  <span class="brandmark"><i></i> UWB Lab</span>
  <span class="spacer"></span>
  <span class="pill">每周一 09:00 自动更新</span>
  <span class="pill">下次运行 2026-12-28</span>
</div></div>
<div class="wrap">
  <header class="hero">
    <p class="eyebrow">UWB / 雷达信号处理 · 长期跟踪工作区</p>
    <h1>UWB Lab 技术周报与实践总览<span class="sub">按技术方向深度解读与投入评估 · 证据可折叠 · 每周一次可运行实践</span></h1>
    <div class="meta">
      <span><b>协作方式</b> 每个方向一个问题，末尾留拍板项</span>
      <span><b>交付格式</b> HTML（单文件内联样式，可直接打开/分享）</span>
      <span><b>环境</b> 零依赖优先，Python 标准库</span>
    </div>
    <div class="stats">
      <div class="stat"><b>$n_reports</b><span>期周报（含专题加餐）</span></div>
      <div class="stat"><b>$n_practice</b><span>次可运行实践</span></div>
      <div class="stat"><b>$n_png</b><span>张结果图</span></div>
      <div class="stat"><b>方向制</b><span>按投入评级组织</span></div>
    </div>
  </header>

  <section id="reports">
    <h2><span class="num">01</span>周报与专题</h2>
    <p style="color:var(--muted);font-size:14px">按日期倒序。第 000 期为基线，2026-12-23-c 为按你选定的「1、3 两类问题」做的专题加餐，不占每周固定编号。</p>
    <div class="grid">$report_cards</div>
  </section>

  <section id="practice">
    <h2><span class="num">02</span>可运行实践</h2>
    <p style="color:var(--muted);font-size:14px">全部为 Python 标准库实现；合成数据已明确标注，不冒充实测。结果含 json 指标与必要的 png 可视化。</p>
    <div class="grid">$practice_cards</div>
  </section>

  <section id="numbers">
    <h2><span class="num">03</span>关键量化结果</h2>
    <h3>#004 · MMS 16 片段累积增益（Pd=0.5 处相对单片段，理想 AWGN，Pfa=1e-3）</h3>
    <div class="bars">$bars</div>
    <div class="note">理论上限 10log₁₀(16)=12.04 dB，全相干实测 12.01 dB；非相干 8.43 dB；混合 g=4 / g=8 为 10.39 / 11.43 dB。Pfa 门限由 1 万次 H0 Monte Carlo 标定，Pd50 约有 ±0.2–0.5 dB 不确定性，小于 0.5 dB 的差异不要过度解读。</div>
    <h3>其它值得记住的数</h3>
    <ul>
      <li>#001：MTI 静态杂波抑制 <b>43.63 dB</b>；CFAR 检出 106–114 共 9 个距离门（真值 110）；微多普勒谱峰 2.344 Hz ≈ 2× 手势频率。</li>
      <li>#003：实测 CIR 尾段 var/mean² = 0.2835 / 0.3921（指数模型应为 1.0）→ 合成标定系数在实测背景上 <b>100/100 包零声明</b>。</li>
      <li>#005：selective 事件/背景峰值比 63.95 vs fixed-dt 51.11；随机权重下统计特征 73.7% 反超 selective 70.6%。</li>
      <li>#006：50 MHz×16 → 800 MHz 等效带宽、理论分辨力 <b>18.74 cm</b>（1.6× 优于单 500 MHz 波形），占空度 1/16；22.5°/片段线性频偏使全相干累积完全失效，hybrid g=8 仍有 7.20 dB。</li>
    </ul>
  </section>

  <section id="gallery">
    <h2><span class="num">04</span>结果图精选</h2>
    <div class="gallery">$gallery</div>
  </section>

  <section id="mechanism">
    <h2><span class="num">05</span>机制与目录约定</h2>
    <div class="timeline">
      <div class="item"><div class="d">每周一 09:00</div><div class="t">自动任务「UWB 雷达技术周报与算法实践」运行：读 tracking.md 去重 → 三条线检索 → 一次实践 → 写 HTML 周报 → 更新 tracking.md → 刷新本页。</div></div>
      <div class="item"><div class="d">方向制周报（2026-12-25 改版）</div><div class="t">按技术方向组织：结论 → 本期证据（行业/论文/开源/实践归入方向，默认折叠）→ 深度解读 → 投入评估（五维评分 + 建议动作 + 止损条件）→ 该方向一个问题。顶部 TL;DR 与投入看板，末尾留拍板项。</div></div>
      <div class="item"><div class="d">交流</div><div class="t">直接回复周报末尾的讨论问题，反馈并入下一期检索侧重与实践选题。</div></div>
    </div>
    <div class="note">目录：<code>weekly/YYYY-MM-DD.html</code> 周报 · <code>weekly/_template.html</code> 版式骨架 · <code>practice/NNN_*</code> 实践代码与结果 · <code>tracking.md</code> 长期跟踪清单（去重依据，内部维护仍用 Markdown） · <code>tools/build_reports.py</code> 本页与历史归档构建器。</div>
  </section>

  <div class="footer">
    <span>UWB Lab · 每周一 09:00 自动更新</span>
    <span>本页由 tools/build_reports.py 生成于 $generated</span>
  </div>
</div>
</body>
</html>
""")

TEMPLATE_HTML = Template(r"""<!DOCTYPE html>
<!--
  UWB Lab 周报 HTML 骨架 · 方向评估版（每周新周报请复制本文件为 weekly/YYYY-MM-DD.html）
  · 单文件、内联样式、零外部依赖，可直接用浏览器打开或分享
  · 主线是「技术方向 + 投入评级」，不是「按信息来源分六段」：
      行业 / 论文 / 开源 / 实践四类材料作为【证据】归入对应方向（明细用 <details class="evidence"> 默认折叠）；
      下期计划与需要拍板的问题独立成段。
  · 每个方向固定四块：结论 verdict → 本期证据（折叠）→ 深度解读 → 投入评估（五维 + 动作 + 止损条件），
    末尾一个该方向专属问题（.qbox）。
  · 五维评分各 1–5：证据强度 / 技术成熟度 / 工程可落地性 / 时间窗口 / 收益确定性；
    ≥20 重点投入(.r-a) / 16–19 有条件投入(.r-b) / 11–15 观察(.r-c) / ≤10 暂缓(.r-d)。看板按分数降序，与正文顺序一致。
  · 数字/来源不确定处用 <span class="tag tag-warn">待核</span>；图片用 <img src="../practice/NNN_xxx.png">。
  · 写完后运行 python tools/build_reports.py 刷新 index.html
-->
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>周报标题 · UWB Lab</title>
<style>$css</style>
</head>
<body>
<div class="topbar"><div class="wrap">
  <span class="brandmark"><i></i> UWB Lab</span>
  <span class="spacer"></span>
  <span class="pill">按技术方向评估投入</span>
  <span class="pill"><a href="../index.html">← 总览</a></span>
</div></div>
<div class="wrap">
  <header class="hero">
    <p class="eyebrow">UWB / 雷达信号处理 · 技术周报 · 方向评估版</p>
    <h1>第 XXX 期标题<span class="sub">一句话概括本期最重要的判断（哪个方向值得投、哪个该缓）</span></h1>
    <div class="meta">
      <span><b>日期</b> YYYY-MM-DD</span>
      <span><b>期次</b> 第 XXX 期</span>
      <span><b>本期实践</b> #NNN</span>
      <span><b>方向</b> N 个 / 评分 XX→XX</span>
    </div>
  </header>
  <div class="layout">
    <nav class="toc"><h4>本期目录</h4>
      <a href="#s1">01 · 本期结论与投入看板</a>
      <a href="#s2">02 · N 个方向的深度评估</a>
      <a href="#s3">03 · 下期计划（按方向承接）</a>
      <a href="#s4">04 · 需要你拍板的事</a>
    </nav>
    <article class="content">

      <section id="s1"><h2><span class="num">01</span>本期结论与投入看板</h2>
        <div class="tldr">
          <div class="lbl">TL;DR · 本期判断</div>
          <div class="big">一句话给出本期最有决策价值的结论，不要罗列资讯。</div>
          <p>补一句：为什么这个排序成立，以及本期整体偏保守 / 偏激进的证据原因。</p>
        </div>
        <div class="board">
          <a href="#d1"><span class="rk">D1 · XX / 25</span><span class="nm">方向名</span><span class="rate r-a">重点投入</span><br><span class="sc">硬节点 / 触发条件</span></a>
          <a href="#d2"><span class="rk">D2 · XX / 25</span><span class="nm">方向名</span><span class="rate r-b">有条件投入</span><br><span class="sc">条件：…</span></a>
        </div>
        <div class="note"><b>评级口径（可复核、可推翻）：</b>五维各 1–5 分——证据强度 / 技术成熟度 / 工程可落地性 / 时间窗口 / 收益确定性；≥20 重点 / 16–19 有条件 / 11–15 观察 / ≤10 暂缓。这是<b>基于本期材料给出的评分</b>，每维理由写在对应方向里；「工程可落地性」按通用零依赖环境评估，需用户用实际约束校正。</div>
      </section>

      <section id="s2"><h2><span class="num">02</span>N 个方向的深度评估</h2>
        <p style="font-size:14px;color:var(--muted);margin-top:-4px">按投入评分降序排列，与上方看板一致。复制下面的 <code>&lt;article class="direction"&gt;</code> 块 N 次，改 id / 编号 / 评级色标。</p>

        <article class="direction" id="d1">
          <div class="dh"><span class="id">D1 · XX/25</span><h2>方向名 <span class="rate r-a">重点投入</span></h2></div>
          <div class="verdict"><b>结论：</b>值不值得投、投什么、不投什么，一句话说清；避免"有进展、值得关注"这类空话。</div>
          <details class="evidence"><summary>展开本期证据（行业 / 论文 / 开源 / 实践，全部归入本方向）</summary><div class="inner">
            <ul><li>证据条目 + 出处链接 + 是否一手；厂商或第三方数字标 <span class="tag tag-warn">待核</span>。</li></ul>
            <div class="tablewrap"><table><thead><tr><th>指标</th><th class="r">数值</th></tr></thead><tbody><tr><td>示例</td><td class="r">—</td></tr></tbody></table></div>
            <figure><img src="../practice/NNN_xxx.png" alt="结果图"><figcaption>图注：合成数据须标注；与论文口径差异写清楚。</figcaption></figure>
            <p><b>踩坑：</b>复现失败、参数敏感性、口径差异，比"跑通了"更有价值。</p>
          </div></details>
          <div class="blk"><div class="bt">深度解读 · 技术机理与工程含义</div>
            <p>解释「为什么」：物理/算法机理、瓶颈在哪、对算法 / 工程 / 产品节奏意味着什么；给出反面证据。</p>
            <blockquote><p><b>判断：</b>明确、可被推翻的一句话结论。</p></blockquote>
          </div>
          <div class="blk"><div class="bt">投入评估 · XX / 25</div>
            <div class="score">
              <div class="row"><span>证据强度</span><div class="track"><div class="fill" style="width:80%"></div></div><span class="v">4</span></div>
              <div class="row"><span>技术成熟度</span><div class="track"><div class="fill" style="width:60%"></div></div><span class="v">3</span></div>
              <div class="row"><span>工程可落地性</span><div class="track"><div class="fill" style="width:60%"></div></div><span class="v">3</span></div>
              <div class="row"><span>时间窗口</span><div class="track"><div class="fill" style="width:80%"></div></div><span class="v">4</span></div>
              <div class="row"><span>收益确定性</span><div class="track"><div class="fill" style="width:60%"></div></div><span class="v">3</span></div>
            </div>
            <p style="font-size:13.5px;color:var(--muted)">逐维给出打分理由，尤其说明低分维是缺什么。</p>
            <div class="decision">
              <div class="cell"><h4>建议动作（可执行）</h4><p>① 具体做什么；② 明确不做什么。</p></div>
              <div class="cell"><h4>触发升级 / 止损条件</h4><p>什么信号出现就升级或放弃；反面条件要诚实标注。</p></div>
            </div>
          </div>
          <div class="qbox"><span class="ql">这个方向想问你</span><p>一个具体、有判断、可回答的问题，答案会改变下期动作。</p></div>
        </article>
      </section>

      <section id="s3"><h2><span class="num">03</span>下期计划（按方向承接）</h2>
        <ol><li><b>D1（重点）：</b>回应上期讨论问题与实践待办，写明具体产出。</li></ol>
      </section>

      <section id="s4"><h2><span class="num">04</span>需要你拍板的事</h2>
        <div class="pick">
          <p style="margin:0;color:var(--muted);font-size:13.5px">各方向末尾留具体问题；这里只留会改变下期动作的决策项（3 条左右）。</p>
          <ol><li>决策项一：给出选项与我的倾向。</li><li>决策项二。</li><li>评级口径是否按实际约束重设。</li></ol>
        </div>
      </section>

      <div class="footer">
        <span>UWB Lab · 方向评估版 · 结论 / 证据 / 解读 / 投入评估 / 动作</span>
        <span>uwb-lab/weekly/YYYY-MM-DD.html · 实践 #NNN</span>
      </div>
    </article>
  </div>
</div>
</body>
</html>
""")

# ---------------------------------------------------------------- Markdown 转换
WARN = "\x00UWB_WARN\x00"


def inline(s):
    """行内语法：链接、粗体、行内代码、图片、待核标签。输入为原始 Markdown 文本。"""
    s = s.replace("待核", WARN)
    s = html.escape(s, quote=False)
    # 图片 ![alt](path)
    def img(m):
        alt, src = m.group(1), m.group(2)
        if src.startswith("practice/"):
            src = "../" + src
        return '<img src="%s" alt="%s">' % (html.escape(src, quote=True), html.escape(alt, quote=True))
    s = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", img, s)
    # 链接
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)",
               lambda m: '<a href="%s" target="_blank" rel="noopener">%s</a>' %
                         (html.escape(m.group(2), quote=True), m.group(1)), s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*([^*\n]+?)\*(?!\*)", r"<em>\1</em>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = s.replace(WARN, '<span class="tag tag-warn">待核</span>')
    return s


def split_row(line):
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip() for c in line.split("|")]


def is_sep(line):
    return bool(re.match(r"^\s*\|?[\s:\-|]+\|?\s*$", line)) and "-" in line and "|" in line


def render_list(items):
    """items: [(indent, ordered, text)] -> 嵌套列表 HTML"""
    def build(pos, indent):
        ordered = items[pos][1]
        tag = "ol" if ordered else "ul"
        out = ["<%s>" % tag]
        i = pos
        while i < len(items) and items[i][0] >= indent:
            ind, od, txt = items[i]
            if ind > indent:
                sub, i = build(i, ind)
                out.append(sub)
                continue
            if od != ordered:
                break
            out.append("<li>%s</li>" % inline(txt))
            i += 1
        out.append("</%s>" % tag)
        return "".join(out), i
    return build(0, items[0][0])[0]


def md_to_html(md):
    lines = md.splitlines()
    out, toc = [], []
    i, n = 0, len(lines)
    sec = 0
    cur_title = ""
    in_code = False
    code_buf = []
    while i < n:
        line = lines[i]
        stripped = line.strip()

        if stripped.startswith("```"):
            if in_code:
                out.append("<pre><code>%s</code></pre>" % html.escape("\n".join(code_buf)))
                code_buf, in_code = [], False
            else:
                in_code = True
            i += 1
            continue
        if in_code:
            code_buf.append(line)
            i += 1
            continue

        if not stripped:
            i += 1
            continue

        if re.match(r"^---+\s*$", stripped):
            out.append("<hr>")
            i += 1
            continue

        m = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if m:
            lvl, txt = len(m.group(1)), m.group(2)
            if lvl == 1:
                i += 1
                continue  # 文档标题已放到 hero
            anchor = "s%d" % (len(toc) + 1)
            if lvl == 2:
                sec += 1
                cur_title = txt
                toc.append((anchor, txt))
                num = '<span class="num">%02d</span>' % sec
                out.append('<section id="%s"><h2>%s%s</h2>' % (anchor, num, inline(txt)))
            else:
                out.append("<h%d>%s</h%d>" % (lvl, inline(txt), lvl))
            i += 1
            continue

        # 表格
        if stripped.startswith("|") and i + 1 < n and is_sep(lines[i + 1]):
            head = split_row(stripped)
            aligns = [("c" if c.strip().startswith(":") and c.strip().endswith(":")
                       else "r" if c.strip().endswith(":")
                       else "l") for c in split_row(lines[i + 1])]
            i += 2
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append(split_row(lines[i]))
                i += 1
            cls = lambda k: (' class="%s"' % aligns[k]) if k < len(aligns) and aligns[k] != "l" else ""
            t = ['<div class="tablewrap"><table><thead><tr>']
            t += ["<th%s>%s</th>" % (cls(k), inline(c)) for k, c in enumerate(head)]
            t.append("</tr></thead><tbody>")
            for r in rows:
                t.append("<tr>")
                t += ["<td%s>%s</td>" % (cls(k), inline(c)) for k, c in enumerate(r)]
                t.append("</tr>")
            t.append("</tbody></table></div>")
            out.append("".join(t))
            continue

        # 列表
        lm = re.match(r"^(\s*)([-*]|\d+[.)])\s+(.*)$", line)
        if lm:
            items = []
            while i < n:
                mm = re.match(r"^(\s*)([-*]|\d+[.)])\s+(.*)$", lines[i])
                if not mm:
                    break
                items.append((len(mm.group(1)), bool(re.match(r"\d", mm.group(2))), mm.group(3)))
                i += 1
            # 「想和你讨论的问题」一节用问题卡片样式
            is_q = ("讨论" in cur_title or "确认" in cur_title)
            block = render_list(items)
            if is_q:
                block = block.replace("<ol>", '<ol class="questions">', 1).replace("<ul>", '<ul class="questions">', 1)
            out.append(block)
            continue

        # 引用
        if stripped.startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip().lstrip(">").strip())
                i += 1
            out.append("<blockquote>%s</blockquote>" % "".join("<p>%s</p>" % inline(x) for x in buf if x))
            continue

        # 段落
        buf = []
        while i < n and lines[i].strip() and not re.match(r"^(#{1,4})\s|^\s*[-*]\s|^\s*\d+[.)]\s|^\||^>|^---+\s*$|^```", lines[i]):
            buf.append(lines[i].strip())
            i += 1
        if buf:
            out.append("<p>%s</p>" % inline(" ".join(buf)))
        else:
            i += 1

    # 闭合 section
    body = []
    for chunk in out:
        if chunk.startswith('<section id=') and body and any(c.startswith('<section id=') for c in body):
            body.append("</section>")
        body.append(chunk)
    if any(c.startswith('<section id=') for c in body):
        body.append("</section>")
    return "\n".join("      " + c if not c.startswith("      ") else c for c in body), toc


# ---------------------------------------------------------------- 元信息与首页
def read_meta(md, fname):
    info = []
    for line in md.splitlines()[:12]:
        m = re.match(r"^[-*]\s*([^：:]+)[：:]\s*(.+)$", line.strip())
        if m:
            info.append((m.group(1).strip(), m.group(2).strip()))
    return info


PRACTICE_NOTES = {
    "001": ("IR-UWB 微多普勒 + CFAR 链路", "合成 CIR → 脉冲压缩 → MTI → 慢时间 STFT → CA-CFAR，手写 radix-2 FFT 与 PNG 编码。",
            "杂波抑制 43.63 dB；CFAR 检出 9 个距离门；谱峰 2.344 Hz ≈ 2× 手势频率"),
    "002": ("四类 CFAR 等 Pfa 对比", "CA / OS / GO / clutter-map 在均匀、边缘与多目标遮蔽场景下的检测性能对比。",
            "OS(k=0.75N) 治遮蔽；OS−CA 在 Pd=0.5 处仅差 0.504 dB（合成杂波口径）"),
    "003": ("公开实测 CIR 上复跑四检测器", "用 hyojun01 v2.1.0 实测 LOS/NLOS CIR 检验 CFAR 的统计前提，含「实测背景 + 合成注入」hybrid 方案。",
            "实测尾段 var/mean² 0.2835/0.3921；合成标定系数在纯实测包上 100/100 零声明"),
    "004": ("4ab MMS 片段合并累积策略", "K=16、Pfa=1e-3 的 Monte Carlo，比较单片段 / 全相干 / 非相干 / 混合 g=4,g=8 在四种信道损伤下的 Pd50 增益。",
            "理想全相干 12.01 dB ≈ 10log₁₀16；非相干 8.43 dB；混合 g=8 11.43 dB"),
    "005": ("Mamba 选择性扫描机制探针", "MDMamba / DIAT-μRadHAR 可复现性审计 + 零依赖标量 S6 selective scan 算子验证。",
            "selective 70.6±4.1% vs 统计特征 73.7±5.1%；事件/背景峰值比 63.95 vs 51.11"),
    "006": ("频率拼接链路预算 + 线性 CFO 容忍边界", "步进频率拼接的等效带宽增益 vs 瞬时 PSD / 占空度成对曲线，加片段间线性频偏对相干 CIR 累积的侵蚀（零依赖，合成数据）。",
            "50MHz×16 → 800 MHz 等效带宽 / 18.74 cm（1.6× 优于 500MHz 波形），占空度 1/16；22.5°/片段线性频偏使全相干累积完全失效"),
}

REPORT_NOTES = {
    "2026-12-22": ("第 000 期 · 基线", "机制第一期：FiRa Core 4.1 与 4ab 时间差、论文谱系（CNN→Transformer→Mamba/SSM 与 SNN/LSM）、开源清单，以及实践 #001。"),
    "2026-12-23": ("第 001 期", "4ab Sensing 白皮书细节、FCC 26-245 合规边界、CFAR 检测器对比与实践 #002。"),
    "2026-12-23-b": ("第 002 期 · 同日续期", "实测 CIR 上的 CFAR 验证（#003）：合成标定系数在实测背景失效，问题是统计模型而非检测器排序。"),
    "2026-12-23-c": ("专题加餐 · 1、3 两类问题", "4ab MMS 相干/非相干/混合累积的定量边界（#004），以及 Mamba/SSM 在雷达 HAR 的复现审计与机制探针（#005）。"),
    "2026-12-25": ("第 003 期 · 方向评估版", "改版第 1 期：按技术方向 + 五维投入评级重组全部材料。五个方向评分 21→10，仅「标准/频谱合规与认证节奏」为重点投入（FCC reply 2027-01-04）；频率拼接与 4ab 链路预算为有条件投入；感知口径与 Mamba 线分别观察、暂缓。实践 #006 作为频率拼接方向的证据嵌入。"),
}

GAIN_BARS = [("全相干（K=16）", 12.01), ("混合 g=8", 11.43), ("混合 g=4", 10.39),
             ("非相干", 8.43), ("20° 相位噪声", 11.50), ("25% 深衰落", 10.80)]

GALLERY_PICS = [
    ("006_cfo_gain.png", "#006 · Pd50 增益随片段间线性相位步进变化（四种累积策略）"),
    ("006_gain_vs_bandwidth.png", "#006 · 归一化分辨力增益与占空度的互补曲线"),
    ("006_stitch_profile.png", "#006 · 拼接 CIR 主瓣随片段数 K 收窄（旁瓣不变）"),
    ("004_gain_vs_fragments.png", "#004 · 累积增益随片段数变化（相干 vs 非相干）"),
    ("004_pd_ideal.png", "#004 · 理想 AWGN 下四种累积策略的 Pd–SNR 曲线"),
    ("001_range_slowtime.png", "#001 · 距离-慢时间图：目标轨迹的正弦摆动"),
    ("001_microdoppler.png", "#001 · 微多普勒谱：谱峰落在 2 倍频上"),
    ("003_pd_curves.png", "#003 · 实测 CIR 背景下的检测曲线"),
    ("005_scan_response.png", "#005 · selective scan 对事件脉冲的响应"),
]


def build_index(md_files, html_files):
    reports = {}
    for p in md_files:
        reports[os.path.splitext(os.path.basename(p))[0]] = p
    for p in html_files:
        reports.setdefault(os.path.splitext(os.path.basename(p))[0], p)

    keys = sorted(reports.keys(), reverse=True)
    cards = []
    for k in keys:
        note = REPORT_NOTES.get(k, ("周报", "本期内容见全文。"))
        target = "weekly/%s.html" % k
        exists = os.path.exists(os.path.join(ROOT, target))
        src = reports[k]
        with open(src, encoding="utf-8") as f:
            txt = f.read()
        m = re.search(r"^#\s+(.+)$", txt, re.M) or re.search(r"<h1>(.*?)<", txt, re.S)
        title = re.sub(r"<[^>]+>", "", m.group(1)).strip() if m else note[0]
        cards.append(
            '<div class="card"><span class="k">%s</span><h3>%s</h3><p>%s</p>'
            '<div class="foot"><span>%s</span>%s</div></div>' %
            (html.escape(note[0]), html.escape(title), html.escape(note[1]),
             html.escape(k),
             '<a href="%s">阅读 HTML →</a>' % target if exists
             else '<span style="color:var(--warn-ink)">HTML 待生成</span>'))

    practice_ids = sorted(set(re.match(r"(\d{3})_", os.path.basename(p)).group(1)
                              for p in glob.glob(os.path.join(PRACTICE, "*_result.json"))
                              if re.match(r"(\d{3})_", os.path.basename(p))))
    pcards = []
    for pid in practice_ids:
        title, desc, metric = PRACTICE_NOTES.get(pid, ("实践 #%s" % pid, "见结果与代码文件。", "见 json"))
        py = glob.glob(os.path.join(PRACTICE, "%s_*.py" % pid))
        js = os.path.join(PRACTICE, "%s_result.json" % pid)
        imgs = glob.glob(os.path.join(PRACTICE, "%s_*.png" % pid))
        links = []
        if py:
            links.append('<a href="practice/%s">代码</a>' % os.path.basename(py[0]))
        links.append('<a href="practice/%s_result.json">指标</a>' % pid)
        if imgs:
            links.append('<a href="practice/%s">图 %d 张</a>' % (os.path.basename(imgs[0]), len(imgs)))
        pcards.append(
            '<div class="card"><span class="k">实践 #%s</span><h3>%s</h3><p>%s</p>'
            '<div class="note" style="margin:0;font-size:12.5px">%s</div>'
            '<div class="foot"><span>%s</span></div></div>' %
            (pid, html.escape(title), html.escape(desc), html.escape(metric),
             " · ".join(links)))

    bars = "".join(
        '<div class="bar"><span>%s</span><div class="track"><div class="fill" style="width:%.1f%%"></div></div>'
        '<span class="v">%.2f dB</span></div>' % (html.escape(name), v / 12.04 * 100, v)
        for name, v in GAIN_BARS)

    gallery = "".join(
        '<figure><a href="practice/%s" target="_blank"><img src="practice/%s" alt="%s"></a>'
        '<figcaption>%s</figcaption></figure>' % (fn, fn, html.escape(cap), html.escape(cap))
        for fn, cap in GALLERY_PICS if os.path.exists(os.path.join(PRACTICE, fn)))

    generated = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    return INDEX_HTML.safe_substitute(
        css=REPORT_CSS, n_reports=len(keys), n_practice=len(practice_ids),
        n_png=len(glob.glob(os.path.join(PRACTICE, "*.png"))),
        report_cards="".join(cards), practice_cards="".join(pcards),
        bars=bars, gallery=gallery, generated=generated)


def convert_one(md_path):
    with open(md_path, encoding="utf-8") as f:
        md = f.read()
    m = re.search(r"^#\s+(.+)$", md, re.M)
    title = m.group(1).strip() if m else os.path.basename(md_path)
    subtitle = ""
    info = read_meta(md, os.path.basename(md_path))
    meta = "".join("<span><b>%s</b> %s</span>" % (html.escape(k), inline(v)) for k, v in info[:6])
    if not meta:
        meta = "<span><b>日期</b> %s</span>" % os.path.splitext(os.path.basename(md_path))[0]
    body, toc = md_to_html(md)
    toc_html = "".join('<a href="#%s">%s</a>' % (a, inline(t)) for a, t in toc)
    out = REPORT_HTML.safe_substitute(
        title=html.escape(title), subtitle=subtitle, css=REPORT_CSS,
        meta=meta, toc=toc_html, body=body,
        generated=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
    dst = os.path.join(WEEKLY, os.path.splitext(os.path.basename(md_path))[0] + ".html")
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(out)
    return dst


def main():
    import sys
    force = "--force" in sys.argv  # 强制重建历史归档（不用于每周新周报）
    md_files = sorted(glob.glob(os.path.join(WEEKLY, "*.md")))
    made = []
    for p in md_files:
        dst = os.path.join(WEEKLY, os.path.splitext(os.path.basename(p))[0] + ".html")
        if force or not os.path.exists(dst):
            made.append(convert_one(p))
    with open(TEMPLATE_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(TEMPLATE_HTML.safe_substitute(css=REPORT_CSS))
    html_files = [p for p in sorted(glob.glob(os.path.join(WEEKLY, "*.html")))
                  if not os.path.basename(p).startswith("_")]
    with open(INDEX_PATH, "w", encoding="utf-8", newline="\n") as f:
        f.write(build_index(md_files, html_files))
    print("周报 HTML：%d 份（本次新增 %d）" % (len(html_files), len(made)))
    for p in made:
        print("  +", os.path.relpath(p, ROOT))
    print("模板：", os.path.relpath(TEMPLATE_PATH, ROOT))
    print("总览：", os.path.relpath(INDEX_PATH, ROOT))


if __name__ == "__main__":
    main()
