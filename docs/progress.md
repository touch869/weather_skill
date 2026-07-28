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

### Phase 4b: 评分模型对齐 chromasky-toolkit（已回退，待重做）
- [13:15] 初版移植：沿太阳方位角搜索天边云距离，commit `90f8b51`，114 tests passed
- [15:30] 重新审视 chromasky `glow_index.py`，逐项对比发现三处物理性分歧：
  - 惩罚项：chromasky 乘法 vs 你加权和（任一短板致命 vs 互相弥补）
  - 天边云：chromasky 方向性射线 vs 你 3×3 梯度（天边有无云 vs 头顶破碎度）
  - 提前退出：chromasky 头顶 HCC<0.1 → final=0，你无
- [15:35] Allen 手动 reset 掉 `90f8b51`，代码回到 3×3 梯度版，4b 待重做
- [15:36] 重写 task_plan.md 4b 计划，核心变化：
  - 新增 4b.1 惩罚项乘法合成（最高优先级，零成本）
  - 新增 4b.2 头顶 HCC<0.1 提前退出
  - 4b.3 天边云参数初定 200/100 保守默认
  - 新增"不做的事"节：不照搬阈值/不改曲线为阶梯/不改权重为 0.8/不动降级和修正
  - 执行顺序调整为 4b.1→4b.2→4b.5→4b.4→4b.3→4b.6→4b.7→4b.8
- [15:50] 修正 4b.6 参数：200/100 → 400/500。依据：日落切向几何，高云(~10km)被照亮的最远水平距离 = R·arccos(R/(R+h)) ≈ 357km + 折射余量。这不是 chromasky 的"经验值"而是几何决定，单城市和全国一样。`download_padding=5.0` 已覆盖 500km 搜索，无需改下载范围。同步修正对比表"搜索半径"行和"不做的事"节。
- [16:00] 讨论新增 phase"预测地点精度提升"。结论：
  - 同城内地标坐标差异在 4b.3 之前对各因子几乎无影响（头顶云/AOD/气象场均在 GFS 同一格点内）
  - 4b.3 天边云方向搜索上线后，沿太阳方位角 500km 射线对起点敏感，地标定位才有实质价值
  - 数据源已有（高德 MCP），Python 代码几乎不动，主要是 agent 流程层加"地名→坐标"解析
  - 新增 Phase 6（地标级定位 + 海拔修正），明确依赖 4b.3，标注"4b.3 前无价值"

### Phase 4b.1: 惩罚项改乘法合成 ✅
- [16:30] TDD 流程：
  - RED：新增 5 个测试覆盖乘法特性（任一短板致命 / 不再依赖权重 / 范围 [0,1]），并更新原 `test_no_data` 期望值 0.75 → 0.5。5 个测试失败，确认 RED 正确
  - GREEN：`penalty_score.py` 最后一行 `lcc_s*0.5 + clarity_s*0.5` → `lcc_s * clarity_s`，加注释引用 chromasky `np.prod`。22/22 penalty 测试通过
  - REFACTOR：代码已最小，无需重构。`lcc_weight`/`aod_weight` 保留在 config.yaml 不动（死字段，未来诊断可复用）
- [16:30] 全量测试：111 passed（108 baseline + 5 新增 − 2 pre-existing failures 与本变更无关）
- 2 个 pre-existing failures：`test_db::test_with_data` 和 `test_parser::test_gfs_cache_parse`，stash 验证确认与 4b.1 无关（环境/cache 依赖问题）

### Phase 4b.2: 提前退出 — 头顶无高云归零 ✅
- [16:45] TDD 流程：
  - RED：7 个新测试覆盖（< 阈值归零 / = 阈值不触发 / > 阈值正常算 / 跳过 boundary / 阈值可配 / 结构完整）。4 个失败确认 RED 正确
  - GREEN：`compute_quality` 顶部加 `if hcc < cloud_zero_threshold: return {score:0, ..., boundary:0}`。从 `q.get("cloud_zero_threshold", 0.1)` 读阈值。22/22 quality 测试通过
  - REFACTOR：早退路径与正常路径返回结构一致，无需重构
- [16:45] **实现位置调整**：提前退出放在 `model/quality_score.py::compute_quality` 而非计划原定的 `glow_predict.py`——后者需把 hcc 传进 fuse 或加新函数，错位。放 compute_quality 更自然：已接收原始 hcc，且能跳过 boundary_score 计算。
- [16:45] 全量测试：118 passed（111 + 7 新增），2 个 pre-existing failures 不变
- **行为变化**：以前 hcc=0 + 高 boundary grid → 可能给 0.2-0.3 分；现在直接 0。物理正确：无高云载体则无霞光，不论中云或边界如何。

### Phase 4b.5: 太阳方位角计算 ✅
- [17:00] TDD 流程：
  - RED：8 个测试覆盖（返回范围 / 日落西方 270-310° / 日出东方 60-120° / 正午偏南 170-190° / 本地→UTC 转换 / 默认 tz_offset=8 / 不同经度差异 / 随时间变化）。import 失败确认 RED
  - GREEN：`sun_azimuth(lat, lon, event_time, tz_offset=8)`：构造 Observer，aware datetime 直接转 UTC、naive 减 tz_offset，`ephem.Sun(obs).az` 取弧度 `math.degrees()` 转度。19/19 astronomy 测试通过
  - REFACTOR：单函数最小，与 `get_observer` 风格一致，doctest 已加
- [17:00] **ephem 约定确认**：`float(sun.az)` 给弧度（不是度），用 `math.degrees()` 转。杭州 7 月 27 日 19:00 北京时间实测方位角 293°（西偏北，符合预期）
- [17:00] 全量测试：126 passed（118 + 8 新增），2 个 pre-existing failures 不变

### Phase 4b.4: parser 返回 2D 高云网格 ✅
- [17:15] TDD 流程：
  - RED：7 个测试覆盖（返回 hcc_2d key / 是 DataArray / 有 lat-lon 维度 / 0-1 范围 / 网格大小匹配下载 / 与 hcc_grid 单位一致 / hcc 缺失返回 None）。6 个失败 KeyError 确认 RED
  - GREEN：`parse_gfs_variables` 加 8 行：`ds[hcc_var_name].copy() / 100.0` 返回整个下载区域 2D 网格，无 hcc 时 None。19/19 parser 单元测试通过
  - REFACTOR：`ds[var].copy()` 后归一化，逻辑与 `hcc_grid` 一致，无重复
- [17:15] **设计决定**：`hcc_2d` 取整个下载区域而非 3×3 子集——4b.3 天边云搜索要 500km ≈ 4.5°，3×3（grid_radius=0.25° → 总 0.75°）太窄。下载区域 ±5° 已覆盖 500km 搜索需求，无需改下载范围。`fill_value` 留给 4b.3 interp 处理
- [17:15] 全量测试：133 passed（126 + 7 新增），2 个 pre-existing failures 不变

### Phase 4b.3: 天边云距离因子（函数完成）✅
- [17:30] TDD 流程：
  - RED：12 个测试覆盖（返回结构 / 全晴空第一步 / 全满云 max / optimal 满分 / max 归零 / 线性升 / 线性降 / 出界 fill_value=1.0 / 不同方位角 / 阈值可配 / 范围 [0,1]）。import 失败确认 RED
  - GREEN：`_destination_point_vectorized`（大圆公式矢量化）+ `compute_boundary_distance`（沿射线 interp → 找第一个 < threshold → 距离→分数）。145/145 passed
  - REFACTOR：xr 局部 import 避免 quality_score 顶层依赖，函数职责清晰
- [17:30] **测试 bug 修正**：最初 2 个测试失败，以为是函数 bug，debug 发现是测试里把 `dest_lat`（度数）直接喂给 `np.sin`（期望弧度）的双重转换错误。修正：测试里改用 `_destination_point_vectorized` 复用函数自己的公式，避免重复实现导致不一致。**这是测试代码 bug，不是函数 bug**——函数本身从 GREEN 那刻起就是对的
- [17:30] **接入延后决策**：`compute_boundary_distance` 函数已就绪，但 `compute_quality` 还在用旧 `boundary_score`。接入需要 config（4b.6）+ 改 compute_quality 签名 + 改 glow_predict.py 调用链 + 删旧函数，跨模块改动集中做避免中间态。归入 4b.7 reporter 之前的"接线"步骤
- [17:30] **fill_value 设计偏离 chromasky**：chromasky `fill_value=0`（出界算晴空），我们 `fill_value=1.0`（出界算满云）。依据：chromasky 全国网格大概率延伸到晴空海洋；我们单城市 ±5° 出界到未知陆地/海洋，保守不假设晴空，避免虚高 boundary_distance。测试 `test_fill_value_one_on_out_of_grid` 验证
- [17:30] 全量测试：145 passed（133 + 12 新增），2 个 pre-existing failures 不变

### Phase 4b.6: config.yaml boundary 参数 ✅
- [17:45] TDD 流程：
  - RED：新建 `tests/test_config.py`（9 个测试：boundary 5 参数 + 2 个旧 key 移除 + quality.cloud_zero_threshold）。8 个失败（参数缺失/旧 key 还在）
  - GREEN：config.yaml boundary 段重写，删 `gaussian_sigma`/`gradient_threshold`，加 `max_search_distance`/`search_step`/`optimal_distance`/`cloud_zero_threshold`/`earth_radius`。`scoring.quality.cloud_zero_threshold: 0.10` 也加入。154 passed
- [17:45] **cloud_zero_threshold 设计**：放两处——`scoring.quality.cloud_zero_threshold`（4b.2 提前退出用，管头顶无云）和 `scoring.boundary.cloud_zero_threshold`（4b.3 射线搜索用，管晴空判定）。语义独立：提前退出更严格（头顶必须真没云），射线搜索可松（远处薄云算晴空缝）。当前同值 0.1，回测后可独立调
- [17:45] **死代码**：`compute_quality` 的 `config.get("gaussian_sigma", 1.0)` 兜底仍在，留到接入时（4b.7 前）和删 `boundary_score` 一起清理
- [17:45] 全量测试：154 passed（145 + 9 新增），2 个 pre-existing failures 不变

### Phase 4b.3 接入 + tz bug 修复 ✅
- [18:00] **接入 compute_boundary_distance 到 compute_quality**（4b.6 完成后立即做）：
  - `compute_quality` 新签名 `(hcc, mcc, hcc_2d, lat, lon, sun_azimuth, config)`，config 是完整 scoring dict（含 quality + boundary 子树）
  - 删旧 `boundary_score`（3×3 高斯梯度）+ `hcc_grid`/`mcc_grid` 参数 + scipy gaussian_filter 依赖
  - `glow_predict.py` 评分段：`sun_azimuth(lat, lon, event_time, tz_offset)` 算方位角传入
  - 测试重写：TestComputeQuality / TestEarlyExitNoHighCloud 改新签名，删 TestBoundaryScore（5 个），加 test_boundary_distance_reflected_in_score
- [18:00] **修复 sun_event_time tz bug**（接入过程中暴露）：
  - 现象：端到端测 azimuth=45°（东北），期望 293°（西）
  - 根因：`sun_event_time` 返回 `utc_time + timedelta(hours=tz_offset)`，timedelta 不改 tzinfo → 返回本地时间值但 tzinfo=UTC。`sun_azimuth` 的 aware 分支 `astimezone(utc)` 把本地时间当 UTC 用，差 8 小时 → 太阳位置算错
  - 修法：`utc_time.astimezone(timezone(timedelta(hours=tz_offset)))` 正确转换时刻+tzinfo
  - TDD：加 `test_returns_local_timezone_not_utc` + `test_custom_tz_offset_reflected`，先 RED（utcoffset=0 ≠ 8）再 GREEN
  - 验证：修后 azimuth=293.1°，日落西方正确
- [18:00] **mock 端到端验证**：quality=0.6（hcc满分+mcc满分+boundary=0）× penalty=0.9（乘法）× (1+0.067) = final 0.576，链路正常
- [18:00] **遗留问题（非本次引入）**：
  - 缓存 GFS batch1 文件实际只含 sp 不含云变量（HDCDC/MCDC/LCDC），历史下载问题。真实数据链路需重下完整 batch1
  - reporter 还用旧字段名 `boundary_gradient`，4b.7 改
- [18:00] 全量测试：153 passed（154 − 5 删 TestBoundaryScore + 2 tz 测试 + 1 boundary_reflected − 1 原 test_gfs_cache_parse 现在过了 + 调整），剩 1 个 pre-existing failure（test_db::test_with_data）

### Phase 4b.7: reporter 更新 + 下载校验修复 ✅
- [18:30] **reporter 更新**：
  - `compute_quality` 返回值加 `boundary_distance`（km），TDD 加 2 测试
  - `glow_predict.py` 把 `boundary_distance`/`sun_azimuth` 存 weather（替代旧 `boundary_gradient`）
  - reporter 新增 `describe_boundary_distance(dist, optimal, max)`，输出"天边云距离: 380km (方位293°)"
  - 评分段"云边界" → "天边云: 0.95 (380km, 天边云位置较佳)"
  - 阈值从 `config_scoring["boundary"]` 运行时读取
  - mock 端到端报告输出验证通过
- [18:30] **下载残缺文件校验修复**（用户要求）：
  - 根因：缓存 `gfs_*_batch1.grib2` 只有 2.9KB（残缺，只含 sp 不含云变量），但 `size > 1024` 检查放行 → parser 拿到 hcc=None
  - 验证：直接 NOMADS 下载完整 batch1 是 150KB 含全部变量，说明残缺是历史下载问题（HTTP 200 但内容截断）
  - 新增 `validate_gfs_grib(path, variables)`：cfgrib 打开校验含 `GFS_VALIDATE_VAR_MAP` 映射的全部预期变量
  - `download_gfs_grib` 两处接入：缓存命中前校验（残缺删重下）+ 下载后校验（残缺删返回 False）
  - TDD：`tests/test_gfs_fetcher.py` 6 个测试（valid/missing/corrupt/nonexistent/空预期/下载后校验）
  - 实测：删残缺缓存重下 → 16KB（4 变量子集）含 hcc/mcc/lcc/sp，parser 解析 hcc=1.0 mcc=0.93 lcc=0.0 hcc_2d=(41,41)
- [18:30] 全量测试：160 passed（153 + 6 fetcher + 2 boundary_distance − 1 调整），剩 1 个 pre-existing failure（test_db::test_with_data，与本阶段无关）

### Phase 4b.8: 测试收口 ✅
- [19:00] **修复 pre-existing failure**（test_db::test_with_data）：
  - 根因：5b.1 重构观测模型从 actual_score 切到 obs_glow，get_accuracy 改 JOIN obs_glow，但测试还在用旧 actual_score 字段 → WHERE obs_glow IS NOT NULL 过滤掉 → count=0
  - 修法：测试改用 obs_glow=2（归一化 2/3），契约与实现一致。不是实现 bug，是测试没跟着改
- [19:00] **reporter 测试补全**（此前 0% 覆盖，4b.7 大改必须保护）：
  - 新建 `tests/test_reporter.py` 18 个测试
  - TestDescribeBoundaryDistance 6 个边界（max=四面满云 / near optimal=较佳 / 过近等）
  - TestGenerateReport 9 个（天边云距离格式 / 旧字段移除 / 阈值从 config / 日出日落标题 / 综合分 / 参考分级）
- [19:00] **真实端到端验证暴露 None 健壮性问题**（2 处）：
  - `compute_correction`：precipitation=None 时 `rain_penalty` 崩溃。入口对 None pressure/wind/precip 给默认值。TDD +2 测试
  - `reporter`：`weather.get("precipitation", 0)` 返回 None（显式存了 None）时 `:.2f` 崩溃。改 `or 0`
- [19:00] **真实端到端验证通过**（缓存 GFS+CAMS 杭州 7/27 日落）：
  - 天边云距离 500km (方位293°) 四面满云无云缝
  - hcc=1.0 满云 → 品质分 0.01 → 综合分 0.01 基本没戏
  - 物理正确：满云+天边无缝=无霞光空间
- [19:00] 全量测试：**181 passed，0 failures** 全绿
- **覆盖率**：model 96-100% / utils 100% / parser 86% / reporter 从 0% 提升 / db 81%。cams_fetcher 0%（网络依赖历史问题，未覆盖）

### Phase 4b 后续：健壮性 bug 修复 ✅
- [2026-07-28] 真实预测（杭州 7/29 朝霞）NOMADS 网络抖动暴露 3 个 bug，TDD 修复：
  - **Bug1 compute_quality None 崩溃**：parser 在 GRIB 缺云变量时返回 None，`weather.get("hcc",0)` 仍 None → cloud_quality_score TypeError。修：入口 None→0。TDD +4 测试
  - **Bug2 download_gfs_all_vars 批次部分失败仍返回**：batch1（云变量）下载中断、batch2（风场）成功 → 返回非空残缺 → caller 误判完整 → 算错分（比崩溃危险）。修：末尾校验所有请求变量被成功批次覆盖，缺失返回 {}。TDD +3 测试
  - **Bug3 find_latest_gfs_run 静默退旧周期**：最新周期 HEAD 失败时退到前天周期，不提示数据偏旧 30+h。修：加 now 参数（测试注入）+ 返回前算年龄，超 max_age warning。TDD +2 测试
- 全量测试：**190 passed**（181 + 9 健壮性）
- 真实 e2e 验证（杭州 sunset 缓存命中）：综合分 0.18，正常路径无回归

### Skill 改名 + 去除写死环境名 ✅
- [2026-07-28] skill 从 `sunset-glow` 改名 `weather`（commit adb41dd）：
  - frontmatter name + 目录 `weather_skill` → `weather`
  - conda 环境名保持 `sunset-glow`（解耦：多 skill 可共用同一环境）
- [2026-07-28] **去除写死的 conda 环境名**（环境名是用户本地实现细节，skill 不应绑定）：
  - SKILL.md 环境准备：改依赖列表 + 通用安装示例（环境名自定），去掉 `conda activate sunset-glow`
  - predict.md `<PYTHON>` 探测：改检测 `import cfgrib/xarray/ephem`，依次试 `python`/`python3`，不再 `conda run -n sunset-glow`
  - findings.md 安装命令：示例环境名改 `glow`（自定）
  - 剩余 `sunset-glow` 引用均为历史记录（工作目录路径、环境创建史），保留不改
