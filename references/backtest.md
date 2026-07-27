# 回测分析与调参

## 触发词

回测、准确率、调参、准不准、历史、obs

## 回测数据查询

### 历史预测记录

```bash
/home/workspace/sw/miniconda3/envs/sunset-glow/bin/python -c "
import sys; sys.path.insert(0, '<SKILL_DIR>/glow_predict')
from data.db import GlowDB
from pathlib import Path
db = GlowDB(Path('<SKILL_DIR>/glow_predict/storage/glow.db'))
for p in db.get_predictions('<城市>', days=N):
    print(f'{p[\"target_date\"]} {p[\"event_type\"]} score={p[\"final_score\"]:.2f} src={p[\"data_source\"]}')
"
```

### 观测记录

```bash
/home/workspace/sw/miniconda3/envs/sunset-glow/bin/python -c "
import sys; sys.path.insert(0, '<SKILL_DIR>/glow_predict')
from data.db import GlowDB
from pathlib import Path
db = GlowDB(Path('<SKILL_DIR>/glow_predict/storage/glow.db'))
for o in db.get_observations('<城市>', days=N):
    print(f'{o[\"target_date\"]} hcc={o[\"obs_hcc\"]} mcc={o[\"obs_mcc\"]} lcc={o[\"obs_lcc\"]} hor={o[\"obs_horizon\"]} glow={o[\"obs_glow\"]}')
"
```

### 因子偏差矩阵

```bash
/home/workspace/sw/miniconda3/envs/sunset-glow/bin/python -c "
import sys; sys.path.insert(0, '<SKILL_DIR>/glow_predict')
from data.db import GlowDB
from pathlib import Path
db = GlowDB(Path('<SKILL_DIR>/glow_predict/storage/glow.db'))
rows = db.get_accuracy_by_factor('<城市>')
for r in rows:
    print(r)
"
```

### 总体准确率

```bash
/home/workspace/sw/miniconda3/envs/sunset-glow/bin/python -c "
import sys; sys.path.insert(0, '<SKILL_DIR>/glow_predict')
from data.db import GlowDB
from pathlib import Path
db = GlowDB(Path('<SKILL_DIR>/glow_predict/storage/glow.db'))
acc = db.get_accuracy('<城市>')
print(acc)
"
```

## Agent 分析框架

拿到 `get_accuracy_by_factor` 数据后，agent 逐因子分析：

### 高云 (obs_hcc vs hcc/score_hcc)
- GFS 预报的高云覆盖率 vs 用户实际观测
- 如果 GFS 系统性偏高/偏低 → GFS 数据源本身的问题，不是模型能解决的
- 如果 GFS 预报准但 score_hcc 偏差大 → 品质分区间需要调整

### 中云 (obs_mcc vs mcc/score_mcc)
- 同上逻辑

### 低云 (obs_lcc vs lcc/score_lcc)
- 低云预报准确度 + 惩罚阈值是否合理

### 天边云 (obs_horizon)
- 新因子，现有模型不包含。如果 obs_horizon 和 obs_glow 相关性强 → 考虑加入模型

### 霞光强度 (obs_glow vs final_score)
- 终极指标：预测分和实际霞光的偏差
- obs_glow 0-3 归一化到 0-1 后对比

## 调参建议

agent 分析后可建议调整方向，**但不直接改 config.yaml**，需用户确认。

### 可调参数（config.yaml scoring 段）

| 参数 | 当前值 | 含义 |
|------|--------|------|
| quality.hcc_optimal_min | 0.30 | 高云理想区间下限 |
| quality.hcc_optimal_max | 0.70 | 高云理想区间上限 |
| quality.mcc_optimal_min | 0.10 | 中云理想区间下限 |
| quality.mcc_optimal_max | 0.40 | 中云理想区间上限 |
| penalty.lcc_penalty_threshold | 0.30 | 低云惩罚阈值 |
| penalty.aod_penalty_threshold | 0.50 | AOD 惩罚阈值 |
| correction.wind_penalty_threshold | 8.0 | 风速惩罚阈值 |
| correction.rain_penalty_threshold | 0.10 | 降水惩罚阈值 |
| correction.pressure_rising_bonus_max | 0.10 | 气压上升最大加分 |

### 建议格式

> 基于过去 N 天的 M 条观测数据：
> - 高云品质分偏差较大，建议把 hcc_optimal_max 从 0.70 调到 0.80
> - 天边云和霞光强度相关性 0.85，建议加入评分模型
> - 确认后我来改 config.yaml

**数据不足时**（<5 条观测）不给出具体建议，只说明需要更多数据。