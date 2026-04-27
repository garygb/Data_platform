# 出租车轨迹数据提纯加工方案

## 一、项目概述

### 1.1 背景
本项目基于哈尔滨出租车GPS轨迹数据，构建四层数据体系（ODS/DW/TDM/ADS），实现数据预处理、清洗、标签化和应用指标构建。

### 1.2 数据源
- **数据量**: 1,199,531 条行程
- **设备数**: 12,472 台出租车
- **时间范围**: 2015年1月3日-7日（5天）
- **空间范围**: 哈尔滨市区

### 1.3 数据库连接
```
主机: 124.222.116.142
端口: 5432
用户: osmuser
密码: pass
数据库: traffic_db
```

---

## 二、数据体系架构

```
┌─────────────────────────────────────────────────────────────────────┐
│                           ADS 应用数据层                             │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌────────────┐ │
│  │ 交通拥堵指数  │ │ 出行时间预测 │ │ 热点区域分析 │ │ 运营报表   │ │
│  └──────────────┘ └──────────────┘ └──────────────┘ └────────────┘ │
└─────────────────────────────────────────────────────────────────────┘
                                    ↑
┌─────────────────────────────────────────────────────────────────────┐
│                           TDM 标签数据层                             │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐               │
│  │ 车辆画像标签  │ │ 行程类型标签 │ │ 区域特征标签 │               │
│  └──────────────┘ └──────────────┘ └──────────────┘               │
└─────────────────────────────────────────────────────────────────────┘
                                    ↑
┌─────────────────────────────────────────────────────────────────────┐
│                            DW 统一数仓层                             │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐               │
│  │ dwd_trip_detail│ │ dwd_trip_point│ │ dwd_vehicle_daily│         │
│  └──────────────┘ └──────────────┘ └──────────────┘               │
└─────────────────────────────────────────────────────────────────────┘
                                    ↑
┌─────────────────────────────────────────────────────────────────────┐
│                            ODS 贴源数据层                            │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │                    ods_trips_raw (原trips表)                  │  │
│  └──────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 三、各层详细设计

### 3.1 ODS 贴源数据层 (Operational Data Store)

**职责**: 保持与源数据一致，仅做基本格式转换

**表设计**: `ods_trips_raw`

| 字段 | 类型 | 说明 |
|------|------|------|
| id | SERIAL | 自增主键 |
| file_name | TEXT | 源JLD2文件名 |
| lon | TEXT | 经度数组(Julia格式字符串) |
| lat | TEXT | 纬度数组(Julia格式字符串) |
| tms | TEXT | Unix时间戳数组 |
| devid | TEXT | 设备ID(出租车ID) |
| roads | TEXT | 匹配道路ID数组 |
| time | TEXT | 时间戳数组 |
| frac | TEXT | 道路段位置分数数组 |
| route | TEXT | 完整路线道路ID数组 |
| route_heading | TEXT | 行驶方向数组 |
| route_geom | TEXT | 路线几何信息 |
| etl_time | TIMESTAMP | ETL处理时间 |
| data_date | DATE | 数据日期 |

**索引**:
- `idx_ods_trips_devid` ON (devid)
- `idx_ods_trips_data_date` ON (data_date)
- `idx_ods_trips_file_name` ON (file_name)

---

### 3.2 DW 统一数仓层 (Data Warehouse)

**职责**: 数据清洗、类型转换、标准化

#### 3.2.1 行程明细表 (dwd_trip_detail)

| 字段 | 类型 | 说明 |
|------|------|------|
| trip_id | BIGSERIAL | 行程ID(主键) |
| ods_id | BIGINT | ODS层原始记录ID |
| devid | BIGINT | 设备ID |
| data_date | DATE | 数据日期 |
| trip_start_time | TIMESTAMP | 行程开始时间 |
| trip_end_time | TIMESTAMP | 行程结束时间 |
| trip_duration | INT | 行程时长(秒) |
| trip_distance | DECIMAL(10,2) | 行程距离(米) |
| point_count | INT | 轨迹点数 |
| start_lon | DECIMAL(10,6) | 起点经度 |
| start_lat | DECIMAL(10,6) | 起点纬度 |
| end_lon | DECIMAL(10,6) | 终点经度 |
| end_lat | DECIMAL(10,6) | 终点纬度 |
| road_count | INT | 经过道路段数 |
| road_ids | INTEGER[] | 道路ID序列 |
| is_valid | BOOLEAN | 数据有效性 |
| quality_score | DECIMAL(3,2) | 数据质量分(0-1) |
| etl_time | TIMESTAMP | ETL处理时间 |

#### 3.2.2 轨迹点明细表 (dwd_trip_point)

| 字段 | 类型 | 说明 |
|------|------|------|
| point_id | BIGSERIAL | 点ID(主键) |
| trip_id | BIGINT | 关联行程ID |
| seq_no | INT | 轨迹点序号 |
| lon | DECIMAL(10,6) | 经度 |
| lat | DECIMAL(10,6) | 纬度 |
| geom | GEOMETRY(Point, 4326) | 空间几何 |
| record_time | TIMESTAMP | 记录时间 |
| road_id | INT | 匹配道路ID |
| frac | DECIMAL(8,5) | 道路段位置分数(0-1) |
| heading | VARCHAR(20) | 行驶方向 |

#### 3.2.3 道路流量汇总表 (dwd_road_flow_hourly)

| 字段 | 类型 | 说明 |
|------|------|------|
| flow_id | BIGSERIAL | 流量ID(主键) |
| road_id | INT | 道路ID |
| data_date | DATE | 日期 |
| hour_no | INT | 小时(0-23) |
| trip_count | INT | 行程数 |
| vehicle_count | INT | 车辆数 |
| avg_speed | DECIMAL(6,2) | 平均速度(m/s) |
| avg_duration | DECIMAL(10,2) | 平均行程时间(秒) |
| total_distance | DECIMAL(14,2) | 总行驶距离(米) |

#### 3.2.4 车辆日汇总表 (dwd_vehicle_daily)

| 字段 | 类型 | 说明 |
|------|------|------|
| record_id | BIGSERIAL | 记录ID(主键) |
| devid | BIGINT | 设备ID |
| data_date | DATE | 数据日期 |
| trip_count | INT | 当日行程数 |
| total_distance | DECIMAL(12,2) | 当日总行驶距离(米) |
| total_duration | INT | 当日总运营时长(秒) |
| active_hours | DECIMAL(6,2) | 活跃小时数 |
| morning_peak_trips | INT | 早高峰行程数 |
| evening_peak_trips | INT | 晚高峰行程数 |
| night_trips | INT | 夜间行程数 |

---

### 3.3 TDM 标签数据层 (Tag Data Management)

**职责**: 特征工程、标签构建

#### 3.3.1 车辆画像标签表 (tdm_vehicle_profile)

| 字段 | 类型 | 说明 |
|------|------|------|
| profile_id | BIGSERIAL | 画像ID(主键) |
| devid | BIGINT | 设备ID |
| data_date | DATE | 统计截止日期 |
| total_trips | INT | 总行程数 |
| total_distance | DECIMAL(14,2) | 总行驶距离(米) |
| total_duration | INT | 总运营时长(秒) |
| avg_trip_distance | DECIMAL(10,2) | 平均行程距离(米) |
| avg_trip_duration | INT | 平均行程时长(秒) |
| active_days | INT | 活跃天数 |
| morning_peak_ratio | DECIMAL(4,3) | 早高峰占比 |
| evening_peak_ratio | DECIMAL(4,3) | 晚高峰占比 |
| night_ratio | DECIMAL(4,3) | 夜间占比 |
| main_grid_id | INT | 主要运营网格ID |
| hotspot_count | INT | 常驻热点网格数 |
| service_score | DECIMAL(3,2) | 服务评分(0-1) |
| activity_level | VARCHAR(20) | 活跃等级: high/medium/low |
| reliability_score | DECIMAL(3,2) | 可靠性评分(0-1) |

#### 3.3.2 行程类型标签表 (tdm_trip_label)

| 字段 | 类型 | 说明 |
|------|------|------|
| label_id | BIGSERIAL | 标签ID(主键) |
| trip_id | BIGINT | 关联行程ID |
| trip_type | VARCHAR(30) | 行程类型: short/medium/long_distance |
| time_period | VARCHAR(20) | 时间段: morning_peak/evening_peak/off_peak/night |
| distance_level | VARCHAR(20) | 距离等级: short/medium/long |
| start_grid_id | INT | 起点网格ID |
| end_grid_id | INT | 终点网格ID |
| start_region | VARCHAR(50) | 起点区域描述 |
| end_region | VARCHAR(50) | 终点区域描述 |
| cross_region | BOOLEAN | 是否跨区域 |
| road_count | INT | 经过道路数 |
| complexity_level | VARCHAR(20) | 复杂度: simple/medium/complex |
| is_round_trip | BOOLEAN | 是否往返行程 |
| speed_pattern | VARCHAR(20) | 速度模式: fast/normal/slow |

#### 3.3.3 区域网格特征表 (tdm_grid_feature)

| 字段 | 类型 | 说明 |
|------|------|------|
| grid_id | SERIAL | 网格ID(主键) |
| grid_lon | INT | 网格经度索引 |
| grid_lat | INT | 网格纬度索引 |
| center_lon | DECIMAL(10,6) | 网格中心经度 |
| center_lat | DECIMAL(10,6) | 网格中心纬度 |
| min_lon | DECIMAL(10,6) | 网格最小经度 |
| max_lon | DECIMAL(10,6) | 网格最大经度 |
| min_lat | DECIMAL(10,6) | 网格最小纬度 |
| max_lat | DECIMAL(10,6) | 网格最大纬度 |
| geom | GEOMETRY(Polygon, 4326) | 网格边界 |
| grid_type | VARCHAR(30) | 网格类型: commercial/residential/transport/mixed |
| popularity_score | DECIMAL(4,3) | 热度评分(0-1) |
| avg_pickup_count | INT | 平均上客次数 |
| avg_dropoff_count | INT | 平均下客次数 |

**网格划分规则**:
- 网格大小: 0.01度 ≈ 1km
- 经度范围: 126.50 ~ 126.78 (28个网格)
- 纬度范围: 45.65 ~ 45.82 (17个网格)
- 网格ID = grid_lon * 100 + grid_lat

#### 3.3.4 网格流量标签表 (tdm_grid_flow)

| 字段 | 类型 | 说明 |
|------|------|------|
| flow_id | BIGSERIAL | 流量ID(主键) |
| grid_id | INT | 网格ID |
| data_date | DATE | 日期 |
| hour_no | INT | 小时(0-23) |
| pickup_count | INT | 上客次数 |
| dropoff_count | INT | 下客次数 |
| pass_count | INT | 途经次数 |
| unique_vehicles | INT | 独立车辆数 |
| time_period | VARCHAR(20) | 时间段标签 |

---

### 3.4 ADS 应用数据层 (Application Data Store)

**职责**: 面向应用的指标汇总

#### 3.4.1 交通拥堵指数表 (ads_traffic_index)

| 字段 | 类型 | 说明 |
|------|------|------|
| index_id | BIGSERIAL | 指数ID(主键) |
| data_date | DATE | 日期 |
| hour_no | INT | 小时(0-23) |
| grid_id | INT | 网格ID(NULL表示全市) |
| congestion_index | DECIMAL(4,2) | 拥堵指数(0-10) |
| congestion_level | VARCHAR(20) | 拥堵等级: free/slow/congested/heavy |
| avg_speed | DECIMAL(6,2) | 平均速度(m/s) |
| free_flow_ratio | DECIMAL(4,3) | 畅通比例 |
| trip_count | INT | 行程数 |
| vehicle_count | INT | 车辆数 |

**拥堵指数定义**:
- 0-3: 畅通 (free)
- 3-5: 缓行 (slow)
- 5-7: 拥堵 (congested)
- 7-10: 严重拥堵 (heavy)

**计算公式**:
```
拥堵指数 = (自由流速度 - 实际速度) / 自由流速度 * 10
自由流速度假设: 15 m/s (54 km/h)
```

#### 3.4.2 出行时间统计表 (ads_travel_time_stats)

| 字段 | 类型 | 说明 |
|------|------|------|
| stats_id | BIGSERIAL | 统计ID(主键) |
| data_date | DATE | 日期 |
| hour_no | INT | 小时(0-23) |
| road_id | INT | 道路ID |
| avg_travel_time | DECIMAL(10,2) | 平均行程时间(秒) |
| min_travel_time | DECIMAL(10,2) | 最小行程时间(秒) |
| max_travel_time | DECIMAL(10,2) | 最大行程时间(秒) |
| std_travel_time | DECIMAL(10,2) | 行程时间标准差 |
| sample_count | INT | 样本数 |
| predicted_time | DECIMAL(10,2) | 预测行程时间(秒) |
| prediction_error | DECIMAL(10,2) | 预测误差(秒) |

#### 3.4.3 热点区域分析表 (ads_hotspot_analysis)

| 字段 | 类型 | 说明 |
|------|------|------|
| hotspot_id | BIGSERIAL | 热点ID(主键) |
| grid_id | INT | 网格ID |
| data_date | DATE | 日期 |
| pickup_count | INT | 上客次数 |
| dropoff_count | INT | 下客次数 |
| total_visits | INT | 总访问量 |
| unique_vehicles | INT | 独立车辆数 |
| morning_pickup | INT | 早高峰上客 |
| evening_pickup | INT | 晚高峰上客 |
| night_pickup | INT | 夜间上客 |
| pickup_rank | INT | 上客排名 |
| dropoff_rank | INT | 下客排名 |
| hotspot_type | VARCHAR(30) | 热点类型: pickup/dropoff/mixed |

#### 3.4.4 运营日报表 (ads_daily_report)

| 字段 | 类型 | 说明 |
|------|------|------|
| report_id | BIGSERIAL | 报表ID(主键) |
| data_date | DATE | 日期 |
| total_trips | INT | 总行程数 |
| total_vehicles | INT | 运营车辆数 |
| total_distance | DECIMAL(16,2) | 总行驶距离(米) |
| total_duration | BIGINT | 总运营时长(秒) |
| avg_trips_per_vehicle | DECIMAL(6,2) | 车均行程数 |
| avg_distance_per_trip | DECIMAL(10,2) | 行程均距(米) |
| avg_duration_per_trip | INT | 行程均时(秒) |
| avg_speed | DECIMAL(6,2) | 平均速度(m/s) |
| morning_peak_trips | INT | 早高峰行程数 |
| evening_peak_trips | INT | 晚高峰行程数 |
| night_trips | INT | 夜间行程数 |
| active_grids | INT | 活跃网格数 |
| valid_trip_ratio | DECIMAL(4,3) | 有效行程比例 |
| avg_quality_score | DECIMAL(3,2) | 平均质量分 |

#### 3.4.5 车辆排行榜 (ads_vehicle_ranking)

| 字段 | 类型 | 说明 |
|------|------|------|
| rank_id | BIGSERIAL | 排名ID(主键) |
| data_date | DATE | 日期 |
| devid | BIGINT | 设备ID |
| trip_count | INT | 行程数 |
| total_distance | DECIMAL(12,2) | 总距离(米) |
| total_duration | INT | 总时长(秒) |
| trip_rank | INT | 行程数排名 |
| distance_rank | INT | 距离排名 |
| overall_rank | INT | 综合排名 |

---

## 四、数据清洗规则

### 4.1 数据解析

从TEXT类型解析Julia数组格式：

```python
def parse_julia_array(text: str) -> list:
    # 支持格式: Float64[1.0, 2.0], Int64[1, 2], [1.0, 2.0]
    text = re.sub(r'^(Float64|Int64|Any)\[', '[', text)
    return json.loads(text)
```

### 4.2 有效性检查规则

| 规则 | 阈值 | 说明 |
|------|------|------|
| 行程时长 | ≥60秒 且 ≤7200秒 | 排除过短或过长行程 |
| 轨迹点数 | ≥2个 | 至少有起终点 |
| 平均速度 | ≤35 m/s | 排除异常高速 |
| 行程距离 | ≤100km | 排除异常远距离 |

### 4.3 数据质量评分

```python
quality_score = 0.5 + 0.5 * (实际点数 / 期望点数)
# 期望点数 = 行程时长(秒) / 60 (每分钟1个点)
```

---

## 五、ETL项目结构

```
Data_Platform/
├── etl/
│   ├── config/
│   │   ├── __init__.py
│   │   └── settings.py          # 配置文件
│   ├── utils/
│   │   ├── __init__.py
│   │   ├── db.py                # 数据库工具
│   │   └── parser.py            # Julia数组解析器
│   ├── ods/
│   │   ├── __init__.py
│   │   └── ods_loader.py        # ODS层加载
│   ├── dw/
│   │   ├── __init__.py
│   │   └── dwd_loader.py        # DW层转换
│   ├── tdm/
│   │   ├── __init__.py
│   │   ├── vehicle_tag.py       # 车辆画像标签
│   │   ├── trip_tag.py          # 行程类型标签
│   │   └── grid_feature.py      # 网格特征
│   ├── ads/
│   │   ├── __init__.py
│   │   ├── traffic_index.py     # 交通拥堵指数
│   │   ├── hotspot_analysis.py  # 热点区域分析
│   │   └── daily_report.py      # 运营日报表
│   └── main.py                  # 主入口
├── sql/
│   ├── create_ods_tables.sql    # ODS层建表
│   ├── create_dw_tables.sql     # DW层建表
│   ├── create_tdm_tables.sql    # TDM层建表
│   └── create_ads_tables.sql    # ADS层建表
└── requirements.txt
```

---

## 六、运行方式

### 6.1 安装依赖

```bash
pip install -r requirements.txt
```

### 6.2 运行ETL

```bash
cd etl

# 运行完整ETL流程
python main.py

# 仅运行某个阶段
python main.py -p ods    # 仅ODS层
python main.py -p dw     # 仅DW层
python main.py -p tdm    # 仅TDM层
python main.py -p ads    # 仅ADS层

# 验证数据量
python main.py -v
```

---

## 七、标签体系说明

### 7.1 时间标签

| 标签 | 时间范围 | 说明 |
|------|----------|------|
| morning_peak | 07:00-09:00 | 早高峰 |
| evening_peak | 17:00-19:00 | 晚高峰 |
| night | 22:00-06:00 | 夜间 |
| off_peak | 其他时段 | 平峰 |

### 7.2 距离标签

| 标签 | 距离范围 | 说明 |
|------|----------|------|
| short | <3km | 短途 |
| medium | 3-10km | 中途 |
| long | >10km | 长途 |

### 7.3 活跃等级

| 等级 | 行程数阈值 | 说明 |
|------|------------|------|
| high | ≥50次 | 高活跃 |
| medium | 20-49次 | 中活跃 |
| low | <20次 | 低活跃 |

### 7.4 拥堵等级

| 等级 | 指数范围 | 说明 |
|------|----------|------|
| free | 0-3 | 畅通 |
| slow | 3-5 | 缓行 |
| congested | 5-7 | 拥堵 |
| heavy | 7-10 | 严重拥堵 |

---

## 八、验证SQL

### 8.1 数据完整性检查

```sql
-- 各层数据量统计
SELECT 'ODS' as layer, COUNT(*) as cnt FROM ods_trips_raw
UNION ALL
SELECT 'DW-detail', COUNT(*) FROM dwd_trip_detail
UNION ALL
SELECT 'DW-point', COUNT(*) FROM dwd_trip_point
UNION ALL
SELECT 'TDM-vehicle', COUNT(*) FROM tdm_vehicle_profile
UNION ALL
SELECT 'TDM-trip', COUNT(*) FROM tdm_trip_label
UNION ALL
SELECT 'ADS-index', COUNT(*) FROM ads_traffic_index;

-- 数据质量检查
SELECT 
    COUNT(*) as total,
    SUM(CASE WHEN is_valid THEN 1 ELSE 0 END) as valid,
    ROUND(AVG(quality_score)::numeric, 3) as avg_score
FROM dwd_trip_detail;
```

### 8.2 指标验证

```sql
-- 每日运营概览
SELECT 
    data_date,
    total_trips,
    total_vehicles,
    ROUND(total_distance/1000::numeric, 1) as distance_km,
    avg_trips_per_vehicle
FROM ads_daily_report
ORDER BY data_date;

-- 各时段拥堵指数
SELECT 
    hour_no, 
    ROUND(AVG(congestion_index)::numeric, 2) as avg_index
FROM ads_traffic_index
GROUP BY hour_no
ORDER BY hour_no;

-- TOP10热点网格
SELECT 
    grid_id,
    SUM(pickup_count) as total_pickup,
    SUM(dropoff_count) as total_dropoff
FROM ads_hotspot_analysis
GROUP BY grid_id
ORDER BY total_pickup DESC
LIMIT 10;
```

---

## 九、扩展建议

### 9.1 实时分析引擎（可选）

如需实时处理，可引入以下组件：
- **Kafka**: 消息队列，接收实时GPS数据
- **Flink/Spark Streaming**: 流处理引擎
- **Redis**: 实时指标缓存
- **时序数据库**: InfluxDB/TimescaleDB存储实时数据

### 9.2 可视化应用

建议开发以下可视化模块：
- 实时交通态势大屏
- 热点区域地图
- 车辆轨迹回放
- 运营报表仪表盘

### 9.3 机器学习应用

基于标签数据可构建以下模型：
- 行程时间预测模型
- 异常行为检测模型
- 客流预测模型
- 路线推荐模型
