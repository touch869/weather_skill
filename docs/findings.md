# 研究发现 — 晚霞/朝霞预测

## 开源项目调研

### #1 chromasky-toolkit (⭐ 推荐)
- **仓库**: `github.com/lanseria/chromasky-toolkit`
- **语言**: Python 3.12+
- **原理**: GFS 云量预报 + CAMS 气溶胶数据 → 混合评分模型
- **评分模型**: 品质分（高/中云形态、云边界距离）× 惩罚分（低云遮挡、AOD）
- **输出**: 暗色主题地图 PNG + XYZ 瓦片（可叠加 MapLibre/Mapbox）
- **部署**: Docker 一键部署，内置 FastAPI Web 界面 + XYZ 瓦片生成
- **定时**: 每日凌晨 1:30 自动更新
- **依赖**: 需要 CDS API Key（哥白尼气候数据中心，免费注册）
- **许可**: MIT

### #2 sunset-prediction (⭐ 推荐)
- **仓库**: `github.com/r-ayin/sunset-prediction` (17 stars)
- **语言**: Python
- **原理**: 5 因子模型，基于学术研究 (Henriksson 2019, Chen 2022)
- **5 因子**:
  1. 云层覆盖 (35%) — Open-Meteo hourly 云量
  2. 云层高度 (2%) — 中低云分布
  3. 大气湿度 (25%) — AOD 能见度
  4. 气压趋势 (15%) — 40-60% 准确率
  5. 风速 (10%) — 风速影响云形态
  6. 降水概率 (15%) — 降水 = 差
- **自评**: v2.0 综合准确率 76%，比 SunsetWx 付费 API 准 2.2x
- **API**: Open-Meteo（免费，无需 key）+ 可选 SunsetWx（付费）
- **用法**: `python predict-sunset.py --location 上海 --date 2026-05-07`
- **输出**: 落日质量百分比 + 日落时间窗 + 最佳观测时段 + 云层详情
- **许可**: MIT

### #3 sunset-quality-predictor
- **仓库**: `github.com/leomancini/sunset-quality-predictor` (3 stars)
- **语言**: PHP
- **状态**: 无描述，代码量较大 (27MB)，2年未更新
- **评价**: ⚠️ 不推荐。PHP 技术栈不匹配，项目不活跃

### #4 skyglow-forecast
- **仓库**: `github.com/jasonxiang1990666-web/skyglow-forecast`
- **语言**: JavaScript (微信小程序)
- **功能**: 朝霞/晚霞/火烧云/降雨预测，小程序界面
- **状态**: 2026-07-25 刚创建（1天前），0 star
- **评价**: ⚠️ 太新，未经验证。微信小程序形态，代码参考价值有限。但功能定位值得关注

### #5 sunset-predictor-card (Home Assistant)
- **仓库**: `github.com/mishasyrbu/sunset-predictor-card`
- **语言**: JavaScript (Home Assistant Lovelace 卡片)
- **功能**: 在 HA 仪表盘显示晚霞质量预测，带动画评分环、天气详情网格、多语言
- **状态**: HA 社区插件，面向智能家居用户
- **评价**: ⚠️ 仅 HA 前端卡片，不是独立预测引擎。依赖其他 HA 集成提供数据。如果未来想在 HA 里展示可以考虑

## 在线服务

### SunsetWx (`sunsetwx.com`)
- 专业晚霞/朝霞预测，覆盖全球
- Sunburst RESTful API: `GET /v1/quality?type=sunset&geo=lat,lon`
- 返回质量百分比、温度、黄昏阶段（民用/航海/天文）
- 付费订阅，非商业有计划
- 已和 The Weather Channel 合作

## 技术对比

| 维度 | sunset-prediction | chromasky-toolkit |
|------|-------------------|-------------------|
| 定位 | 轻量脚本，单点预测 | 完整系统，区域地图 |
| 数据源 | Open-Meteo (免费) | GFS + CAMS (免费，需注册) |
| 输出 | 文本/百分比 | PNG 地图 + XYZ 瓦片 |
| 部署 | pip install | Docker / conda |
| 适合 | cron 定时推送 | Web 可视化服务 |
| 中国支持 | ✅ 经纬度即可 | ✅ 可配置东亚区域 |

## Phase 3a: conda 部署可行性验证 ✅

### 测试环境
- 临时环境: `sg-test` (Python 3.12)
- 系统库来源: conda-forge
- Python 包来源: pip 清华源 (`mirrors.tuna.tsinghua.edu.cn`)

### 验证结果

| 依赖 | 安装方式 | 版本 | 状态 |
|------|---------|------|------|
| cartopy | conda-forge | 0.25.0 | ✅ |
| cfgrib | conda-forge | 0.9.15.1 | ✅ |
| eccodes | conda-forge | - | ✅ |
| netCDF4 | conda-forge | 1.7.4 | ✅ |
| scipy | pip 清华源 | 1.18.0 | ✅ |
| matplotlib | conda-forge | 3.10.9 | ✅ |
| xarray | conda-forge | 2026.7.0 | ✅ |
| ephem | pip 清华源 | 4.2.1 | ✅ |
| pandas | conda-forge | - | ✅ |
| PIL/pillow | conda-forge | - | ✅ |
| cdsapi | pip 清华源 | 0.7.7 | ✅ |
| fastapi | pip 清华源 | 0.140.0 | ✅ |
| uvicorn | pip 清华源 | 0.51.0 | ✅ |
| apscheduler | pip 清华源 | 3.11.3 | ✅ |
| jinja2 | pip 清华源 | 3.1.6 | ✅ |
| pyyaml | pip 清华源 | 6.0.3 | ✅ |
| tqdm | pip 清华源 | 4.69.1 | ✅ |
| python-dotenv | pip 清华源 | 1.2.2 | ✅ |

### 结论

✅ **conda-forge + pip 清华源方案完全可行**

- 所有重依赖（cartopy、cfgrib、netCDF4、xarray）都能正常 import
- 系统库（geos、proj、eccodes）通过 conda-forge 解决
- Python 包通过清华源快速安装
- 无需 Docker，纯 conda 环境即可运行

### CDS API Key 注册流程

需到哥白尼气候数据中心 (CDS) 注册：
- 网址: https://cds.climate.copernicus.eu/
- 注册后获取 API Key 格式: `UID:API_KEY`
- 用途: 下载 CAMS 气溶胶数据
- 费用: 免费，但需申请

### 安装命令总结

```bash
conda create -n sunset-glow python=3.12
conda activate sunset-glow

# 系统级依赖（conda-forge）
conda install -c conda-forge cartopy cfgrib eccodes netcdf4 xarray matplotlib scipy pandas pillow -y

# Python 包（清华源）
pip install -i https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple \
  apscheduler cdsapi fastapi uvicorn jinja2 pyyaml tqdm python-dotenv ephem
```