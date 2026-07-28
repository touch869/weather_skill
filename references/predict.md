# 预测功能

## CLI 调用

`<PYTHON>` = 当前环境中 cfgrib 可用的 python，`<SKILL_DIR>` = 本 skill 安装目录。

```bash
<PYTHON> <SKILL_DIR>/glow_predict/glow_predict.py --location <城市名>
```

agent 首次运行时应探测 `<PYTHON>`（一个能解析 GRIB2 的 python，**不绑定具体环境名**）：
1. 依次尝试 `python`、`python3`，对每个执行 `python -c "import cfgrib, xarray, ephem"`，第一个成功的即 `<PYTHON>`
2. 都失败则提示用户："未找到含 cfgrib 等依赖的 python，请激活对应环境（见 SKILL.md 环境准备）后重试"
3. 记住可用路径，后续复用

可选参数：
- `--type sunset|sunrise` 默认 sunset
- `--date YYYY-MM-DD` 默认今天
- `--no-db` 不存数据库
- `--no-fetch` 只用缓存

## Agent 输出要求

1. **跑 CLI 拿到报告**（约 30s-1min）
2. **分析报告**，用人话给结论，不要直接转发报告
3. **结论模板**（灵活调整，不是固定话术）：
   - 综合判断：有没有可能看到霞光
   - 关键因子：哪个好、哪个差
   - 最佳时段
   - 实用建议（是否值得出门、去哪看）
4. **如果用户在日落后/日出前**，顺口问是否方便帮忙观测（加载 observe.md）

## Agent 解读要点

- 综合分 >0.7 不代表一定有，<0.4 不代表绝对没有，agent 可结合季节/前几天气候判断
- 高云 1.00（满云）往往意味着阴天而非好霞光，品质分 0 是对的
- AOD 高但不一定差——薄雾中的霞光有时更有层次
- 气压上升 = 天气转好，但刚转好的第一天云可能还很多
- 报告中所有阈值来自 config.yaml，是可调的
