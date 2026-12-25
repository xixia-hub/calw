# Claw · 统一产出仓库

所有任务产出的唯一 GitHub 交付仓库：https://github.com/xixia-hub/calw

## 永久规则

- 所有文档、代码、数据、图表、附件、周报与台账统一提交本仓库。
- **单仓库、多项目分区**：不同工作项目放入 `projects/<项目标识>/`，不得混放或散落在根目录。
- 每个项目内部统一使用 `docs/`、`data/`、`src/`、`archive/`。
- 本地只作临时构建与测试，最终交付使用 GitHub 链接。
- 定时任务与一次性任务遵守同一规则，不回退 WorkBuddy 云、腾讯文档或本地交付。

## 目录结构

```text
.
├── README.md
├── PROJECTS.md                 项目总索引
└── projects/
    ├── claw/                   Claw 工作区
    │   ├── README.md
    │   ├── docs/
    │   ├── data/
    │   ├── src/
    │   └── archive/
    ├── uwb-lab/                UWB 雷达技术周报与算法实践
    │   └── 同上
    └── ai-education-research/  AI 时代教育与人才持续调研
        └── 同上
```

项目内部约定：`docs/` 报告/周报/台账，`data/` 数据/附件，`src/` 代码/配置，`archive/` 历史版本。

新增项目时先创建 `projects/<项目标识>/` 及四个标准子目录，再更新 `PROJECTS.md`。
