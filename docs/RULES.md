# 产出归属与目录规则（永久）

生效日期：2026-12-25 13:14

## 核心规则

所有任务产出一律上传唯一仓库 `xixia-hub/calw`。不同工作项目必须放在 `projects/<项目标识>/` 下，项目内部按 `docs/`、`data/`、`src/`、`archive/` 分类。不得将不同项目混放，不得以 WorkBuddy 云、腾讯文档或本地文件作为最终交付。

## 项目目录标准

```text
projects/<项目标识>/
├── README.md
├── docs/       报告、周报、总结、规则、台账
├── data/       数据、结果、图表、附件、参考素材
├── src/        代码、脚本、配置
└── archive/    历史版本与过期材料
```

## 当前项目

- `projects/claw/`：Claw 工作区。
- `projects/uwb-lab/`：UWB 雷达技术周报与算法实践。
- `projects/ai-education-research/`：AI 时代教育与人才持续调研。

## 提交要求

- 最终回复提供 GitHub 文件或目录链接。
- 更新已有文件前读取最新版本与 blob SHA。
- 以 GitHub 返回 commit 或文件链接作为成功依据。
- 历史云端内容保留不动，迁移需另行确认。
