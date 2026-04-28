# 数据中台四层模型 — 表字段与含义

> 本文档整理 ODS / DW / TDM / ADS 四层所有表的字段定义、业务含义及示例数据。
> 数据源：哈尔滨出租车 GPS 轨迹（2015-01-03 ~ 2015-01-07）

---

## 一、ODS 层 — 原始数据层

> 从 `public.trips` 直接迁移，保持原始格式（TEXT 类型），不做清洗转换。
> 数据来源于哈尔滨出租车 GPS 轨迹，经 Julia 管道（`mapmatch.jl`）完成地图匹配后以 JLD2 格式存储，再导入 PostgreSQL。

### 1.1 ods.trips_raw（1,199,531 行）

#### 字段定义

| 字段 | 类型 | 含义 | 示例 |
|------|------|------|------|
| `id` | BIGSERIAL (PK) | 自增主键 | `1` |
| `file_name` | TEXT | 来源文件名 | `trips_150103.jld2` |
| `lon` | TEXT | GPS 经度数组（Julia 格式） | `Float64[126.6234, 126.6241, 126.6250]` |
| `lat` | TEXT | GPS 纬度数组（Julia 格式） | `Float64[45.7501, 45.7512, 45.7523]` |
| `tms` | TEXT | GPS 时间戳数组（Unix 秒，Julia 格式） | `Float64[1.420248e9, 1.42024806e9, 1.42024812e9]` |
| `devid` | TEXT | 设备（车辆）ID | `20345` |
| `roads` | TEXT | 每个轨迹点匹配到的道路 ID 数组 | `Int64[1205, 1205, 1206]` |
| `time` | TEXT | 每个轨迹点的匹配时间戳数组 | `Float64[1.420248e9, 1.42024806e9, 1.42024812e9]` |
| `frac` | TEXT | 每个轨迹点在道路段上的匹配位置分数数组 | `Float64[0.34, 0.72, 0.15]` |
| `route` | TEXT | 去重后的完整路线道路 ID 序列 | `Int64[1205, 1206, 1207]` |
| `route_heading` | TEXT | 路线中每条道路的行驶方向数组 | `Any["forward", "forward", "backward"]` |
| `route_geom` | TEXT | 路线中每条道路的几何形状（LINESTRING） | `Any["LINESTRING(126.62 45.75, 126.63 45.76)"]` |
| `etl_time` | TIMESTAMP | ETL 加载时间 | `2025-04-27 10:30:00` |
| `data_date` | DATE | 数据所属日期（从文件名解析） | `2015-01-03` |

**索引**：`devid`, `data_date`, `file_name`

#### 数组字段详解

##### lon / lat / tms — GPS 轨迹坐标与时间戳

这三个数组是出租车 GPS 设备按固定间隔（通常约 60 秒）采集的原始观测数据，三个数组**长度始终相同**，一一对应：

```
lon[i], lat[i], tms[i]  →  第 i 个 GPS 采样点的经度、纬度、时间
```

- **lon**：经度值（如 `126.6234`），表示 GPS 采样点的地理经度
- **lat**：纬度值（如 `45.7501`），表示 GPS 采样点的地理纬度
- **tms**：Unix 时间戳（秒），如 `1.420248e9` = `2015-01-03 07:15:30`

**数组长度含义**：即该行程包含的 GPS 采样点个数。例如长度为 27 表示这条行程有 27 个 GPS 观测点。

**来源**：从 HDF5 文件中读取，每个行程的原始 GPS 数据存放在 `/trip/{i}/lon`、`/trip/{i}/lat`、`/trip/{i}/tms` 路径下。

##### roads / time / frac — 地图匹配结果（逐点级别）

这三个数组由 **Barefoot 地图匹配服务器**（基于 HMM 隐马尔可夫模型）对 GPS 轨迹进行路网匹配后产出，三个数组**长度相同**，与 lon/lat/tms 一一对应：

```
roads[i], time[i], frac[i]  →  第 i 个 GPS 点匹配到的道路、匹配时间、道路段上的位置
```

- **roads**：每个 GPS 点匹配到的道路段 ID。如 `Int64[1205, 1205, 1206]` 表示前两个点匹配到 1205 号道路，第三个点匹配到 1206 号道路。**相邻多个 GPS 点可能匹配到同一条道路**，因此数组中会出现连续重复的值
- **time**：每个 GPS 点的匹配时间戳（与 tms 基本一致，由地图匹配器返回）
- **frac**：每个 GPS 点在匹配道路段上的**相对位置**，取值 0~1。0 表示道路段起点，1 表示终点，0.5 表示中间位置。例如 `0.34` 表示该点位于 1205 号道路 34% 的位置处

**数组长度含义**：与 GPS 轨迹点数相同，每个 GPS 点都对应一个匹配结果。

> **注意**：在提交给地图匹配器之前，会先调用 `removeredundantpoints()` 去除间隔小于 10 秒的冗余采样点（`Trip.jl:142`），因此匹配的输入点数可能少于原始 GPS 点数，但 `trip2detailtrips` 返回的 roads/time/frac 长度与匹配输入一致。

##### route / route_heading — 完整路线（去重后）

这两个数组描述行程经过的**完整路线**，是对 roads 的去重与整理：

- **route**：行程经过的所有道路段 ID 序列，**已去重相邻重复**。通过 Julia 的 `rle()`（游程编码）实现：先将地图匹配返回的每条道路内部的路线子序列（`result[i]["route"]["roads"]`）拼接，再对整个序列做游程去重
  - 例如：roads = `[1205, 1205, 1206, 1206, 1207]` → route = `[1205, 1206, 1207]`
  - **长度含义**：该行程经过的不重复道路段数，通常远小于 roads 的长度

- **route_heading**：route 中每条道路的行驶方向，与 route **长度相同**，一一对应
  - `forward`：沿道路正向行驶
  - `backward`：沿道路反向行驶

**route 与 roads 的区别**：
| | roads | route |
|---|---|---|
| 长度 | = GPS 轨迹点数（可能上百） | = 不重复道路段数（通常几个到几十个） |
| 含义 | 每个 GPS 点落在哪条路上 | 行程依次经过了哪些道路 |
| 是否去重 | 不去重，相邻点可重复 | 去除相邻重复 |

##### route_geom — 路线几何形状

路线中每条道路的 LINESTRING 几何描述，描述了匹配路线在地图上的实际空间形状：

- 格式：`LINESTRING(lon1 lat1, lon2 lat2, ...)`，即由一系列坐标点组成的折线
- 由地图匹配服务器返回，每个匹配结果中的 `route_geom` 字段
- 过滤掉了空字符串（`route_geom[route_geom .!= ""]`），因此**长度通常小于 route**
- **长度含义**：有几何信息的道路段数（部分道路段可能没有几何数据）

##### 数组长度关系总结

以一条包含 50 个 GPS 点、经过 8 条道路的行程为例：

```
lon, lat, tms        → 长度 50  （GPS 原始采样点）
roads, time, frac    → 长度 50  （逐点匹配结果，与 GPS 点一一对应）
route, route_heading → 长度 8   （去重后的道路序列）
route_geom           → 长度 6~8 （有几何数据的道路段，可能少于 route）
```

**为什么 roads 与 route 长度不同？**
- `roads` 是"每个 GPS 点匹配到哪条路"，点有多少个就有多少个元素，相邻 GPS 点在同一道路上会出现重复
- `route` 是"整条行程依次经过了哪些不同的道路"，经过 `rle()` 去除相邻重复，只保留道路切换序列

#### data_date 计算方式

`data_date` 不是从轨迹数据中提取的，而是从**来源文件名**推导：

```python
CASE
    WHEN file_name = 'trips_150103.jld2' THEN '2015-01-03'::DATE
    WHEN file_name = 'trips_150104.jld2' THEN '2015-01-04'::DATE
    WHEN file_name = 'trips_150105.jld2' THEN '2015-01-05'::DATE
    WHEN file_name = 'trips_150106.jld2' THEN '2015-01-06'::DATE
    WHEN file_name = 'trips_150107.jld2' THEN '2015-01-07'::DATE
    ELSE NULL
END
```

**规则**：文件名格式为 `trips_YYMMDD.jld2`，取其中 `YYMMDD` 部分转为日期。例如 `trips_150103.jld2` → `20`15`-01-03`。

**为什么不直接用 tms 推导日期？**
- 同一天的轨迹数据可能跨越午夜（如 23:50~00:10），直接取首点时间可能归属前一天
- 文件名代表数据采集日，是更可靠的日期标识
- 这套映射逻辑是硬编码的（只覆盖了 5 天的数据），如有新日期的文件需扩展 CASE 分支

---

## 二、DW 层 — 数据仓库层（DWD 明细层）

> 对 ODS 原始数据进行解析、清洗、类型转换和质量校验，产出规范化的明细数据。

### 2.1 dw.trip_detail — 行程明细表（1,199,531 行）

| 字段 | 类型 | 含义 | 示例 |
|------|------|------|------|
| `trip_id` | BIGSERIAL (PK) | 行程唯一 ID | `1` |
| `ods_id` | BIGINT | 关联 ODS 原始记录 ID | `1` |
| `devid` | BIGINT | 设备（车辆）ID | `20345` |
| `data_date` | DATE | 数据日期 | `2015-01-03` |
| `trip_start_time` | TIMESTAMP | 行程开始时间 | `2015-01-03 07:15:30` |
| `trip_end_time` | TIMESTAMP | 行程结束时间 | `2015-01-03 07:42:18` |
| `trip_duration` | INT | 行程时长（秒） | `1608` |
| `trip_distance` | DECIMAL(10,2) | 行程距离（米） | `8350.25` |
| `point_count` | INT | 轨迹点数量 | `27` |
| `start_lon` | DECIMAL(10,6) | 起点经度 | `126.623400` |
| `start_lat` | DECIMAL(10,6) | 起点纬度 | `45.750100` |
| `end_lon` | DECIMAL(10,6) | 终点经度 | `126.689200` |
| `end_lat` | DECIMAL(10,6) | 终点纬度 | `45.772300` |
| `road_count` | INT | 经过的道路段数 | `5` |
| `road_ids` | INTEGER[] | 经过的道路 ID 数组 | `{1205,1206,1207,1208,1209}` |
| `is_valid` | BOOLEAN | 行程是否有效（通过质量校验） | `TRUE` |
| `quality_score` | DECIMAL(3,2) | 数据质量评分（0~1，基于轨迹点密度） | `0.85` |
| `etl_time` | TIMESTAMP | ETL 加载时间 | `2025-04-27 10:35:00` |

#### trip_start_time / trip_end_time 计算逻辑

从 ODS 层的 `tms` 数组（GPS 时间戳数组，Unix 秒）解析得出：

```python
# dwd_loader.py:97-98
start_time = datetime.fromtimestamp(tms[0])    # 第一个 GPS 点的时间 → 行程开始时间
end_time   = datetime.fromtimestamp(tms[-1])   # 最后一个 GPS 点的时间 → 行程结束时间
```

- `trip_start_time` = 将 `tms` 数组的**第一个元素**从 Unix 时间戳转为 TIMESTAMP
- `trip_end_time` = 将 `tms` 数组的**最后一个元素**从 Unix 时间戳转为 TIMESTAMP
- `trip_duration` = `tms[-1] - tms[0]`（首尾时间戳之差，单位秒）

**示例**：tms = `[1.420248e9, 1.42024806e9, ..., 1.420249608e9]`
- tms[0] = 1420248000 → `2015-01-03 07:15:30` → `trip_start_time`
- tms[-1] = 1420249608 → `2015-01-03 07:42:18` → `trip_end_time`
- trip_duration = 1420249608 - 1420248000 = 1608 秒

**注意**：这里取的是原始 GPS 时间戳的首尾，而非地图匹配后的时间。如果首尾 GPS 点存在定位漂移，时间可能不够精确。

#### trip_distance 计算逻辑

对 GPS 轨迹的相邻采样点**逐段累加欧式距离**（近似平面距离），单位为米：

```python
# dwd_loader.py:32-36
def calculate_distance(lon1, lat1, lon2, lat2):
    dx = (lon2 - lon1) * 78000    # 经度差转米：1°经度 ≈ 78km（哈尔滨纬度约45.7°）
    dy = (lat2 - lat1) * 111000   # 纬度差转米：1°纬度 ≈ 111km（地球表面恒定）
    return sqrt(dx**2 + dy**2)

# dwd_loader.py:39-44
def calculate_trip_distance(lons, lats):
    total = 0.0
    for i in range(1, len(lons)):
        total += calculate_distance(lons[i-1], lats[i-1], lons[i], lats[i])
    return total
```

**逐步拆解**：

1. 遍历每对相邻 GPS 点 `(lon[i-1], lat[i-1])` → `(lon[i], lat[i])`
2. 经度方向距离：`dx = (lon[i] - lon[i-1]) × 78000` 米
3. 纬度方向距离：`dy = (lat[i] - lat[i-1]) × 111000` 米
4. 两点间直线距离：`segment = sqrt(dx² + dy²)` 米
5. 累加所有线段：`trip_distance = Σ segment`

**近似说明**：
- `78000` 是哈尔滨纬度（约 45.7°N）下 1° 经度对应的米数，计算公式为 `111000 × cos(45.7°) ≈ 77500`，这里取整为 78000
- `111000` 是地球表面 1° 纬度对应的米数（恒定值）
- 这是**直线距离**而非沿道路的真实行驶距离，实际行驶距离通常更长。如需真实路网距离，应使用地图匹配后的道路几何（route_geom）计算

#### quality_score 计算逻辑

基于**轨迹点密度**评估数据质量，取值 0~1，越高表示 GPS 采样越密集、数据越可靠：

```python
# dwd_loader.py:49-70
def is_valid_trip(duration, distance, point_count):
    # ... 校验通过后 ...
    quality_score = 1.0
    expected_points = duration / 60          # 期望点数：每分钟1个点
    if point_count > 0 and expected_points > 0:
        density_score = min(point_count / expected_points, 1.0)  # 密度分：实际/期望，上限1
        quality_score = 0.5 + 0.5 * density_score                # 最终评分
    return is_valid, round(quality_score, 2)
```

**逐步拆解**：

1. **期望点数** = `trip_duration / 60`：假设理想采样频率为每 60 秒一个点，行程持续 N 分钟就应有 N 个点
2. **密度分** = `min(point_count / 期望点数, 1.0)`：实际点数与期望点数的比值，上限为 1.0（超过期望不额外加分）
3. **最终评分** = `0.5 + 0.5 × 密度分`：基础分 0.5 + 密度贡献分（0~0.5）

**评分范围**：
| 密度分 | 含义 | quality_score |
|--------|------|---------------|
| 1.0 | 采样密度达到或超过期望 | `0.5 + 0.5 × 1.0 = 1.00` |
| 0.5 | 采样密度为期望的一半 | `0.5 + 0.5 × 0.5 = 0.75` |
| 0.0 | 无采样点（不会出现，已被校验过滤） | `0.5 + 0.5 × 0.0 = 0.50` |

**示例**：一条行程 duration = 1608s（约 26.8 分钟），有 27 个 GPS 点
- 期望点数 = 1608 / 60 = 26.8
- 密度分 = min(27 / 26.8, 1.0) = 1.0
- quality_score = 0.5 + 0.5 × 1.0 = **1.00**

**设计意图**：基础分 0.5 保证所有有效行程不会得分太低；密度分只贡献 0~0.5 的增量，避免短行程因点数少而得分过低。

**质量校验规则**（`is_valid` 判定，校验不通过则 `is_valid = FALSE, quality_score = 0.0`）：
- 时长 < 60s 或 > 7200s → 无效
- 轨迹点 < 2 → 无效
- 距离 ≤ 0 或 > 100km → 无效
- 平均速度 > 35 m/s → 无效

**索引**：`ods_id`, `devid`, `data_date`, `trip_start_time`

### 2.2 dw.trip_point — 轨迹点明细表（44,930,449 行）

| 字段 | 类型 | 含义 | 示例 |
|------|------|------|------|
| `point_id` | BIGSERIAL (PK) | 轨迹点唯一 ID | `1` |
| `trip_id` | BIGINT | 关联行程 ID | `1` |
| `seq_no` | INT | 行程内序号（从 1 开始） | `1` |
| `lon` | DECIMAL(10,6) | 经度 | `126.623400` |
| `lat` | DECIMAL(10,6) | 纬度 | `45.750100` |
| `geom` | GEOMETRY(Point, 4326) | PostGIS 空间点 | `0101000020E6...` |
| `record_time` | TIMESTAMP | 记录时间 | `2015-01-03 07:15:30` |
| `road_id` | INT | 匹配的道路 ID | `1205` |
| `frac` | DECIMAL(8,5) | 道路段匹配分数 | `0.34000` |
| `heading` | VARCHAR(20) | 行驶方向 | `forward` |
| `etl_time` | TIMESTAMP | ETL 加载时间 | `2025-04-27 10:36:00` |

**索引**：`trip_id`, `road_id`, GIST(`geom`)

### 2.3 dw.road_flow_hourly — 道路小时流量表（1,324,087 行）

| 字段 | 类型 | 含义 | 示例 |
|------|------|------|------|
| `flow_id` | BIGSERIAL (PK) | 流量记录 ID | `1` |
| `road_id` | INT | 道路 ID | `1205` |
| `data_date` | DATE | 数据日期 | `2015-01-03` |
| `hour_no` | INT | 小时（0~23） | `7` |
| `trip_count` | INT | 行程数 | `42` |
| `vehicle_count` | INT | 车辆数 | `28` |
| `avg_speed` | DECIMAL(6,2) | 平均速度（m/s） | `8.35` |
| `avg_duration` | DECIMAL(10,2) | 平均行程时长（秒） | `1520.50` |
| `total_distance` | DECIMAL(14,2) | 总行驶距离（米） | `350700.00` |
| `etl_time` | TIMESTAMP | ETL 加载时间 | `2025-04-27 10:40:00` |

**唯一约束**：`(road_id, data_date, hour_no)`

### 2.4 dw.vehicle_daily — 车辆日汇总表（55,262 行）

| 字段 | 类型 | 含义 | 示例 |
|------|------|------|------|
| `record_id` | BIGSERIAL (PK) | 记录 ID | `1` |
| `devid` | BIGINT | 设备（车辆）ID | `20345` |
| `data_date` | DATE | 数据日期 | `2015-01-03` |
| `trip_count` | INT | 当日行程数 | `18` |
| `total_distance` | DECIMAL(12,2) | 当日总行驶距离（米） | `152300.50` |
| `total_duration` | INT | 当日总行驶时长（秒） | `28800` |
| `active_hours` | DECIMAL(6,2) | 活跃小时数（有行程的不重复小时数） | `8.00` |
| `morning_peak_trips` | INT | 早高峰行程数（7~8点） | `3` |
| `evening_peak_trips` | INT | 晚高峰行程数（17~18点） | `4` |
| `night_trips` | INT | 夜间行程数（22点~次日6点） | `1` |
| `etl_time` | TIMESTAMP | ETL 加载时间 | `2025-04-27 10:42:00` |

**唯一约束**：`(devid, data_date)`

---

## 三、TDM 层 — 标签数据模型层

> 在 DW 明细基础上进行维度建模、标签化、聚合，产出宽表和标签表。

### 3.1 tdm.vehicle_profile — 车辆画像表（12,472 行）

| 字段 | 类型 | 含义 | 示例 |
|------|------|------|------|
| `profile_id` | BIGSERIAL (PK) | 画像 ID | `1` |
| `devid` | BIGINT (UNIQUE) | 设备（车辆）ID | `20345` |
| `data_date` | DATE | 统计截止日期 | `2015-01-07` |
| `total_trips` | INT | 总行程数 | `72` |
| `total_distance` | DECIMAL(14,2) | 总行驶距离（米） | `625800.30` |
| `total_duration` | INT | 总行驶时长（秒） | `115200` |
| `avg_trip_distance` | DECIMAL(10,2) | 平均行程距离（米） | `8691.67` |
| `avg_trip_duration` | INT | 平均行程时长（秒） | `1600` |
| `active_days` | INT | 活跃天数 | `4` |
| `morning_peak_ratio` | DECIMAL(4,3) | 早高峰行程占比 | `0.167` |
| `evening_peak_ratio` | DECIMAL(4,3) | 晚高峰行程占比 | `0.222` |
| `night_ratio` | DECIMAL(4,3) | 夜间行程占比 | `0.056` |
| `main_grid_id` | INT | 主要活动网格 ID | `1203` |
| `hotspot_count` | INT | 经过的热点网格数 | `5` |
| `coverage_grids` | INT | 覆盖网格总数 | `23` |
| `service_score` | DECIMAL(3,2) | 服务评分（0~1，基于活跃天数 + 行程量） | `0.82` |
| `activity_level` | VARCHAR(20) | 活跃等级（`low`/`medium`/`high`） | `high` |
| `reliability_score` | DECIMAL(3,2) | 可靠性评分（0~1，基于活跃天数 + 均距 + 均时） | `0.76` |
| `etl_time` | TIMESTAMP | ETL 加载时间 | `2025-04-27 10:50:00` |

**活跃等级规则**：≥50次 → `high`，≥20次 → `medium`，否则 → `low`

### 3.2 tdm.trip_label — 行程标签表（1,180,638 行）

| 字段 | 类型 | 含义 | 取值 / 示例 |
|------|------|------|------|
| `label_id` | BIGSERIAL (PK) | 标签 ID | `1` |
| `trip_id` | BIGINT | 关联行程 ID | `1` |
| `trip_type` | VARCHAR(30) | 行程类型 | `short` / `medium` / `long_distance` |
| `time_period` | VARCHAR(20) | 时段标签 | `morning_peak` / `evening_peak` / `night` / `off_peak` |
| `distance_level` | VARCHAR(20) | 距离等级 | `short`(<3km) / `medium`(3~10km) / `long`(>10km) |
| `start_grid_id` | INT | 起点网格 ID | `1203` |
| `end_grid_id` | INT | 终点网格 ID | `805` |
| `start_region` | VARCHAR(50) | 起点区域名称 | `中央大街` |
| `end_region` | VARCHAR(50) | 终点区域名称 | `哈尔滨站` |
| `cross_region` | BOOLEAN | 是否跨区域 | `TRUE` |
| `road_count` | INT | 经过的道路段数 | `8` |
| `complexity_level` | VARCHAR(20) | 路线复杂度 | `simple`(≤3) / `medium`(4~10) / `complex`(>10) |
| `is_round_trip` | BOOLEAN | 是否往返行程（起终点同网格且>5分钟） | `FALSE` |
| `speed_pattern` | VARCHAR(20) | 速度模式 | `fast`(>12m/s) / `normal`(5~12m/s) / `slow`(<5m/s) |
| `etl_time` | TIMESTAMP | ETL 加载时间 | `2025-04-27 10:52:00` |

### 3.3 tdm.grid_feature — 网格特征表（522 行）

| 字段 | 类型 | 含义 | 示例 |
|------|------|------|------|
| `grid_id` | SERIAL (PK) | 网格 ID | `1` |
| `grid_lon` | INT | 经度方向网格序号 | `12` |
| `grid_lat` | INT | 纬度方向网格序号 | `5` |
| `center_lon` | DECIMAL(10,6) | 网格中心经度 | `126.625000` |
| `center_lat` | DECIMAL(10,6) | 网格中心纬度 | `45.655000` |
| `min_lon` | DECIMAL(10,6) | 网格最小经度 | `126.620000` |
| `max_lon` | DECIMAL(10,6) | 网格最大经度 | `126.630000` |
| `min_lat` | DECIMAL(10,6) | 网格最小纬度 | `45.650000` |
| `max_lat` | DECIMAL(10,6) | 网格最大纬度 | `45.660000` |
| `geom` | GEOMETRY(Polygon, 4326) | 网格多边形 | `0103000020E6...` |
| `grid_type` | VARCHAR(30) | 网格类型 | `commercial` / `residential` / `transport` / `mixed` |
| `popularity_score` | DECIMAL(4,3) | 热度评分（0~1，基于访问量归一化） | `0.652` |
| `avg_pickup_count` | INT | 日均上客数 | `15` |
| `avg_dropoff_count` | INT | 日均下客数 | `8` |

**唯一约束**：`(grid_lon, grid_lat)`

**网格类型规则**：
- `commercial`：热度≥0.3 且 上客≥下客×1.5
- `residential`：热度≥0.3 且 下客≥上客×1.5
- `transport`：热度≥0.2 且 上客+下客≥20
- `mixed`：热度≥0.1

### 3.4 tdm.grid_flow — 网格流量表（46,780 行）

| 字段 | 类型 | 含义 | 示例 |
|------|------|------|------|
| `flow_id` | BIGSERIAL (PK) | 流量记录 ID | `1` |
| `grid_id` | INT | 关联网格 ID | `1` |
| `data_date` | DATE | 数据日期 | `2015-01-03` |
| `hour_no` | INT | 小时（0~23） | `7` |
| `pickup_count` | INT | 上客数（行程起点落在该网格） | `12` |
| `dropoff_count` | INT | 下客数（行程终点落在该网格） | `8` |
| `pass_count` | INT | 途经数（行程中间点落在该网格） | `35` |
| `unique_vehicles` | INT | 不重复车辆数 | `22` |
| `time_period` | VARCHAR(20) | 时段标签 | `morning_peak` |
| `etl_time` | TIMESTAMP | ETL 加载时间 | `2025-04-27 10:55:00` |

**唯一约束**：`(grid_id, data_date, hour_no)`

---

## 四、ADS 层 — 应用数据服务层

> 面向业务应用的高度聚合指标，直接支撑可视化与分析场景。

### 4.1 ads.traffic_index — 交通拥堵指数表（120 行）

| 字段 | 类型 | 含义 | 示例 |
|------|------|------|------|
| `index_id` | BIGSERIAL (PK) | 指数 ID | `1` |
| `data_date` | DATE | 数据日期 | `2015-01-03` |
| `hour_no` | INT | 小时（0~23） | `7` |
| `grid_id` | INT | 网格 ID（当前为 NULL，预留网格级计算） | `NULL` |
| `congestion_index` | DECIMAL(4,2) | 拥堵指数（0~10，0=畅通，10=严重拥堵） | `3.45` |
| `congestion_level` | VARCHAR(20) | 拥堵等级 | `free`(<3) / `slow`(3~5) / `congested`(5~7) / `heavy`(>7) |
| `avg_speed` | DECIMAL(6,2) | 平均速度（m/s） | `11.55` |
| `free_flow_ratio` | DECIMAL(4,3) | 自由流速度比（实际/自由流，自由流=15m/s） | `0.770` |
| `trip_count` | INT | 行程数 | `1250` |
| `vehicle_count` | INT | 车辆数 | `680` |
| `etl_time` | TIMESTAMP | ETL 加载时间 | `2025-04-27 11:00:00` |

**唯一约束**：`(data_date, hour_no, grid_id)`

**拥堵指数公式**：`(自由流速度 - 实际速度) / 自由流速度 × 10`，自由流速度取 15 m/s

### 4.2 ads.travel_time_stats — 行驶时间统计表（1,324,087 行）

| 字段 | 类型 | 含义 | 示例 |
|------|------|------|------|
| `stats_id` | BIGSERIAL (PK) | 统计 ID | `1` |
| `data_date` | DATE | 数据日期 | `2015-01-03` |
| `hour_no` | INT | 小时（0~23） | `7` |
| `road_id` | INT | 道路 ID | `1205` |
| `avg_travel_time` | DECIMAL(10,2) | 平均行驶时间（秒） | `320.50` |
| `min_travel_time` | DECIMAL(10,2) | 最小行驶时间（秒） | `120.00` |
| `max_travel_time` | DECIMAL(10,2) | 最大行驶时间（秒） | `850.00` |
| `std_travel_time` | DECIMAL(10,2) | 行驶时间标准差（秒） | `95.30` |
| `sample_count` | INT | 样本数 | `28` |
| `predicted_time` | DECIMAL(10,2) | 预测行驶时间（跨日同时段均值） | `310.20` |
| `prediction_error` | DECIMAL(10,2) | 预测误差（秒，绝对值） | `10.30` |
| `etl_time` | TIMESTAMP | ETL 加载时间 | `2025-04-27 11:02:00` |

**唯一约束**：`(data_date, hour_no, road_id)`

**预测方法**：对同一道路+同一小时，取多日平均值（需≥3个样本）

### 4.3 ads.hotspot_analysis — 热点区域分析表（2,257 行）

| 字段 | 类型 | 含义 | 示例 |
|------|------|------|------|
| `hotspot_id` | BIGSERIAL (PK) | 热点 ID | `1` |
| `grid_id` | INT | 网格 ID | `1` |
| `data_date` | DATE | 数据日期 | `2015-01-03` |
| `pickup_count` | INT | 上客数 | `45` |
| `dropoff_count` | INT | 下客数 | `12` |
| `total_visits` | INT | 总访问量 | `230` |
| `unique_vehicles` | INT | 不重复车辆数 | `120` |
| `morning_pickup` | INT | 早高峰上客数（7~8点） | `15` |
| `evening_pickup` | INT | 晚高峰上客数（17~18点） | `18` |
| `night_pickup` | INT | 夜间上客数（22点~6点） | `3` |
| `pickup_rank` | INT | 上客量排名（按日分区） | `3` |
| `dropoff_rank` | INT | 下客量排名（按日分区） | `15` |
| `hotspot_type` | VARCHAR(30) | 热点类型 | `pickup` / `dropoff` / `mixed` |
| `etl_time` | TIMESTAMP | ETL 加载时间 | `2025-04-27 11:05:00` |

**唯一约束**：`(grid_id, data_date)`

**热点类型规则**：上客>下客×2 → `pickup`，下客>上客×2 → `dropoff`，否则 → `mixed`

### 4.4 ads.daily_report — 运营日报表（5 行）

| 字段 | 类型 | 含义 | 示例 |
|------|------|------|------|
| `report_id` | BIGSERIAL (PK) | 报告 ID | `1` |
| `data_date` | DATE (UNIQUE) | 数据日期 | `2015-01-03` |
| `total_trips` | INT | 总行程数 | `8520` |
| `total_vehicles` | INT | 总车辆数 | `1230` |
| `total_distance` | DECIMAL(16,2) | 总行驶距离（米） | `71250000.00` |
| `total_duration` | BIGINT | 总行驶时长（秒） | `32400000` |
| `avg_trips_per_vehicle` | DECIMAL(6,2) | 车均行程数 | `6.93` |
| `avg_distance_per_trip` | DECIMAL(10,2) | 行程均距（米） | `8360.56` |
| `avg_duration_per_trip` | INT | 行程均时（秒） | `3802` |
| `avg_speed` | DECIMAL(6,2) | 平均速度（m/s） | `2.20` |
| `morning_peak_trips` | INT | 早高峰行程数（7~8点） | `1250` |
| `evening_peak_trips` | INT | 晚高峰行程数（17~18点） | `1380` |
| `night_trips` | INT | 夜间行程数（22点~6点） | `420` |
| `active_grids` | INT | 活跃网格数 | `156` |
| `valid_trip_ratio` | DECIMAL(4,3) | 有效行程比例 | `0.892` |
| `avg_quality_score` | DECIMAL(3,2) | 平均数据质量评分 | `0.78` |
| `etl_time` | TIMESTAMP | ETL 加载时间 | `2025-04-27 11:08:00` |

### 4.5 ads.vehicle_ranking — 车辆排行榜（55,262 行）

| 字段 | 类型 | 含义 | 示例 |
|------|------|------|------|
| `rank_id` | BIGSERIAL (PK) | 排名 ID | `1` |
| `data_date` | DATE | 数据日期 | `2015-01-03` |
| `devid` | BIGINT | 设备（车辆）ID | `20345` |
| `trip_count` | INT | 当日行程数 | `22` |
| `total_distance` | DECIMAL(12,2) | 当日总距离（米） | `185600.50` |
| `total_duration` | INT | 当日总时长（秒） | `28800` |
| `trip_rank` | INT | 行程数排名 | `3` |
| `distance_rank` | INT | 里程排名 | `5` |
| `overall_rank` | INT | 综合排名（行程数 + 里程/1000） | `2` |
| `etl_time` | TIMESTAMP | ETL 加载时间 | `2025-04-27 11:10:00` |

**唯一约束**：`(data_date, devid)`

---

## 五、数据加工逻辑

### 5.1 ODS 层加工逻辑（`etl/ods/ods_loader.py`）

**源表**：`public.trips`（Julia 预处理后的原始入库表）

**加工步骤**：

1. **建表**：执行 `sql/create_ods_tables.sql`，在 `ods` schema 下创建 `trips_raw` 表
2. **数据迁移**：使用 `INSERT INTO ods.trips_raw ... SELECT FROM trips` 将 `public.trips` 全量写入 ODS 层
3. **日期解析**：从 `file_name` 字段推导 `data_date`，映射规则：
   - `trips_150103.jld2` → `2015-01-03`
   - `trips_150104.jld2` → `2015-01-04`
   - `trips_150105.jld2` → `2015-01-05`
   - `trips_150106.jld2` → `2015-01-06`
   - `trips_150107.jld2` → `2015-01-07`
   - 其他文件 → `NULL`
4. **原样保留**：所有业务字段（lon, lat, tms, devid, roads 等）均以 TEXT 类型原样搬运，不做解析或转换
5. **加载前清空**：每次加载前 `TRUNCATE` 清空 ODS 表再全量写入

**关键特点**：ODS 层是"贴源层"，保持与源系统一致的原始数据格式，不做任何清洗和类型转换，确保数据可追溯。

---

### 5.2 DW 层加工逻辑（`etl/dw/dwd_loader.py`）

**源表**：`ods.trips_raw`

#### 5.2.1 dw.trip_detail

**加工步骤**：

1. **分批读取** ODS 数据（每批 10,000 条，`BATCH_SIZE = 10000`）
2. **解析 Julia 数组**：调用 `parse_julia_array()` 将 TEXT 类型的 lon/lat/tms/roads/frac/route_heading 从 Julia 数组格式（如 `Float64[126.62, 126.63]`）解析为 Python 列表
   - 去除类型前缀（`Float64[`、`Int64[`、`Any[`）
   - 处理 Julia 科学计数法（`1.42e+09` → `1.42e9`）
   - JSON 反序列化为列表，失败时走宽松解析模式
3. **字段计算**：
   - `trip_start_time` = `datetime.fromtimestamp(tms[0])`（第一个时间戳）
   - `trip_end_time` = `datetime.fromtimestamp(tms[-1])`（最后一个时间戳）
   - `trip_duration` = `tms[-1] - tms[0]`（首尾时间戳之差，秒）
   - `trip_distance` = 累加相邻轨迹点的欧式距离：
     ```
     dx = (lon[i] - lon[i-1]) × 78000    # 经度差转米（约1度≈78km）
     dy = (lat[i] - lat[i-1]) × 111000   # 纬度差转米（约1度≈111km）
     distance = sqrt(dx² + dy²)
     ```
   - `point_count` = `len(lons)`（轨迹点个数）
   - `start_lon/lat` = 第一个轨迹点坐标
   - `end_lon/lat` = 最后一个轨迹点坐标
   - `road_count` = `len(roads)`（道路段数）
   - `road_ids` = 去重后的道路 ID 数组（PostgreSQL `INTEGER[]` 格式 `{id1,id2,...}`）
4. **质量校验**（`is_valid_trip` 函数）：
   - 时长 < 60s 或 > 7200s → `is_valid = FALSE`
   - 轨迹点 < 2 → `is_valid = FALSE`
   - 距离 ≤ 0 或 > 100,000m → `is_valid = FALSE`
   - 平均速度（distance/duration）> 35 m/s → `is_valid = FALSE`
5. **质量评分**（`quality_score`）：
   - 基准分 1.0
   - 期望点数 = `duration / 60`（每分钟1个点）
   - 密度分 = `min(point_count / 期望点数, 1.0)`
   - 最终 `quality_score = 0.5 + 0.5 × 密度分`
6. **批量写入**：使用 `psycopg2.extras.execute_batch` 每批 1,000 条 INSERT

#### 5.2.2 dw.trip_point

**加工步骤**：

1. 先建立 `ods_id → trip_id` 映射，**仅处理 `is_valid = TRUE` 的行程**
2. 分批读取 ODS 数据，对每条有效行程：
   - 解析 lon/lat/tms/roads/frac/route_heading 数组
   - **逐点展开**：一条行程有 N 个轨迹点，生成 N 条 `trip_point` 记录
   - 每条记录包含：`seq_no`（从 1 开始序号）、经纬度、时间戳、道路 ID、匹配分数、方向
3. 批量写入（`execute_batch`，每批 1,000 条）

**关键逻辑**：将 ODS 中"一行含整条行程所有点"的宽表结构，展开为"一行一个轨迹点"的明细长表，便于后续按点聚合计算。

#### 5.2.3 dw.road_flow_hourly

**加工步骤**（纯 SQL 聚合，无需 Python 处理）：

1. 关联 `dw.trip_point dp` 和 `dw.trip_detail dt`（`dp.trip_id = dt.trip_id`）
2. 筛选条件：`dt.is_valid = TRUE AND dp.road_id IS NOT NULL`
3. 按 `road_id + data_date + EXTRACT(HOUR FROM record_time)` 分组
4. 聚合计算：
   - `trip_count` = `COUNT(DISTINCT trip_id)`（不重复行程数）
   - `vehicle_count` = `COUNT(DISTINCT devid)`（不重复车辆数）
   - `avg_speed` = `SUM(trip_distance) / SUM(trip_duration)`（加权平均速度）
   - `avg_duration` = `AVG(trip_duration)`（平均行程时长）
   - `total_distance` = `SUM(trip_distance)`（总行驶距离）

**关键逻辑**：以道路+日期+小时为维度，统计每条道路每小时的车流量和通行速度。

#### 5.2.4 dw.vehicle_daily

**加工步骤**（纯 SQL 聚合）：

1. 从 `dw.trip_detail` 筛选 `is_valid = TRUE` 的行程
2. 按 `devid + data_date` 分组
3. 聚合计算：
   - `trip_count` = `COUNT(*)`（当日行程总数）
   - `total_distance` = `SUM(trip_distance)`（当日总里程）
   - `total_duration` = `SUM(trip_duration)`（当日总时长）
   - `active_hours` = `COUNT(DISTINCT EXTRACT(HOUR FROM trip_start_time))`（有行程的小时数）
   - `morning_peak_trips` = `SUM(CASE WHEN HOUR BETWEEN 7 AND 8)`（早7-8点行程数）
   - `evening_peak_trips` = `SUM(CASE WHEN HOUR BETWEEN 17 AND 18)`（晚17-18点行程数）
   - `night_trips` = `SUM(CASE WHEN HOUR >= 22 OR HOUR < 6)`（夜间行程数）

**关键逻辑**：以车辆+日期为维度，统计每辆车每天的运营概况，包括总工作量与时段分布。

---

### 5.3 TDM 层加工逻辑

#### 5.3.1 tdm.vehicle_profile（`etl/tdm/vehicle_tag.py`）

**源表**：`dw.vehicle_daily` + `dw.trip_detail`

**加工步骤**：

1. **车辆基础统计**（CTE `vehicle_stats`）：
   - 从 `dw.vehicle_daily` 按 `devid` 分组
   - `total_trips` = `SUM(trip_count)`
   - `total_distance` = `SUM(total_distance)`
   - `total_duration` = `SUM(total_duration)`
   - `avg_trip_distance` = `AVG(日里程 / 日行程数)`
   - `avg_trip_duration` = `AVG(日时长 / 日行程数)`
   - `active_days` = `COUNT(*)`（在 vehicle_daily 中出现的记录数）
   - `morning_peak_trips/evening_peak_trips/night_trips` = 各时段行程数汇总

2. **车辆网格统计**（CTE `vehicle_grids` → `grid_stats`）：
   - 从 `dw.trip_detail` 取起终点坐标，计算起终点网格 ID：
     ```
     grid_id = FLOOR((lon - 126.50) / 0.01) × 100 + FLOOR((lat - 45.65) / 0.01)
     ```
   - 合并起点和终点的网格访问记录（UNION ALL）
   - `main_grid_id` = `MODE() WITHIN GROUP (ORDER BY grid_id)`（最常出现的网格）
   - `coverage_grids` = `COUNT(DISTINCT grid_id)`（覆盖的不同网格数）
   - `hotspot_count` = 在热点网格（总访问≥50次的网格）中的活动数

3. **标签计算**：
   - **高峰占比**：`morning_peak_ratio = morning_peak_trips / total_trips`（同理晚高峰、夜间）
   - **服务评分**：
     ```
     service_score = MIN(1.0, active_days/5.0 × 0.5 + MIN(total_trips/100, 1.0) × 0.5)
     ```
     - 50% 权重给活跃天数（5天满分），50% 权重给行程量（100次满分）
   - **活跃等级**：total_trips ≥ 50 → `high`，≥ 20 → `medium`，否则 → `low`
   - **可靠性评分**：
     ```
     reliability_score = MIN(1.0, active_days/5.0 × 0.4 + MIN(avg_trip_distance/5000, 1.0) × 0.3 + MIN(avg_trip_duration/600, 1.0) × 0.3)
     ```
     - 40% 权重给活跃天数，30% 给均距（5km满分），30% 给均时（600s满分）

#### 5.3.2 tdm.trip_label（`etl/tdm/trip_tag.py`）

**源表**：`dw.trip_detail`（仅 `is_valid = TRUE`）

**加工步骤**（逐行程打标签，纯 SQL）：

1. **行程类型**（`trip_type`）：
   - `trip_distance < 3000` → `short`
   - `3000 ≤ trip_distance < 10000` → `medium`
   - `trip_distance ≥ 10000` → `long_distance`

2. **时段标签**（`time_period`）：
   - `HOUR(trip_start_time) IN (7, 8)` → `morning_peak`
   - `HOUR(trip_start_time) IN (17, 18)` → `evening_peak`
   - `HOUR(trip_start_time) >= 22 OR < 6` → `night`
   - 其他 → `off_peak`

3. **距离等级**（`distance_level`）：
   - 与 `trip_type` 分档相同，但长距离标签为 `long`（而非 `long_distance`）

4. **网格 ID**：
   - `start_grid_id = FLOOR((start_lon - 126.50) / 0.01) × 100 + FLOOR((start_lat - 45.65) / 0.01)`
   - `end_grid_id = FLOOR((end_lon - 126.50) / 0.01) × 100 + FLOOR((end_lat - 45.65) / 0.01)`

5. **跨区域判断**（`cross_region`）：
   - 起点经度网格 ≠ 终点经度网格 OR 起点纬度网格 ≠ 终点纬度网格 → `TRUE`

6. **路线复杂度**（`complexity_level`）：
   - `road_count ≤ 3` → `simple`
   - `4 ≤ road_count ≤ 10` → `medium`
   - `road_count > 10` → `complex`

7. **往返行程判断**（`is_round_trip`）：
   - 同时满足三个条件：`trip_duration > 300` AND 起终点经度网格相同 AND 起终点纬度网格相同

8. **速度模式**（`speed_pattern`）：
   - `trip_distance / trip_duration > 12` → `fast`
   - `5 < trip_distance / trip_duration ≤ 12` → `normal`
   - `trip_distance / trip_duration ≤ 5` → `slow`

#### 5.3.3 tdm.grid_feature（`etl/tdm/grid_feature.py`）

**源表**：坐标范围配置（`COORD_BOUNDS`）+ `dw.trip_point` + `dw.trip_detail`

**加工步骤**：

1. **网格生成**：
   - 坐标范围：经度 126.50~126.78，纬度 45.65~45.82，网格大小 0.01°
   - 经度方向 28 个网格，纬度方向 17 个网格，共 476 个网格
   - 使用 `generate_series` 生成所有网格：
     - `center_lon = 126.50 + (grid_lon + 0.5) × 0.01`
     - `center_lat = 45.65 + (grid_lat + 0.5) × 0.01`
     - `min_lon = 126.50 + grid_lon × 0.01`
     - `max_lon = 126.50 + (grid_lon + 1) × 0.01`（纬度同理）
     - `geom = ST_MakeEnvelope(min_lon, min_lat, max_lon, max_lat, 4326)`

2. **热度评分**（`update_grid_popularity`）：
   - 从 `dw.trip_point` 按 `FLOOR((lon-126.50)/0.01), FLOOR((lat-45.65)/0.01)` 分组统计访问量
   - `popularity_score = 该网格访问量 / 最大网格访问量`（归一化到 0~1）

3. **上下客统计**：
   - `avg_pickup_count`：从 `dw.trip_detail` 统计起点落在该网格的行程数 / 5（日均）
   - `avg_dropoff_count`：从 `dw.trip_detail` 统计终点落在该网格的行程数 / 5（日均）

4. **网格类型分类**（`update_grid_type`）：
   - `commercial`：popularity ≥ 0.3 且 pickup ≥ dropoff × 1.5（上客远多于下客 → 商业区）
   - `residential`：popularity ≥ 0.3 且 dropoff ≥ pickup × 1.5（下客远多于上客 → 居民区）
   - `transport`：popularity ≥ 0.2 且 pickup + dropoff ≥ 20（上下客都多 → 交通枢纽）
   - `mixed`：popularity ≥ 0.1（其他有活动区域 → 混合区）
   - 其余 → `NULL`（无显著特征的空白区域）

#### 5.3.4 tdm.grid_flow（`etl/tdm/grid_feature.py`）

**源表**：`dw.trip_point` + `dw.trip_detail` + `tdm.grid_feature`

**加工步骤**：

1. **三表关联**：
   - `trip_point` JOIN `trip_detail`（获取行程信息）
   - `trip_point` JOIN `grid_feature`（通过坐标范围匹配：`lon >= min_lon AND lon < max_lon AND lat >= min_lat AND lat < max_lat`）

2. **按网格+日期+小时分组聚合**：
   - `pickup_count`：`seq_no = 1` 的点数（行程起点）
   - `dropoff_count`：`seq_no = point_count` 的点数（行程终点）
   - `pass_count`：`1 < seq_no < point_count` 的点数（途经点）
   - `unique_vehicles`：`COUNT(DISTINCT devid)`
   - `time_period`：按时段标签规则分类

**关键逻辑**：通过轨迹点序号区分上客/下客/途经，精确统计每个网格的客流结构。

---

### 5.4 ADS 层加工逻辑

#### 5.4.1 ads.traffic_index（`etl/ads/traffic_index.py`）

**源表**：`dw.trip_detail`（仅 `is_valid = TRUE`）

**加工步骤**：

1. **小时级聚合**（CTE `hourly_stats`）：
   - 按 `data_date + EXTRACT(HOUR FROM trip_start_time)` 分组
   - `avg_speed = AVG(trip_distance / trip_duration)`（所有行程的平均速度）
   - `trip_count = COUNT(*)`，`vehicle_count = COUNT(DISTINCT devid)`

2. **拥堵指数计算**：
   - 自由流速度 `free_flow_speed = 15 m/s`（固定常量）
   - `congestion_index = MIN(10, MAX(0, (free_flow_speed - avg_speed) / free_flow_speed × 10))`
   - 含义：实际速度越低，指数越高；0=畅通，10=最拥堵

3. **拥堵等级**：
   - `< 3` → `free`（畅通）
   - `3 ~ 5` → `slow`（缓行）
   - `5 ~ 7` → `congested`（拥堵）
   - `≥ 7` → `heavy`（严重拥堵）

4. **自由流速度比**：
   - `free_flow_ratio = avg_speed / free_flow_speed`（越接近1越畅通）

5. 当前 `grid_id = NULL`，预留后续网格级拥堵指数计算

#### 5.4.2 ads.travel_time_stats（`etl/ads/traffic_index.py`）

**源表**：`dw.trip_point` + `dw.trip_detail`

**加工步骤**：

1. **道路+小时聚合**：
   - 关联 `trip_point`（取 `road_id`）和 `trip_detail`（取 `trip_duration`）
   - 按 `data_date + EXTRACT(HOUR FROM record_time) + road_id` 分组
   - `avg_travel_time = AVG(trip_duration)`
   - `min_travel_time = MIN(trip_duration)`
   - `max_travel_time = MAX(trip_duration)`
   - `std_travel_time = STDDEV(trip_duration)`
   - `sample_count = COUNT(DISTINCT trip_id)`

2. **预测行驶时间**（`update_predicted_time`）：
   - 跨日同时段聚合：对同一 `road_id + hour_no`，取所有日期的 `avg_travel_time` 均值
   - 仅在 `SUM(sample_count) ≥ 3` 时计算（保证样本量）
   - `predicted_time = AVG(avg_travel_time)`（跨日均值）
   - `prediction_error = ABS(avg_travel_time - predicted_time)`（预测误差）

**关键逻辑**：利用多日历史数据的均值作为预测基线，通过预测误差评估时间稳定性。

#### 5.4.3 ads.hotspot_analysis（`etl/ads/hotspot_analysis.py`）

**源表**：`dw.trip_point` + `dw.trip_detail` + `tdm.grid_feature`

**加工步骤**：

1. **三表关联**（与 `tdm.grid_flow` 相同的网格匹配逻辑）

2. **按网格+日期分组聚合**：
   - `pickup_count`：`seq_no = 1` 的点数
   - `dropoff_count`：`seq_no = point_count` 的点数
   - `total_visits`：`COUNT(*)`（所有轨迹点）
   - `unique_vehicles`：`COUNT(DISTINCT devid)`
   - `morning_pickup`：早高峰（7~8点）且 `seq_no = 1`
   - `evening_pickup`：晚高峰（17~18点）且 `seq_no = 1`
   - `night_pickup`：夜间（22点~6点）且 `seq_no = 1`

3. **热点类型判定**（`hotspot_type`）：
   - `pickup_count > dropoff_count × 2` → `pickup`（上客热点）
   - `dropoff_count > pickup_count × 2` → `dropoff`（下客热点）
   - 否则 → `mixed`（混合热点）

4. **排名计算**：
   - 使用 `RANK() OVER (PARTITION BY data_date ORDER BY pickup_count DESC)` 计算上客排名
   - 使用 `RANK() OVER (PARTITION BY data_date ORDER BY dropoff_count DESC)` 计算下客排名
   - 排名通过 UPDATE 语句回写

#### 5.4.4 ads.daily_report（`etl/ads/daily_report.py`）

**源表**：`dw.trip_detail` + `dw.trip_point`

**加工步骤**：

1. **行程统计**（CTE `trip_stats`）：
   - 从 `dw.trip_detail` 按 `data_date` 分组
   - `total_trips = COUNT(*)`
   - `total_vehicles = COUNT(DISTINCT devid)`
   - `total_distance = SUM(trip_distance)`
   - `total_duration = SUM(trip_duration)`
   - `avg_speed = AVG(trip_distance / trip_duration)`
   - `morning_peak / evening_peak / night`：按时段统计行程数
   - `valid_trips = SUM(CASE WHEN is_valid THEN 1)`
   - `avg_quality = AVG(quality_score)`

2. **网格统计**（CTE `grid_stats`）：
   - 关联 `trip_point` + `trip_detail`（仅有效行程）
   - `active_grids = COUNT(DISTINCT 网格ID)`（当日有轨迹点落入的不同网格数）

3. **最终指标**：
   - `avg_trips_per_vehicle = total_trips / total_vehicles`
   - `avg_distance_per_trip = AVG(trip_distance)`
   - `avg_duration_per_trip = AVG(trip_duration)`
   - `valid_trip_ratio = valid_trips / total_trips`
   - `avg_quality_score = AVG(quality_score)`

#### 5.4.5 ads.vehicle_ranking（`etl/ads/daily_report.py`）

**源表**：`dw.vehicle_daily`

**加工步骤**：

1. 从 `dw.vehicle_daily` 取每辆车每天的数据
2. 使用窗口函数计算排名（`PARTITION BY data_date`）：
   - `trip_rank = RANK() ORDER BY trip_count DESC`（行程数排名）
   - `distance_rank = RANK() ORDER BY total_distance DESC`（里程排名）
   - `overall_rank = RANK() ORDER BY (trip_count + total_distance/1000) DESC`（综合排名）
   - 综合排名公式：`行程数 + 总里程/1000`，将里程转换为与行程数同量级

---

## 六、数据流转关系

```
public.trips
    │
    ▼  [ods_loader.py]  全量搬运，解析file_name→data_date
ods.trips_raw  ──────────────────────────────────────────────
    │                                                        │
    ▼  [dwd_loader.py]  解析Julia数组、计算距离/质量、逐点展开  │
dw.trip_detail ──┬── dw.trip_point                          │
                 ├── dw.road_flow_hourly  (按道路+小时聚合)    │
                 └── dw.vehicle_daily     (按车辆+日期聚合)    │
    │                   │                 │                   │
    ▼ [vehicle_tag]     ▼ [trip_tag]     ▼ [grid_feature]   │
tdm.vehicle_profile  tdm.trip_label    tdm.grid_feature     │
  (跨日画像+评分)     (行程标签化)      (网格生成+分类)       │
                                       tdm.grid_flow        │
                                        (网格客流统计)       │
    │          │            │              │                  │
    ▼ [traffic_index]      ▼ [hotspot]    ▼ [daily_report]  │
ads.traffic_index       ads.hotspot_analysis  ads.daily_report
ads.travel_time_stats   (热点排名+分类)   ads.vehicle_ranking
(拥堵指数+预测)                            (车辆排行榜)       │
```

---

## 七、全局参数

| 参数 | 值 | 说明 |
|------|------|------|
| 网格大小 | 0.01° ≈ 1km | 经纬度网格划分粒度 |
| 坐标范围 | 126.50~126.78°E, 45.65~45.82°N | 哈尔滨市中心区域 |
| 最小行程时长 | 60 秒 | 过短的行程视为无效 |
| 最大行程时长 | 7200 秒（2小时） | 过长的行程视为无效 |
| 最小轨迹点数 | 2 | 少于2点无法构成轨迹 |
| 最大平均速度 | 35 m/s | 超速数据视为异常 |
| 自由流速度 | 15 m/s | 用于拥堵指数计算 |
| 早高峰 | 7:00~9:00 | — |
| 晚高峰 | 17:00~19:00 | — |
| 夜间 | 22:00~6:00 | — |
