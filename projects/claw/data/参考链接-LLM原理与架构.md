# 参考链接：大模型原理与架构（LLM Internals）

- 收录日期：2026-12-30
- 归属项目：`claw`（通用参考素材）
- 说明：仅保存链接与要点索引，未镜像全文；阅读以原页面为准。

## 链接清单

| # | URL | 标题 | 类型 | 内容概要 |
| --- | --- | --- | --- | --- |
| 1 | https://baohua.ai/books/llm_internals/zh/01_introduction/1.0_technology_map.html | 1.0 技术全景：从 GPU 到 Agent - 大模型原理与架构 | 官网章节页 | 全书技术地图章节：自下而上梳理硬件/基础设施 → 算子/运行时/通信 → 模型结构与计算 → 训练与推理 → 模型服务 → 应用与 Agent；给出训练/推理两条路径、三个显存与带宽量级、一次问答的完整执行链路与排障定位方式 |
| 2 | https://yeasy.gitbook.io/llm_internals | 大模型原理与架构 \| LLM Internals | GitBook 首页 | 全书主页：书籍简介、学习路线图、全书结构（基础篇 1–4 章、训练篇 5–8 章、推理与部署篇 9–11 章、模型与前沿篇 12–14 章、附录）、按角色（初学者/算法工程师/系统工程师/研究人员）的推导/计算/代码三类验收标准、延伸阅读与许可说明 |

## 关联关系与延伸入口

两条链接指向**同一本书**《大模型原理与架构》（LLM Internals）：`baohua.ai` 为官网在线阅读，`yeasy.gitbook.io` 为 GitBook 阅读入口。

- 全书目录（GitHub）：https://github.com/yeasy/llm_internals/blob/main/SUMMARY.md
- 正式 PDF 发布页：https://github.com/yeasy/llm_internals/releases/latest
- 默认分支 PDF 预览版：https://github.com/yeasy/llm_internals/releases/download/preview-pdf/llm_internals.pdf
- 英文版：https://baohua.ai/books/llm_internals/en/
- 勘误与贡献：https://github.com/yeasy/llm_internals/issues
- 许可证：CC BY-NC-SA 4.0（署名、非商业使用、相同方式共享）

## 要点索引

- **技术分层**：硬件与基础设施（GPU/HBM、PCIe/NVLink、RDMA、集群、数据中心）→ 算子/运行时与通信（CUDA、Triton、融合、NCCL）→ 模型结构与计算（Attention、MLP、归一化、残差、位置编码）→ 预训练与分布式 → 后训练（SFT/DPO/RLHF/GRPO/LoRA）→ 推理执行（GQA/MQA、KV Cache、FlashAttention、量化、投机解码）与引擎（PagedAttention、Continuous Batching、vLLM/SGLang/TensorRT-LLM）→ 模型服务 → 应用与 Agent（RAG、工作流、工具调用）；数据治理、评估、安全、可观测性与成本贯穿各层。
- **三个量级**：每 10 亿参数的 FP16 权重约占 2 GB 显存；Llama 3 8B 每词元 KV 缓存增加约 128 KiB；稠密模型 Decode 每轮需把全部权重从显存读一遍，小批量下逐词元速度主要受显存带宽而非算力限制。
- **推理两阶段**：Prefill 把整段输入一次送入模型并预测首词元；Decode 此后每轮只送入上一轮生成的词元，读取并更新 KV 缓存。
- **全书主张**：Transformer 及其后继的每处设计都对应前一代方案的具体不足，可用少数几把尺子衡量——两个位置间信息要走几步、有多少步必须排队、线性项与平方项谁占主导、推理受显存容量还是带宽约束；关键结论给出可手算量级，核心机制配可运行实验（仓库 `examples/` 下有零依赖 CPU 原理实验）。
- **学习路径**：先按顺序读完基础篇（第 1–4 章），再按训练或推理方向深入；每类角色需同时通过推导、定量计算、可运行代码三类验收。
