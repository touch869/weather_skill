---
name: weather
description: "预测晚霞/朝霞概率，引导结构化观测反馈，回测分析评分模型准确度。"
metadata:
  triggers:
    - 晚霞
    - 朝霞
    - 日落
    - 日出
    - 霞光
    - 火烧云
    - glow
---

# Weather

## 环境准备

> 占位符约定：本 skill 及 references 中 `<SKILL_DIR>` 指本 skill 安装目录，`<PYTHON>` 指 cfgrib 可用的 python（探测方式见下文）。

首次使用前需准备：

### 1. Python 环境

需要一个含以下依赖的 Python 环境（conda / venv / 系统 python 均可，**环境名自定**）：

cfgrib、eccodes（解析 GRIB2）；xarray、numpy（数据处理）；ephem（天文计算）；cdsapi、netCDF4（CAMS 气溶胶）；pytest（测试）

示例（conda，环境名自定）：
```bash
conda create -n glow python=3.12 -y
conda activate glow
conda install -c conda-forge cfgrib eccodes xarray numpy ephem cdsapi netCDF4 pytest -y
```

### 2. CDS API Key（CAMS 气溶胶数据）

CAMS 数据免费但需注册。agent 首次运行时若发现 `~/.cdsapirc` 不存在，应：
1. 询问用户是否有 CDS 账号
2. 引导用户到 https://ads.atmosphere.copernicus.eu/how-to-api 注册获取 Key
3. 询问用户 Key，写入 `~/.cdsapirc`：
```
url: https://ads.atmosphere.copernicus.eu/api
key: <用户提供的key>
```
4. 提醒用户登录 CDS 网站接受数据集使用协议（首次必须手动勾选）

无 Key 时 skill 仍可运行，自动降级为 GFS-only 模式（AOD 相关评分用湿度+能见度替代）。

### 3. 验证

用装好依赖的那个 python：
```bash
cd <SKILL_DIR>/glow_predict
python -m pytest tests/ -v
```

190 tests 全过即环境就绪。

## 子功能路由

| 意图 | 加载 | 动作 |
|------|------|------|
| 预测（默认） | `references/predict.md` | 拉数据 → 评分 → agent 分析 → 输出结论 → 引导观测 |
| 记录观测 | `references/observe.md` | 一问一答引导 → 渐进写入 DB |
| 回测/调参 | `references/backtest.md` | 偏差矩阵 → 因子分析 → 调参建议 |

## 注意

- 报告是给 agent 读的数据卡片，**不要直接转发给用户**，agent 要做分析后用人话输出
- 超参来自 config.yaml，可通过回测校准
- 每次预测约 30s-1min（取决于网络）
