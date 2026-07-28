# 晚霞/朝霞预测系统 — 任务计划

## ⚠️ 安全红线

- **禁止改动工作目录 `/home/workspace/ws/sunset-glow/` 以外的任何文件**
- **禁止删除或修改任何 Docker 容器、镜像、卷**
- **禁止修改系统级配置**（cron、systemd、nginx 等），如需定时任务先征求确认
- 所有依赖、数据、输出一律放在工作目录内

## 目标

构建融合预测系统 `glow_predict`，结合 GFS + CAMS 双数据源和 #1 + #2 的评分模型，输出单城市文本预测报告，支持历史数据存档和回测。

### 最终形态：OpenClaw Skill

代码做机械化工作（拉数据、解析、算分），agent 做分析和最终结论。

三大功能模块：
1. **预测** — 拉取 GFS+CAMS 数据 → 评分 → 输出结构化报告（含原始值、处理后评分、参考区间注释）
2. **回测** — 基于 observations 表记录实际霞光情况 → 对比历史预测分数 vs 实际结果 → 输出准确率统计
3. **分析与调参** — 回测数据足够后分析偏差 → 建议调整评分超参（品质分区间、惩罚阈值、修正权重等）

> ⚠️ 当前评分超参（高云 0.3-0.7、低云 0.3、AOD 0.5 等）为初始猜测值，未经校准。报告注释中应标注"未经校准"。需积累 observations 数据后通过回测校准。

## 项目工作目录

`/home/workspace/ws/sunset-glow`
- `sunset-prediction/` — #2 原项目（保留，不动）
- `chromasky-toolkit/` — #1 原项目（保留，不动）
- `glow_predict/` — **融合版独立工程**（新建）
- `task_plan.md` / `findings.md` / `progress.md` — 项目管理

---

## 已完成

### Phase 1-2: #2 sunset-prediction 部署 ✅
- [x] 克隆、测试、跑通
- [x] 杭州/上海/北京/ sunrise/sunset 全部正常

### Phase 3: #1 chromasky-toolkit 部署 ✅
- [x] conda 环境 `sunset-glow` 创建
- [x] CDS API Key 配置 + 协议接受
- [x] GFS + CAMS 数据下载成功
- [x] 火烧云指数计算成功
- [x] 修复地图裁剪 bug（bbox_inches → 去掉 tight/transparent）
- [x] 修复变量属性 bug（long_name 全显示 High cloud cover → 保存时重写）

---

## Phase 4: 融合预测系统 glow_predict ⬜

> **独立工程**，不 import chromasky_toolkit / sunset_prediction 任何代码
> 自己实现数据拉取 + GRIB 解析 + 评分 + 存档 + 输出全流程

### 工程架构

```
glow_predict/
├── glow_predict.py              # 入口 CLI
├── config.yaml                  # 全局配置（城市、网格、超参、数据源、时间）
├── config.py                    # 配置加载器
├── data/
│   ├── __init__.py
│   ├── gfs_fetcher.py           # GFS 拉取（NOMADS filter API → 原始 GRIB2）
│   ├── cams_fetcher.py          # CAMS AOD 拉取（CDS API → 原始数据）
│   ├── parser.py                # GRIB2 解析（cfgrib 封装，提取目标格点变量）
│   └── db.py                    # SQLite 数据库读写
├── model/
│   ├── __init__.py
│   ├── quality_score.py         # 品质分（高云/中云/云边界梯度）
│   ├── penalty_score.py         # 惩罚分（低云/气溶胶）
│   ├── correction.py            # 补充修正（气压/风速/降水）
│   └── fusion.py                # 融合计算 + 最终分数合成
├── output/
│   ├── __init__.py
│   └── reporter.py              # 文本报告格式化
├── storage/
│   ├── glow.db                  # SQLite 数据库（自动创建）
│   └── cache/                   # GRIB2 原始缓存
├── utils/
│   ├── __init__.py
│   ├── astronomy.py             # 日落日出时间计算（ephem）
│   └── geo.py                   # 经纬度/格点/距离工具
└── tests/
    ├── __init__.py
    ├── conftest.py              # pytest fixtures（共享测试数据）
    ├── test_quality_score.py    # 品质分边界测试
    ├── test_penalty_score.py    # 惩罚分边界测试
    ├── test_correction.py       # 修正项测试
    ├── test_fusion.py           # 融合计算测试
    ├── test_db.py               # 数据库 CRUD 测试
    ├── test_parser.py           # GRIB 解析测试（用缓存文件）
    ├── test_geo.py              # 地理工具测试
    └── test_astronomy.py        # 天文计算测试
```

### 模块职责

| 模块 | 职责 | 依赖 |
|------|------|------|
| `glow_predict.py` | CLI 入口，串联全流程 | 全部 |
| `config.py` | 加载 config.yaml，校验参数 | yaml |
| `gfs_fetcher.py` | 构建 NOMADS URL，下载 GRIB2，区域过滤 | requests |
| `cams_fetcher.py` | 调 cdsapi 下载 CAMS AOD | cdsapi |
| `parser.py` | cfgrib 读 GRIB2 → 提取 3×3 格点的 8+ 变量 | cfgrib, xarray |
| `db.py` | SQLite CRUD（weather_records / predictions / observations） | sqlite3 |
| `astronomy.py` | 日落/日出时间，确定预测时段 | ephem |
| `geo.py` | 城市坐标，3×3 格点偏移 | math |
| `quality_score.py` | 高云/中云/云边界评分 | numpy |
| `penalty_score.py` | 低云/气溶胶惩罚 | numpy |
| `correction.py` | 气压趋势/风速/降水修正 | numpy |
| `fusion.py` | 合并所有因子 → 最终分数 + 各因子明细 | 上面三个 model |
| `reporter.py` | 格式化文本报告 | 无 |

### 调用链

```
glow_predict.py --location 杭州
  → config.py: 加载 config.yaml
  → astronomy.py: 算今日日落时间 → 确定预测时段
  → gfs_fetcher.py: 下载 GRIB2（城市周围 10°×10°，N 个时间步）
  → cams_fetcher.py: 下载 CAMS AOD
  → parser.py: 解析 GRIB2 → 提取 3×3 格点的全部变量
  → db.py: 原始数据存入 weather_records
  → quality_score.py: 算品质分
  → penalty_score.py: 算惩罚分
  → correction.py: 算修正项
  → fusion.py: 合成最终分数
  → db.py: 预测结果存入 predictions
  → reporter.py: 输出文本报告
```

### 4a. config.yaml 全部配置项 ⬜

```yaml
# ========== 城市配置 ==========
cities:
  杭州:
    lat: 30.27
    lon: 120.16
    timezone: Asia/Shanghai
  上海:
    lat: 31.23
    lon: 121.47
    timezone: Asia/Shanghai
  北京:
    lat: 39.90
    lon: 116.41
    timezone: Asia/Shanghai
  南京:
    lat: 32.06
    lon: 118.80
    timezone: Asia/Shanghai
  苏州:
    lat: 31.30
    lon: 120.62
    timezone: Asia/Shanghai
  深圳:
    lat: 22.54
    lon: 114.06
    timezone: Asia/Shanghai
  广州:
    lat: 23.13
    lon: 113.26
    timezone: Asia/Shanghai
  成都:
    lat: 30.67
    lon: 104.07
    timezone: Asia/Shanghai
  重庆:
    lat: 29.56
    lon: 106.55
    timezone: Asia/Shanghai
  武汉:
    lat: 30.59
    lon: 114.31
    timezone: Asia/Shanghai
  西安:
    lat: 34.27
    lon: 108.95
    timezone: Asia/Shanghai
  天津:
    lat: 39.08
    lon: 117.20
    timezone: Asia/Shanghai
  合肥:
    lat: 31.82
    lon: 117.23
    timezone: Asia/Shanghai
  南昌:
    lat: 28.68
    lon: 115.86
    timezone: Asia/Shanghai
  长沙:
    lat: 28.23
    lon: 112.94
    timezone: Asia/Shanghai
  宁波:
    lat: 29.87
    lon: 121.54
    timezone: Asia/Shanghai
  温州:
    lat: 27.99
    lon: 120.66
    timezone: Asia/Shanghai
  厦门:
    lat: 24.48
    lon: 118.09
    timezone: Asia/Shanghai
  青岛:
    lat: 36.07
    lon: 120.38
    timezone: Asia/Shanghai
  大连:
    lat: 38.91
    lon: 121.60
    timezone: Asia/Shanghai
  昆明:
    lat: 25.04
    lon: 102.71
    timezone: Asia/Shanghai
  # 可自行添加更多城市

# ========== 网格策略 ==========
grid:
  grid_radius: 0.25              # 格点间距（度），对应 GFS 0.25° 分辨率
  grid_size: 3                   # 3×3 格点（用于云边界梯度计算）
  download_padding: 5.0          # 城市周围 ±5° → 10°×10° 下载区域

# ========== 时间策略 ==========
time:
  event_window: 4                # 日落/日出前后各取几个时间步
  event_interval: 1              # 时间步间隔（小时）

  # GFS 预报周期选择
  forecast_cycle: "latest"       # "latest" = 自动选最新可用周期
                                 # "00z" / "06z" / "12z" / "18z" = 指定周期
  forecast_max_age_hours: 12     # 不使用超过 N 小时前的预报周期

  # 预报时效范围
  forecast_hour_min: 1           # 最短预报时效
  forecast_hour_max: 120         # 最长预报时效（超过 5 天准确度下降）

# ========== 数据源 ==========
data_source:
  gfs:
    base_url: "https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p25.pl"
    variables:
      - HDCDC                    # 高云覆盖
      - MCDC                     # 中云覆盖
      - LCDC                     # 低云覆盖
      - PRES                     # 地面气压
      - UGRD                     # U 风速
      - VGRD                     # V 风速
      - APCP                     # 降水
      - RH                       # 湿度
      - VIS                      # 能见度
    timeout: 300                 # 下载超时（秒）
  cams:
    dataset: "cams-global-atmospheric-composition-forecasts"
    variables:
      - aod550                   # 气溶胶光学厚度 550nm
    timeout: 300
    enabled: true                # false 则降级为纯 GFS（湿度+能见度近似气溶胶）

# ========== 评分超参 ==========
scoring:
  # 品质分权重
  quality:
    hcc_weight: 0.40             # 高云品质权重
    mcc_weight: 0.20             # 中云品质权重
    boundary_weight: 0.40        # 云边界权重
    # 高云最佳区间
    hcc_optimal_min: 0.30
    hcc_optimal_max: 0.70
    # 中云最佳区间
    mcc_optimal_min: 0.10
    mcc_optimal_max: 0.40

  # 惩罚分权重
  penalty:
    lcc_penalty_threshold: 0.30  # 低云超过 30% 开始扣分
    aod_penalty_threshold: 0.50  # AOD 超过 0.50 开始扣分
    lcc_weight: 0.50
    aod_weight: 0.50

  # 补充修正
  correction:
    pressure_rising_bonus_max: 0.10    # 气压上升最多 +10%
    wind_penalty_threshold: 8.0        # 风速 >8m/s 开始扣分
    wind_penalty_max: 0.05             # 最多扣 5%
    rain_penalty_threshold: 0.10       # 降水概率 >10% 开始扣分
    rain_penalty_max: 0.20             # 最多扣 20%

  # 云边界梯度
  boundary:
    gaussian_sigma: 1.0         # 高斯平滑参数
    gradient_threshold: 0.15    # 梯度阈值

# ========== 数据库 ==========
database:
  path: "storage/glow.db"
  cache_raw_grib: true          # 是否缓存原始 GRIB2 文件
  cache_dir: "storage/cache"
  cache_days: 7                 # GRIB 缓存保留天数

# ========== 输出 ==========
output:
  show_factor_details: true     # 显示各因子明细
  show_3x3_grid: false          # 是否输出 3×3 格点详情
  language: zh                  # 中文输出
```

### 4b. 数据库设计 ⬜

SQLite 单文件，Python 标准库 sqlite3，零额外依赖。

```sql
-- 1. 原始气象数据存档
CREATE TABLE weather_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,           -- 记录写入时间
    city TEXT NOT NULL,                 -- 城市名
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    forecast_run TEXT NOT NULL,         -- GFS 预报周期 (如 2026072600)
    forecast_target TEXT NOT NULL,      -- 预报目标时间
    forecast_hour INTEGER,              -- 预报时效 (如 f005)

    -- GFS 变量
    hcc REAL,                           -- 高云覆盖 0-1
    mcc REAL,                           -- 中云覆盖 0-1
    lcc REAL,                           -- 低云覆盖 0-1
    surface_pressure REAL,              -- 地面气压 hPa
    wind_u REAL,                        -- U 风速 m/s
    wind_v REAL,                        -- V 风速 m/s
    wind_speed REAL,                    -- 合成风速 m/s
    precipitation REAL,                 -- 降水 mm
    humidity REAL,                      -- 湿度 %
    visibility REAL,                    -- 能见度 m

    -- CAMS 变量
    aod550 REAL,                        -- 气溶胶光学厚度

    -- 3×3 格点云量（JSON，用于云边界梯度）
    hcc_grid TEXT,                      -- JSON: 9 个点的高云值
    mcc_grid TEXT,
    lcc_grid TEXT
);

-- 2. 预测结果存档
CREATE TABLE predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    city TEXT NOT NULL,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    target_date TEXT NOT NULL,          -- 预测目标日期
    event_type TEXT NOT NULL,           -- sunset / sunrise
    best_time TEXT,                     -- 最佳时段
    final_score REAL NOT NULL,          -- 综合分数 0-1

    -- 各因子分数
    score_hcc REAL,
    score_mcc REAL,
    score_boundary REAL,
    score_lcc REAL,
    score_clarity REAL,
    pressure_bonus REAL,
    wind_penalty REAL,
    rain_penalty REAL,

    -- 原始因子详情（JSON 完整快照）
    factor_details TEXT,

    -- 元数据
    data_source TEXT,                   -- "GFS+CAMS" / "GFS-only"
    forecast_run TEXT
);

-- 3. 实际观测存档（手动记录，用于回测准确率）
CREATE TABLE observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    observed_at TEXT NOT NULL,
    city TEXT NOT NULL,
    event_type TEXT NOT NULL,
    actual_score REAL,                  -- 实际霞光强度 0-1
    actual_grade TEXT,                  -- 文字描述
    notes TEXT,                         -- 备注
    photo_path TEXT                     -- 照片路径
);

-- 索引
CREATE INDEX idx_weather_city_time ON weather_records(city, forecast_target);
CREATE INDEX idx_predictions_city_date ON predictions(city, target_date, event_type);
CREATE INDEX idx_observations_city ON observations(city, observed_at);
```

### 4c. 评分模型 ⬜

**数据源：GFS（主）+ CAMS（补充）**

GFS 变量（直接从 NOMADS filter API 下载原始 GRIB2）：
- 高云覆盖 (HCC) / 中云覆盖 (MCC) / 低云覆盖 (LCC)
- 地面气压 (PRES)
- U/V 风速 (UGRD/VGRD)
- 降水 (APCP)
- 湿度 (RH)
- 能见度 (VIS)

CAMS 变量（直接从 CDS API 下载）：
- AOD 550nm 气溶胶光学厚度

**评分公式：**

```
品质分（#1 物理模型）
├── score_hcc    高云品质：hcc 在 [hcc_optimal_min, hcc_optimal_max] 区间得分最高
├── score_mcc    中云品质：mcc 在 [mcc_optimal_min, mcc_optimal_max] 区间得分最高
└── score_boundary  云边界散射：3×3 格点云量梯度（高斯平滑 + 相邻差分）

惩罚分（#1 物理模型）
├── score_lcc    低云惩罚：lcc 低于 lcc_penalty_threshold 得高分
└── score_clarity 大气透明度：AOD 低于 aod_penalty_threshold 得高分

补充修正（#2 经验模型）
├── pressure_bonus  气压上升趋势 → 正修正（最多 +pressure_rising_bonus_max）
├── wind_penalty    风速过大 → 负修正（最多 -wind_penalty_max）
└── rain_penalty    降水概率高 → 负修正（最多 -rain_penalty_max）

最终分数 = (品质分 × 惩罚分) × (1 + 补充修正)
```

**格点策略：**
- 目标城市周围 3×3 格点（grid_radius × grid_size）
- 中心点用于各因子评分
- 外围 8 点用于计算云边界梯度

**时间策略：**
- astronomy.py 计算日落/日出时间
- 日落/日出前后各取 event_window 个时间步，间隔 event_interval 小时
- GFS 预报周期按 forecast_cycle 配置选择（latest 或指定 00z/06z/12z/18z）

### 4d. 输出格式 ⬜

> 报告定位：给 agent 读的数据卡片，不是给用户的成品。
> **reporter 约束：报告中所有理想区间、阈值、权重等超参必须从 config.yaml 运行时读取并回填，禁止硬编码。** 这样回测调参只需改 config.yaml，报告注释自动同步。
> 代码输出原始数据 + 处理后评分 + 参考区间，agent 结合经验做最终解读。
> 超参来自 config.yaml，可通过回测调整，报告本身不加免责声明。

```
[晚霞预测报告]
地点: 杭州 30.27°N 120.16°E
事件: 7月27日 日落 19:12 (北京时间)
数据源: GFS 7月26日 18:00UTC 起跑 + CAMS AOD
预报依据: 日落时段对应 GFS 第11小时预报 (起跑后11小时)
预报提前量: 约提前11小时获知结果
最佳观测时段: 18:00-19:30 (北京时间)

[原始气象数据]
高云覆盖: 0.62          (理想区间 0.30-0.70, 当前处于理想区间)
中云覆盖: 0.18          (理想区间 0.10-0.40, 当前处于理想区间)
低云覆盖: 0.08          (越低越好, <0.30 无遮挡, 当前优秀)
地面气压: 1013 hPa       (日落前3小时 1011→1013, 上升2hPa, 利好)
风速: 3.2 m/s           (阈值<8 无影响, 当前无影响)
降水: 0 mm              (阈值>0.1mm 不利, 当前无影响)
湿度: 65%               (仅AOD不可用时参考, <40%好)
能见度: 12000 m         (仅AOD不可用时参考, >10km好)
AOD550: 0.15            (<0.5干净 >1.0浑浊, 当前较干净)
云边界梯度: 0.23         (越高越好, 当前偏低)

[评分]
品质分: 0.68
  ├─ 高云品质: 0.80      (0.62落在理想区间内)
  ├─ 中云品质: 0.55      (0.18接近理想下限)
  └─ 云边界: 0.35        (梯度偏低, 云边缘较平直)
惩罚分: 0.87
  ├─ 低云: 1.00          (无遮挡)
  └─ 透明度: 0.74        (AOD 0.15, 大气较干净)
修正项: +0.07
  ├─ 气压: +0.07         (上升趋势, 天气转好)
  ├─ 风速: 0             (3.2m/s, 无影响)
  └─ 降水: 0             (0mm, 无影响)
综合分: 0.63

[参考分级]
>0.7 大概率有霞
0.4-0.7 有一定可能
<0.4 基本没戏
```

### 4e. CLI 接口 ⬜

```bash
# 基本查询
python glow_predict.py --location 杭州
python glow_predict.py --location 杭州 --type sunrise

# 自定义坐标
python glow_predict.py --lat 30.27 --lon 120.16

# 指定日期和预报周期
python glow_predict.py --location 杭州 --date 2026-07-27 --cycle 12z

# 查看历史趋势
python glow_predict.py --location 杭州 --history 7

# 记录实际观测（回测用）
python glow_predict.py --location 杭州 --observe "火烧云很美" --score 0.85

# 查看准确率统计
python glow_predict.py --location 杭州 --accuracy
```

### 4f. 实现要求 ⬜
- [ ] **独立工程**，不 import chromasky_toolkit / sunset_prediction
- [ ] 所有可配参数在 config.yaml，代码不硬编码
- [ ] 依赖：cfgrib + eccodes + cdsapi + numpy + ephem + pyyaml + requests（conda 环境已有）
- [ ] 无 API Key 需求（GFS NOMADS 免费无注册；CDS Key 已配置）
- [ ] CAMS 不可用时自动降级（cams.enabled: false）
- [ ] 所有原始数据 + 预测结果存入 SQLite
- [ ] 支持 GRIB2 缓存（cache_raw_grib），避免重复下载

### 4g. 开发步骤（TDD）⬜

> 评分模型采用 TDD：先写测试用例，再写实现
> 数据层/工具层先实现后测试

- [x] 4g.1 创建工程目录结构 + conftest.py
- [x] 4g.2 编写 config.yaml + config.py
- [x] 4g.3 编写 tests/test_geo.py → 实现 utils/geo.py ✅ 20 tests
- [x] 4g.4 编写 tests/test_astronomy.py → 实现 utils/astronomy.py ✅ 11 tests
- [x] 4g.5 编写 tests/test_db.py → 实现 data/db.py ✅ 8 tests
- [x] 4g.6 编写 tests/test_quality_score.py → 实现 model/quality_score.py ✅ 15 tests
- [x] 4g.7 编写 tests/test_penalty_score.py → 实现 model/penalty_score.py ✅ 17 tests
- [x] 4g.8 编写 tests/test_correction.py → 实现 model/correction.py ✅ 17 tests
- [x] 4g.9 编写 tests/test_fusion.py → 实现 model/fusion.py ✅ 7 tests
- [x] 4g.10 编写 data/gfs_fetcher.py（NOMADS 下载）✅ 端到端验证通过
- [x] 4g.11 编写 data/cams_fetcher.py（CDS 下载）✅ 修复请求参数，ZIP 解压通过
- [x] 4g.12 编写 data/parser.py（GRIB2 解析）+ tests/test_parser.py ✅ 13 tests
- [x] 4g.13 编写 output/reporter.py ✅ 阈值从 config 运行时回填
- [x] 4g.14 编写 glow_predict.py（CLI 入口）✅ 全流程串联
- [x] 4g.15 全量 pytest 通过 ✅ 108 tests
- [x] 4g.16 集成测试：杭州晚霞查询 ✅ GFS+CAMS 双源完整报告
- [x] 4g.17 对比 #2 sunset-prediction 结果验证合理性 ✅ 核心因子一致（高云97-100%→基本没戏），综合分 0.19 vs 0.10 方向一致
- [x] 4g.18 数据库验证（历史查询）✅ weather_records + predictions 正常存取，accuracy 在无 observations 时正确返回 0 样本

**当前进度：108 tests passed，Phase 4 全部完成（4g.1-4g.18），可进入 Phase 5 Skill 封装**

---

## Phase 4b: 评分模型对齐 chromasky-toolkit ⬜

### 背景

重新审视 #1 chromasky-toolkit (`glow_index.py`) 后发现，当前 glow_predict 的评分模型跟它在三处存在**物理正确性分歧**，而当前 3×3 梯度版（`boundary_score`）也只在算"头顶云层破碎度"，不是真正的"天边云距离"。本阶段按 chromasky 的物理模型重做评分核心，不做无校准的数值猜测。

### chromasky 对比发现（重做依据）

逐项对比记录如下，决定本阶段改动的边界：

| 维度 | chromasky | 当前 glow_predict | 判断 |
|---|---|---|---|
| 惩罚项合成 | `penalty = lcc_s × aod_s` 乘法 | `lcc×0.5 + clarity×0.5` 加权和 | **改**：乘法符合"任一短板致命" |
| 天边云因子 | 沿太阳方位角射线找高云<0.1 的距离 | 3×3 高斯梯度（头顶破碎度） | **改**：chromasky 物理正确 |
| 提前退出 | 头顶 HCC<0.1 → final=0 | 无 | **改**：补上，省算 + 物理合理 |
| 搜索半径 | MAX=500km, OPTIMAL=400km | 原 4b 计划 200/30 | **照搬**：切向几何决定，非经验值（见下） |
| 品质项权重 | boundary 0.8 / hcc 0.1 / mcc 0.1 | 0.4/0.2/0.4 | **不照搬**：保留当前，回测校准 |
| HCC/MCC/LCC 曲线 | 阶梯 | 线性 | **不动**：线性更平滑，回测梯度信息更丰富 |
| 降级方案 | 无（CAMS 挂了终止） | 湿度+能见度代理 AOD | **不动**：你更鲁棒 |
| 修正项 | 无 | 气压/风/降水 | **不动**：你的设计亮点 |

**核心原则**：移植物理模型结构（乘法惩罚 + 方向性云边界 + 提前退出），**不移植具体阈值**。chromasky 的 400/500km 是它跑全国网格时的经验值，你做单城市预测未必适用——数值参数全部留空或给保守默认，靠 `obs_horizon` vs `obs_glow` 相关性回测后填。

### 改动清单

#### 4b.1 惩罚项改乘法合成 ✅  [最高优先级，零成本]
- 当前 `penalty_score.compute_penalty` 最后一行：`score = lcc_s*0.5 + clarity_s*0.5`
- 改为：`score = lcc_s * clarity_s`
- 副作用：当 AOD 降级走 `humidity_clarity_proxy` 时，乘法会把湿度+能见度的误差放大。需确认降级路径下 `clarity_s` 的取值范围仍合理（当前 0-1，乘法后范围 0-1，OK）
- 更新 `test_penalty_score.py`：原"加权和"边界 case 改"乘积"
- 文件：`model/penalty_score.py` + `tests/test_penalty_score.py`
- **完成**：TDD 流程，5 个新测试覆盖乘法特性（任一短板致命 / 不再依赖权重 / 范围 [0,1]），原 `test_no_data` 期望值从 0.75 → 0.5。22/22 penalty 测试通过，全量 111 passed（2 个 pre-existing failures 与本变更无关）。

#### 4b.2 提前退出：头顶无高云直接归零 ✅
- `glow_predict.py` 评分段，调用 `compute_quality` 前判断
- `if weather.get("hcc", 0) < 0.1: final_score = 0.0` 跳过 boundary 计算
- 物理依据：霞光需要云作为载体，头顶完全无高云则无霞光（chromasky glow_index.py:133）
- 例外处理：降级模式下若 hcc 缺失不触发（避免误杀）
- 文件：`glow_predict.py` + `tests/test_fusion.py`
- **实现位置调整**：提前退出放在 `model/quality_score.py::compute_quality` 而非 `glow_predict.py`，因为它已接收原始 hcc，且能跳过 `boundary_score` 计算。放 CLI 入口反而难单测、错位。
- **阈值**：`cloud_zero_threshold` 默认 0.1，从 `scoring.quality.cloud_zero_threshold` 读取（4b.6 会正式加入 config.yaml，当前 `q.get(..., 0.1)` 给默认值）
- **完成**：TDD 流程，7 个新测试覆盖（< 阈值归零 / = 阈值不触发 / > 阈值正常 / 跳过 boundary / 阈值可配 / 结构完整）。22/22 quality 测试通过，全量 118 passed。

#### 4b.3 天边云距离因子（替换 3×3 梯度）✅ [函数 + 接入完成]
- ~~删除 `quality_score.boundary_score`（3×3 高斯梯度）~~ → 接入时再删
- 新增 `compute_boundary_distance(hcc_2d, center_lat, center_lon, sun_azimuth, config)` ✅
  - 沿太阳方位角每 `search_step` km 采样，大圆距离公式生成坐标
  - 从 2D 高云网格 `interp` 线性插值取值，`fill_value=1.0`（出界算满云）
  - 找第一个 `hcc < cloud_zero_threshold` 的点，返回距离
  - 距离→分数：`≤optimal_distance` 满分线性升，`≥max_search_distance` 归零，中间线性降
- 与 chromasky `_find_cloud_boundary_distance` 算法一致，**但参数默认值留空/保守**
- 文件：`model/quality_score.py` + `tests/test_quality_score.py`
- **完成**：TDD 流程，12 个测试覆盖（返回结构 / 全晴空第一步 / 全满云 max / optimal 满分 / max 归零 / 线性升 / 线性降 / 出界 fill_value=1.0 / 不同方位角 / 阈值可配 / 范围 [0,1]）。145/145 passed。
- **接入延后到 4b.7 前**：~~`compute_boundary_distance` 函数已就绪，但 `compute_quality` 还在用旧 `boundary_score`（3×3 梯度）。~~ **已接入（4b.6 后立即做）**：
  - `compute_quality` 新签名：`(hcc, mcc, hcc_2d, lat, lon, sun_azimuth, config)`，config 是完整 scoring dict。删旧 `boundary_score` + `hcc_grid`/`mcc_grid` 参数。
  - `glow_predict.py` 评分段调 `sun_azimuth` 算方位角传入。
  - **修复 sun_event_time tz bug**：旧 `utc_time + timedelta` 后 tzinfo 仍 UTC，导致 `sun_azimuth` 把本地时间当 UTC，方位角算成 45°（东北）。改 `astimezone(local_tz)`。TDD 加 2 测试。
  - **mock 端到端验证**：quality=0.6 × penalty=0.9 × (1+0.067) = 0.576，链路正常。
  - 153 passed。遗留：缓存 batch1 只含 sp 不含云变量（历史下载问题），reporter 还用旧字段名（4b.7 改）。
- **fill_value 设计偏离 chromasky**：chromasky 用 `fill_value=0`（出界算晴空，因全国网格大概率延伸到晴空海洋），我们用 `fill_value=1.0`（出界算满云，单城市下载区域 ±5° 出界到未知陆地/海洋，保守不假设晴空）。测试 `test_fill_value_one_on_out_of_grid` 验证此设计。

#### 4b.4 parser 返回 2D 高云网格 ✅
- `parse_gfs_variables` 新增返回 `hcc_2d: xr.DataArray`（latitude/longitude 维度，0-1）
- 现有 3×3 格点返回保留（`hcc_grid` 等，其他模块仍用）
- 文件：`data/parser.py` + `tests/test_parser.py`
- **完成**：TDD 流程，7 个新测试覆盖（返回 key / 是 DataArray / 有 lat-lon 维度 / 0-1 范围 / 网格大小匹配下载 / 与 hcc_grid 一致 / hcc 缺失返回 None）。19/19 parser 单元测试通过，全量 133 passed。
- **设计决定**：`hcc_2d` 取整个下载区域（±5° ≈ 10°×10°），不是 3×3 子集——4b.3 天边云搜索要 500km ≈ 4.5°，3×3 网格太窄。`ds[hcc_var_name].copy()` 后 `/ 100.0` 归一化（与 `hcc_grid` 同逻辑）。`fill_value` 留给 4b.3 `compute_boundary_distance` 的 interp 处理。

#### 4b.5 天文计算新增太阳方位角 ✅
- 新增 `sun_azimuth(lat, lon, event_time, tz_offset=8) -> float` 返回 0-360°
- 日落约 280-300°（西偏北），日出约 60-120°（东偏南）
- 用 ephem `Sun(obs).az`，注意 event_time 是本地时间需转 UTC
- 文件：`utils/astronomy.py` + `tests/test_astronomy.py`
- **完成**：TDD 流程，8 个测试覆盖（返回范围 / 日落西方 / 日出东方 / 正午偏南 / 本地→UTC 转换 / 默认 tz_offset / 不同经度差异 / 随时间变化）。19/19 astronomy 测试通过，全量 126 passed。
- **ephem 约定确认**：`float(sun.az)` 给弧度，用 `math.degrees()` 转度，杭州日落实测 293°（符合预期西偏北）。aware datetime 直接用，naive 按 tz_offset 减去偏移得 UTC。

#### 4b.6 config.yaml 参数 ✅
```yaml
boundary:
  max_search_distance: 500.0  # km，切向几何上限（高云10km高度 → 357km + 折射余量）
  search_step: 10.0           # km，与 chromasky 一致
  cloud_zero_threshold: 0.10  # 射线上 hcc < 此值算晴空点
  optimal_distance: 400.0     # km，天边云最佳距离（chromasky 同值，物理决定非经验值）
  earth_radius: 6371.0
```
- **参数依据（非照搬经验）**：日落时阳光切向射来，高云(~10km高)被照亮的最远水平距离 = R·arccos(R/(R+h)) ≈ 357km，加折射余量取 400/500。这是几何决定，单城市和全国网格一样。
- `download_padding=5.0` (±5°≈±555km) 已覆盖 500km 搜索，无需改下载范围
- 删除旧 `gaussian_sigma` / `gradient_threshold`（3×3 梯度的残留）
- `scoring.quality.boundary_weight` 保持 0.40 不动（权重靠回测校准，不靠照搬）
- 文件：`config.yaml`
- 删除旧 `gaussian_sigma` / `gradient_threshold`（3×3 梯度的残留）
- `scoring.quality.boundary_weight` 保持 0.40 不动（不照搬 chromasky 0.8，回测再说）
- 文件：`config.yaml`
- **完成**：TDD 流程，新建 `tests/test_config.py`（9 个测试：boundary 5 参数存在性 + 2 个旧 key 移除 + quality.cloud_zero_threshold）。config.yaml boundary 段重写，加物理依据注释。`scoring.quality.cloud_zero_threshold: 0.10` 也加入（4b.2 提前退出阈值，与 boundary.cloud_zero_threshold 是两个独立参数：一个管头顶无云，一个管射线晴空判定）。154 passed。
- **死代码待清理**：`compute_quality` 的 `config.get("gaussian_sigma", 1.0)` 兜底仍在，留到接入时（4b.7 前）和删 `boundary_score` 一起清理。

#### 4b.7 reporter 报告更新 ✅
- "云边界梯度: 0.23" → "天边云距离: {dist}km (方位{az}°) {有云缝/四面满云}"
- 阈值从 config 运行时回填（保持 reporter 约束）
- 文件：`output/reporter.py`
- **完成**：
  - `compute_quality` 返回值加 `boundary_distance`（km），提前退出路径返回 0
  - `glow_predict.py` 把 `boundary_distance`/`sun_azimuth` 存进 weather dict（替代旧 `boundary_gradient`）
  - reporter 新增 `describe_boundary_distance(dist, optimal, max)`，输出"天边云距离: 380km (方位293°) (最佳~400km, >500km 无云缝, 天边云位置较佳)"
  - 评分段"云边界" → "天边云: 0.95 (380km, 天边云位置较佳)"
  - 阈值从 `config_scoring["boundary"]` 运行时读取
- **额外修复：下载残缺文件校验**（fetcher）：
  - 根因：缓存文件检查 `size > 1024` 太宽松，2.9KB 残缺文件（只有 sp 没有云变量）被当有效缓存
  - 新增 `validate_gfs_grib(path, variables)`：用 cfgrib 打开校验含全部预期变量
  - `download_gfs_grib` 两处接入：(1) 缓存命中前校验，残缺则删重下；(2) 下载后校验，残缺则删返回 False
  - TDD：`tests/test_gfs_fetcher.py` 6 个测试
  - 实测：删残缺缓存重下，16KB 含 hcc/mcc/lcc/sp，parser 正常解析

#### 4b.8 测试目标 ✅
- `test_compute_boundary_distance`：mock 2D 网格，case 含全满云/全晴空/近边界/远边界/出界 ✅
- `test_penalty_score`：乘法合成的边界 case ✅
- `test_fusion`：提前退出路径 ✅
- 目标：108 → ~118 tests → **实际 181 passed，远超目标**
- **完成**：
  - `tests/test_reporter.py` 新建 18 个测试（reporter 此前 0% 覆盖，4b.7 大改必须有保护）：format_score_bar / describe_boundary_distance 6 个边界 / generate_report 9 个（含天边云距离格式、旧字段移除、阈值从 config 读取、日出日落标题）
  - `tests/test_correction.py` +2 个 None 容错测试（真实数据暴露：parser 对 precipitation 返回 None 时崩溃）
  - **修 correction None 健壮性**：入口对 None pressure/wind/precip 给默认值
  - **修 reporter None 健壮性**：`weather.get("x", 0)` 改 `weather.get("x") or 0`（显式 None 也转 0）
  - **真实端到端验证**（用缓存 GFS+CAMS）：杭州 7/27 日落，hcc=1.0 满云 → 天边云距离 500km 四面满云 → 综合分 0.01 基本没戏，物理正确
- **覆盖率**：model/* 96-100%，utils/* 100%，parser 86%，reporter 从 0% 提升。cams_fetcher 0%（网络依赖，历史问题）

### 执行顺序

4b.1（惩罚项乘法）→ 4b.2（提前退出）→ 4b.5（sun_azimuth）→ 4b.4（parser hcc_2d）→ 4b.3（boundary_distance）→ 4b.6（config）→ 4b.7（reporter）→ 4b.8（测试）

> 顺序调整说明：先做 4b.1/4b.2（零成本高价值），再做依赖链 4b.5→4b.4→4b.3（sun_azimuth 是 boundary_distance 的输入，parser 是 boundary_distance 的数据源），最后 config/reporter/测试收口。

### 不做的事

- 不照搬 chromasky 的 400/500km 阈值——~~它跑全国网格，你做单城市，尺度不同~~ **（已修正：400/500 是切向几何决定，单城市同样适用，照搬）**
- 不改 HCC/MCC/LCC 的线性曲线为阶梯——线性更利于回测
- 不改品质项权重为 0.8/0.1/0.1——权重靠回测校准，不靠照搬
- 不动降级方案和修正项——这是你比 chromasky 好的地方


---
### 设计原则
- 三个功能（预测/观测回测/分析调参）是同一个 skill `sunset-glow` 的多个子功能
- agent 一问一答式引导观测反馈，每次只问一个维度，用户可随时退出
- 每个观测问题带简单识别方法，不假设用户懂气象
- observations 渐进写入，答几项存几项，没答的留 NULL

### Skill 目录结构

```
~/.openclaw/skills/sunset-glow/
  SKILL.md                          # 触发词 + 总流程 + 子功能路由
  glow_predict/                     # 工程代码（从 /home/workspace/ws/sunset-glow/glow_predict 整体移入）
  references/
    predict.md                      # 预测功能：CLI 调用方式、报告解读、agent 输出模板
    observe.md                      # 观测反馈：7维度识别方法、一问一答话术、写入流程
    backtest.md                     # 回测分析：偏差矩阵、因子贡献分析、调参建议
```

SKILL.md 精简，只放触发规则和子功能路由。三个功能的详细流程各自放在 references/ 下，agent 按需加载。

### 5a. 预测功能
- [x] SKILL.md 编写 ✅ 触发词 + 子功能路由 + 通用信息
- [x] references/predict.md ✅ CLI 调用方式 + agent 输出要求 + 解读要点
- [x] glow_predict 代码 symlink 链入 skill 目录

### 5b. 结构化观测反馈

**观测维度（对应评分因子 + 新增天边云）：**

| 维度 | 对应因子 | 问题 | 取值 |
|------|---------|------|------|
| obs_hcc | 高云品质 | 丝状薄云、能透太阳轮廓、白色毛发感（卷云） | 0=没有 1=几缕 2=铺满半边天 |
| obs_mcc | 中云品质 | 灰白片状、有厚度感、太阳透过变模糊（高积云） | 0=没有 1=几片 2=大面积 |
| obs_lcc | 低云惩罚 | 底部扁平暗灰、挡光最狠、离地最近（积云/层云） | 0=没有 1=几朵 2=遮挡天边 |
| obs_horizon | 新因子 | 日落方向地平线有无云缝、太阳能否直射 | 0=全堵死 1=有缝隙 2=大晴天 |
| obs_glow | 最终效果 | 霞光实际强度 | 0=啥也没有 1=微红 2=明显火烧云 3=史诗级 |
| obs_wind | 风速修正 | 体感风力 | 0=无风 1=明显有风 2=很大风 |
| obs_visibility | 能见度/透明度 | 空气通透感 | 0=灰霾 1=一般 2=通透 |

**交互流程（一问一答）：**
1. agent 发预测结论，问用户日落后是否方便观察
2. 用户同意后，agent 逐个提问（每次一个维度，带识别方法）
3. 用户随时可退出（"不看了"），已回答的照样存
4. 全部回答后，agent 做预测 vs 实际偏差对比，点出哪里不准
5. 深夜/明显阴天 agent 可主动不问

**数据库变更：**
- observations 表扩字段：`obs_hcc, obs_mcc, obs_lcc, obs_horizon, obs_glow, obs_wind, obs_visibility`（整数，可 NULL）
- 原 `actual_score / actual_grade` 保留为可选（obs_glow 为主）

**待开发：**
- [x] 5b.1 observations 表扩字段 + migration ✅
- [x] 5b.2 db.py 新增 update_observation（渐进写入）✅
- [x] 5b.3 references/observe.md ✅ 7维度识别方法 + 一问一答话术

### 5c. 回测分析
- [x] references/backtest.md ✅ 查询命令 + agent 分析框架 + 调参建议格式

### 5d. 超参调参
- [ ] agent 基于回测数据建议调整方向（人工确认后改 config.yaml）
  - 品质分区间（高云 0.3-0.7、中云 0.1-0.4）
  - 惩罚阈值（低云 0.3、AOD 0.5）
  - 修正权重（气压 ±0.10、风速 8m/s、降水 0.1mm）
  - obs_horizon 是否需要加入评分模型
- [ ] config.yaml 修改后自动重新跑历史数据验证改善

### 5e. 其他增强（暂不做）
- [ ] 微信定时推送
- [ ] 多城市批量查询 + 排行榜
- [ ] 模型超参自动调优

## Phase 6: 地标级定位 + 海拔修正 ⬜

> **依赖 Phase 4b.3**：天边云方向搜索实现前，同城内地标坐标差异对各因子几乎无影响（头顶云/AOD/气象场均在 GFS 同一格点内），做地标定位没价值。4b.3 上线后，沿太阳方位角 500km 射线对起点敏感，地标定位才有实质意义。

### 背景

当前 `config.yaml` 城市表是城市中心点坐标（如杭州 30.27, 120.16），用户说"杭州"算的是市中心。但用户实际可能在西湖边、良渚、千岛湖——同一"杭州"实际位置能差 150km，日落方位角、天边云搜索起点、日落时刻都有实质差异。

### 可行性结论

- **地理精度不是瓶颈**：GFS 0.25° 网格内同城地点差异对头顶云/AOD 无影响，敏感的只有天边云射线（4b.3）和日落时刻
- **数据源已有**：环境内置高德地图 MCP（`maps_text_search` / `maps_geo`），可查地标/小区/景点坐标，精度 10-50m，零成本
- **Python 代码几乎不动**：只需在 agent 流程层加"地名 → 坐标"的解析步骤

### 改动清单

#### 6.1 predict.md 加地标解析流程 ⬜
- agent 收到 `--location 杭州 西湖` 或 "我在良渚" 时：
  1. 调高德 `maps_text_search` 查候选 POI
  2. 若跨城歧义（如"西湖公园"全国几十个）→ 让用户确认城市
  3. 拿到坐标后传 `glow_predict.py --lat X --lon Y`
- 用户只说城市名时仍走 `config.yaml` 城市表 fallback
- 文件：`references/predict.md`

#### 6.2 报告回显实际坐标 ⬜
- reporter 显示 `地点: 杭州 西湖 30.24°N 120.15°E (海拔 12m)` 而非城市名
- 让用户知道算的是哪个具体点，避免"杭州"歧义
- 文件：`output/reporter.py`

#### 6.3 海拔修正天边云搜索 ⬜  [可选，看回测]
- 4b.3 的切向几何假设观测者在海平面
- 海拔 h 的观测者地平线距离 = R·arccos(R/(R+h))，h=500m 时地平线远约 25km
- 若回测发现山顶观测点系统性偏差大，再加 `optimal_distance += altitude_correction`
- 默认不做，标记为 4b.3 上线后的观测驱动项

### 不做的事

- **网格分辨率提升**：GFS 原生 0.25°，插值加密不产生真实信息，单点预测收益极低
- **同城内细分地标**（西湖 vs 钱江新城）：4b.3 之前结果差 < 0.02，用户感知不到
- **观测点遮挡建模**（山/楼挡视线）：复杂度太高，留给未来

### 执行顺序

4b.3 完成 → 6.1（地标解析）→ 6.2（报告回显）→ 6.3（海拔修正，观测驱动）

## 关键依赖

| 依赖 | 说明 | 费用 | 状态 |
|------|------|------|------|
| GFS NOMADS | 主数据源（云量+气象变量） | 免费无注册 | ✅ 已验证可用 |
| CDS API | 补充数据源（AOD 气溶胶） | 免费需注册 | ✅ Key 已配置 |
| conda 环境 sunset-glow | cfgrib/eccodes/numpy/ephem | 已有 | ✅ 已创建 |
| SQLite | 数据持久化 | Python 内置 | ✅ 无需安装 |

## 决策记录

- 2026-07-26: 项目启动，工作目录 `/home/workspace/ws/sunset-glow`
- 2026-07-26: #2 sunset-prediction 跑通（零依赖，秒出结果）
- 2026-07-26: #1 chromasky-toolkit 跑通（conda 环境，CDS Key 配置）
- 2026-07-26: 修复 #1 地图裁剪 bug + 变量属性 bug
- 2026-07-26: 确定融合方案 — GFS（主）+ CAMS（补充），直接从原始源拉取
- 2026-07-26: 确定独立工程 glow_predict/，不依赖 #1 #2 代码
- 2026-07-26: 确定模块化工程架构（data/model/output/utils 分层）
- 2026-07-26: 确定加入 SQLite 持久化（weather_records / predictions / observations）
- 2026-07-26: 确定所有可配参数集中 config.yaml（城市/网格/超参/时间/数据源）
- 2026-07-26: 确定支持预报周期选择（latest 或指定 00z/06z/12z/18z）
- 2026-07-27: 确定最终形态 OpenClaw Skill（预测/回测/调参三大功能）
- 2026-07-27: 确定报告为 agent 数据卡片，代码机械化输出，agent 做最终分析
- 2026-07-27: reporter 所有阈值从 config.yaml 运行时回填，禁止硬编码
- 2026-07-27: 修复 GFS 气压单位 bug（Pa→hPa）
- 2026-07-27: 修复 CAMS fetcher（去 area、netcdf_zip、ZIP 解压、type=forecast）
- 2026-07-27: 修复 CAMS parser（forecast_period timedelta 维度适配）
- 2026-07-27: Phase 4 全部完成（108 tests，4g.1-4g.18）

## 遇到的错误

| 错误 | 原因 | 解决方案 | 阶段 |
|------|------|---------|------|
| CDS 403 Forbidden | ~/.cdsapirc 未配置 + 协议未接受 | 配置 cdsapirc + 用户勾选协议 | Phase 3 |
| 地图 192×966 竖条 | bbox_inches='tight' + transparent=True 过度裁剪 | 去掉这两个参数 | Phase 3 |
| 地图标题 "High cloud cover" | 变量属性从 GFS 模板继承未清除 | 保存时重写 long_name | Phase 3 |
| GFS 气压 100632 hPa | parser 未转换单位，GFS sp 输出 Pa | 除以 100 转 hPa | Phase 4 |
| CAMS 400 Bad Request | 传了 area 参数，CDS API 不接受 area+netcdf_zip | 去掉 area，用 netcdf_zip 格式 | Phase 4 |
| CAMS parser TypeError | forecast_reference_time 维度未 squeeze | 适配 forecast_period + squeeze | Phase 4 |
| compute_quality None 崩溃 | parser 缺云变量返回 None，get("hcc",0) 仍 None | 入口 None→0 容错 | Phase 4b后续 |
| 下载批次部分失败返回残缺 | batch1 失败 batch2 成功仍返回非空 | 末尾校验变量覆盖，缺失返回 {} | Phase 4b后续 |
| 静默退旧 GFS 周期 | HEAD 失败退前天周期不提示 | 加 now 参数 + 年龄>max_age warning | Phase 4b后续 |
