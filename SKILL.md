---
name: sunset-glow
description: "预测晚霞/朝霞概率，引导结构化观测反馈，回测分析评分模型准确度。"
---

# Sunset Glow — 晚霞/朝霞预测

触发词：晚霞、朝霞、日落、日出、霞光、火烧云、glow

## 子功能路由

根据用户意图，加载对应 reference：

| 意图 | 加载 | 动作 |
|------|------|------|
| 预测（默认） | `references/predict.md` | 拉数据 → 评分 → agent 分析 → 输出结论 → 引导观测 |
| 记录观测 | `references/observe.md` | 一问一答引导 → 渐进写入 DB |
| 回测/调参 | `references/backtest.md` | 偏差矩阵 → 因子分析 → 调参建议 |

## 通用信息

- **工程路径**: `glow_predict/`
- **Python 环境**: `/home/workspace/sw/miniconda3/envs/sunset-glow/bin/python`
- **CLI 入口**: `glow_predict/glow_predict.py`
- **数据库**: `glow_predict/storage/glow.db`（自动创建）
- **城市名**: 从 `config.yaml` 的 `cities` 段匹配，支持 `--lat --lon` 直接指定

## 注意

- 报告是给 agent 读的数据卡片，**不要直接转发给用户**，agent 要做分析后用人话输出
- 超参来自 config.yaml，可通过回测校准
- 每次预测约 30s-1min（取决于网络）
