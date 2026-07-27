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

## Phase 4b: 天边云距离因子（从 #1 移植）⬜

### 背景

当前"云边界梯度"只算 3×3 格点局部差异，满云时梯度恒为 0，无区分度。需要移植 #1 chromasky-toolkit 的方向性云边界搜索：沿日落/日出方位角方向搜索天边有无云缝。

### 原理

太阳光从地平线方向射来，如果那个方向有云缝（高云 <0.1），光线能穿透照射到低层大气产生霞光。如果四面八方全是满云，没有缝隙，就不会有霞光。

### 改动清单

#### 4b.1 GFS 下载范围扩大
- 当前：只下载中心点附近小区域
- 改为：高云数据单独下载 ±2° 范围（约 ±200km），支持最大搜索距离
- 其他变量（气压、风等）仍用小范围，不需要改
- 文件：`data/gfs_fetcher.py` + `config.yaml`

#### 4b.2 parser 解析 2D 高云网格
- 当前：只取中心点值 + 3×3 格点
- 新增：返回高云覆盖的 2D xarray DataArray（用于方向性插值搜索）
- 其他变量解析不变
- 文件：`data/parser.py`

#### 4b.3 天文计算新增太阳方位角
- 新增 `sun_azimuth(lat, lon, event_time) -> float` 返回太阳方位角（度）
- 日落时方位角约 290°（西北→西），日出时约 110°（东南→东）
- 用 ephem 的 Sun().alt 和 Sun().az 计算
- 文件：`utils/astronomy.py`

#### 4b.4 品质分算法替换
- 删除：当前 `compute_boundary`（3×3 局部梯度）
- 新增：`compute_boundary_distance(hcc_2d, center_lat, center_lon, sun_azimuth, config)`
  - 沿方位角方向每 5km 采样，用大圆距离公式生成坐标
  - 从 2D 高云网格线性插值取值
  - 找到第一个高云 <0.1 的点，返回距离
  - 距离 → 分数转换：≤30km 满分，>200km 零分，线性过渡
- 文件：`model/quality_score.py`

#### 4b.5 config.yaml 新增参数
```yaml
boundary:
  max_search_distance: 200    # 最大搜索距离 km
  search_step: 5              # 步长 km
  cloud_zero_threshold: 0.1   # 云量低于此值认为"无云"
  optimal_distance: 30        # 最佳距离 km（此距离内分数最高）
  earth_radius: 6371          # 地球半径 km
```

#### 4b.6 品质分权重调整
- 当前：高云 40% + 中云 20% + 局部梯度 40%
- 调整为：高云 30% + 中云 20% + 天边云距离 50%
- 天边云是最关键因子（#1 也给了最高权重 8:1:1）

#### 4b.7 reporter 报告更新
- "云边界梯度" → "天边云距离"
- 显示：距离 km + 方位角 + 有无云缝
- 例：`天边云距离: 45km (方位280°) 有云缝` 或 `天边云距离: >200km 四面满云`

#### 4b.8 测试
- `test_boundary_distance`：mock 2D 网格测试方向性搜索
- 边界 case：全满云、全晴空、近边界、远边界
- 目标：回归 108 tests → ~120 tests

### 执行顺序

4b.1 → 4b.2 → 4b.3 → 4b.4 → 4b.5 → 4b.6 → 4b.7 → 4b.8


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
