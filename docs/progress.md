# 进度日志 — 晚霞/朝霞预测

## 2026-07-26

- [09:33] 接收任务，开始调研晚霞/朝霞预测方案
- [09:34] GitHub API 搜索，找到 11 个中文相关仓库 + 17 个英文相关仓库
- [09:35] 深入阅读 README：sunset-prediction、chromasky-toolkit
- [09:36] 调研 SunsetWx API 文档
- [09:59] 确认工作目录 `/home/workspace/ws/sunset-glow`，创建规划文件
- [10:08] 用户要求：#1 #2 分别独立部署，安全红线确认
- [10:10] Phase 1 克隆两个项目成功
- [10:10] Phase 2 #2 sunset-prediction 跑通（零依赖，杭州/北京/杭州 sunrise 全部正常）
- [10:15] 用户要求用 conda 环境部署 #1（不用 Docker）
- [10:28] Phase 3a 可行性验证：cartopy/cfgrib/eccodes 全部 OK
- [10:48] 用户提供 CDS API Key
- [11:08] CDS 协议勾选后，GFS+CAMS 数据全部下载成功
- [11:45] 火烧云指数计算成功
- [12:14] 修复地图裁剪 bug（bbox_inches）+ 变量属性 bug（long_name 继承）
- [12:42] 完成 query.py 单城市文本查询脚本
- [12:53] 讨论融合方案：GFS + CAMS 直接原始源拉取，不经 Open-Meteo
- [12:55] 确定独立工程 glow_predict/，模块化架构
- [13:00] 确定加入 SQLite 数据持久化
- [13:14] 确定全部可配参数集中 config.yaml
- [13:16] 确定支持预报周期配置（latest/00z/06z/12z/18z）
- [13:20] 完整更新 plan，待确认后开始 Phase 4 开发

## 2026-07-27 (UTC 00:xx = 北京 08:xx)

### 规划调整
- [00:02] 确定最终形态：OpenClaw Skill（预测/回测/调参三大功能）
- [00:02] 报告定位：给 agent 读的数据卡片，代码做机械化工作，agent 做分析和最终结论
- [00:06] 报告格式确定：原始数据 + 处理后评分 + config 回填注释 + 参考分级
- [00:11] reporter 约束写入 plan：所有阈值/区间从 config.yaml 运行时读取，禁止硬编码
- [00:13] 报告去掉"未经校准"标注，超参来源和回测调参在 plan 目标段记录

### 开发完成 4g.10-4g.16
- [00:15] reporter.py 完成
- [00:15] glow_predict.py CLI 入口完成，全流程串联
- [00:15] 端到端跑通：GFS 下载+解析+评分+报告输出
- [00:15] 发现并修复气压单位 bug（GFS sp 输出 Pa，parser 未转 hPa，100632→1006）
- [00:22] 修复 CAMS fetcher：去掉 area 参数（CDS API 不接受 area+netcdf_zip）、改 format 为 netcdf_zip、加 ZIP 解压、加 type=forecast
- [00:28] 修复 CAMS parser：适配 forecast_period(timedelta) + forecast_reference_time 维度
- [00:30] test_parser.py 完成：13 tests（8 mock 单元测试 + 2 缓存集成测试 + 3 边界测试）
- [00:37] 全量 108 tests passed（95 原有 + 13 parser）

### 验证完成 4g.17-4g.18
- [00:45] 4g.17 对比验证：glow_predict 综合分 0.19 vs sunset-prediction 10%，方向一致（都是基本没戏）
  - 核心因子一致：高云 97-100%（满云）→ 两个系统都判低分
  - 差异来源：glow_predict 高云理想区间 0.3-0.7，1.00 直接品质分 0；#2 用 5 因子加权
- [00:45] 4g.18 数据库验证：weather_records 2条 + predictions 2条正常存取，accuracy 空表返回 0 样本

### Phase 5 实施
- [03:05] 5b.1 observations 表扩字段（7维度结构化观测）+ 自动迁移
- [03:05] 5b.2 db.py 新增 update_observation（渐进写入）+ get_accuracy_by_factor（偏差矩阵）
- [03:08] 5a.1 Skill 目录结构创建：SKILL.md + references/predict.md + observe.md + backtest.md
- [03:08] 5a.2 glow_predict 代码用 symlink 链入 skill 目录（维护单一副本）
- [03:09] DB 迁移验证通过，渐进写入验证通过

### 当前状态
- **Phase 5 主体完成**：Skill 骨架 + 三功能 reference + DB 扩展
- 待实际触发测试（重启 gateway 加载新 skill）

### Phase 4b: 天边云距离因子 ✅
- [13:15] Allen 要求：满云时天边云梯度恒为 0 无区分度，需移植 #1 方向搜索算法
- [13:16] 方案对齐：沿太阳方位角每 5km 采样搜索高云 <0.1 的点，返回距离
- [13:18] 4b.3 astronomy.py 新增 sun_azimuth()
- [13:18] 4b.4 quality_score.py 替换 boundary_score() → compute_boundary_distance()
- [13:19] 4b.2 parser.py 新增返回 hcc_2d (2D DataArray)
- [13:19] 4b.1 gfs_fetcher 不需改（download_padding=5° 已足够支持 200km 搜索）
- [13:20] 4b.5 config.yaml 新增 boundary 段（max_search_distance 200 / search_step 5 / optimal_distance 30）
- [13:20] 4b.6 权重调整：高云 30% + 中云 20% + 天边云 50%（从 40%/20%/40%）
- [13:21] 4b.7 reporter.py 更新："云边界梯度" → "天边云距离: Xkm (方位Y°) 有云缝"
- [13:21] 4b.8 测试完成：114 passed（含 5 个 TestBoundaryDistance 用例）
- [13:22] 实测验证：杭州晚霞预测输出 "天边云距离: >200km 四面满云，天边云分 0.00"
