# UWB Lab — 长期跟踪与实践工作区

以 UWB（超宽带）/ IR-UWB 雷达 / FMCW 雷达为主线的持续跟踪项目：每周自动检索行业动态、期刊论文与开源算法，动手做一次可运行的算法实践，产出中文周报作为交流底稿。

## 目录约定

```
uwb-lab/
├── index.html             总览首页（自动生成的 HTML，入口）
├── README.md              本文件
├── weekly/
│   ├── YYYY-MM-DD.html     周报（HTML 单文件、内联样式）
│   ├── _template.html      新周报版式骨架
│   └── 2026-12-*.md       历史周报 Markdown 原件（归档用，不再新增）
├── tools/build_reports.py  零依赖构建器：版式骨架 / 历史 md→html / 刷新 index.html
├── practice/              实践代码与结果，编号 001, 002, ...
│   ├── 001_ir_uwb_microdoppler_cfar.py
│   ├── 001_result.json
│   ├── 001_range_slowtime.png
│   └── 001_microdoppler.png
└── tracking.md            长期跟踪清单（内部去重依据，唯一保留 Markdown 的文件）
```

## 交付格式（2026-12-25 起）

- **所有面向阅读的产出统一 HTML**：周报、专题报告、总览首页。单文件、内联 CSS、零外部依赖，可直接打开或分享；支持深色模式与窄屏。
- 写新周报先复制 `weekly/_template.html`（方向评估版骨架，内含一个可复制的方向块与评级口径注释）；不确定信息用 `<span class="tag tag-warn">待核</span>`，证据明细用 `<details class="evidence">` 折叠，方向问题用 `.qbox`，图片用 `../practice/NNN_xxx.png`。
- 写完运行 `python tools/build_reports.py` 刷新 `index.html`（`--force` 可重建历史归档，不会覆盖新周报）。
- 例外：`tracking.md` 作为内部去重清单保留 Markdown；代码与数据文件 `.py/.json/.csv/.png` 保持原格式。

## 云端交付（2026-12-25 起，优先于下面所有本地约定）

用户明确要求「后面数据都要上云，不是落在本地」。**本目录已降级为临时构建与运行区，不再是交付目的地**：
- 个人空间 `vrhJjpdpGZP842BartrwP2`；云端目录「UWB Lab」`4jcv43lx31q4utKjT7hv8B`（后续所有新周报页、数据表、附件挂其下）。
- 云端节点：第 003 期周报页 `kWTlQtTeLuEwpismYPmXsb`（公开链接 `https://workbuddy.link/p/kWTlQtTeLuEwpismYPmXsb`）；长期跟踪清单 doc `UiHLsdPzx2OsCuqUakgQdq`（去重主本）；#006 Pd 曲线数据表 `7yJmjCXnHzTJ9wypiy4IF5`（660 行）；`006_result.json` `5KLtRJyLxefaHQMWbKgLR7`；`006_frequency_stitching_cfo.py` `AA5XNAnrnF9Qau3y0J6Xrj`；三张结果图已托管为云端直链。
- 交付流程：读云端清单与近期云端周报页 → 检索 → 临时构建区跑实践 → CSV 建云端表 / json·py 上传 / png 托管 → 发布云端周报页 → 更新云端清单 doc → 回复给编辑态与公开链接。
- HTML 内图片必须用托管直链，`../practice/` 相对路径会被发布脚本判为路径穿越而拒绝。
- 本地 `README.md` / `weekly/_template.html` / `tools/build_reports.py` / `index.html` 属构建工具链与版式参考，不是周报交付物；`tracking.md` 的云端主本已建立，本地副本仅作历史参考。

## 每周机制

- **自动任务**：每周一 09:00 运行一次，完成「检索 → 筛选 → 实践 → 写 HTML 周报 → 更新 tracking.md → 刷新 index.html」全流程。
- **周报主线：方向评估制（2026-12-25 改版，取代旧的"按信息来源分六段"）**。旧结构把同一条线索拆到行业/论文/开源/实践四处，读者要自己跨段拼判断，且 `blockquote` 只是"对这批信息的评论"，不是"这个方向值不值得投"。改版后：
  - 顶部 **TL;DR 本期结论 + 投入看板**（一屏看懂），看板按投入评分降序，与正文顺序一致；
  - 正文按**技术方向**组织，每个方向固定四块：**结论 → 本期证据（默认折叠）→ 深度解读 → 投入评估 → 该方向一个问题**；
  - 行业 / 论文 / 开源 / 实践四类材料不再各自成段，而是作为**证据**归入对应方向，明细用 `<details class="evidence">` 收起，主区只留判断；
  - 下期计划按方向承接；末尾只留**会改变下期动作的拍板项**（3 条左右），不堆问题列表。
- **投入评级（可复核、可推翻）**：五维各 1–5 分——证据强度 / 技术成熟度 / 工程可落地性 / 时间窗口 / 收益确定性；≥20 重点投入 / 16–19 有条件投入 / 11–15 观察 / ≤10 暂缓。每维理由写进正文；「工程可落地性」按通用零依赖环境评估，需用户用实际约束校正。每个方向必须写**建议动作**与**触发升级 / 止损条件**，以及能推翻结论的**反面证据**。
- **交流方式**：每个方向末尾一个具体问题，末尾集中留拍板项；直接回复即可，反馈并入下一期的检索侧重、方向排序与实践选题。
- **去重**：每期先读 `tracking.md` 和最近 2–3 期周报，已收录的条目只记进展，不重复当作"新发现"。
- **交付克制**：交付以云端链接为准（编辑态 `www.workbuddy.cn/space/d/...` + 公开链接 `workbuddy.link/p/...`），不再用 `present_files` 展示本地 HTML；实践产物作为云端表 / 云端文件 / 托管图片链接被周报引用，不堆本地文件卡片。

## 信息源清单（首期基线）

**标准与产业**：FiRa Consortium 新闻/规范、IEEE 802.15.4ab/4z、CCC Digital Key、UWB Alliance、CSA；NXP / Qorvo / ST / 加特兰 / 纽瑞芯 / 芯邦 / 驰芯 / 浩云 / 清研讯科 / 中电昆辰；CES、MWC、Auto Shanghai 等展会节点。

**期刊与会议**：IEEE T-MTT、T-SP、T-AES、T-WC、T-IM、Sensors Journal、Access、IoT Journal、JSTSP、Signal Processing (Elsevier)、Digital Signal Processing、IET RSN、MDPI Sensors / Remote Sensing / Electronics；IEEE RadarConf、EuMW、IMS、ICASSP、COMPSAC；arXiv eess.SP / cs.LG。

**关键词**：UWB radar, IR-UWB, impulse radio, 802.15.4ab, MMS ranging, DS-TWR, DL-TDoA, CIR, NLOS mitigation, micro-Doppler, vital sign / respiration / CPD, HAR, gesture recognition, through-wall, MIMO radar, sparse recovery / compressed sensing, super-resolution, FMCW, CFAR, MTI, Mamba/SSM, SNN/LSM, radar-inertial odometry。

**开源**：GitHub / GitCode 新仓库与 release、awesome-radar 类清单、RadarSimPy、TI mmWave / DCA1000 工具链、公开数据集（DIAT-μRadHAR 等）、论文配套代码。

## 实践原则

1. 每期至少一次**可运行**的代码实践，不贴伪代码、不空谈架构；代码与结果落盘。
2. 环境以零依赖 / 标准库优先（当前 Python 无 numpy/scipy/matplotlib），必要时再说明依赖。
3. 结果必须包含**指标**和**踩坑记录**——复现失败、参数敏感性、与论文口径的差异，比"跑通了"更有价值。
4. 合成数据要明确标注，不得冒充实测结果；引用论文数字要给出处并标注是否核对。
