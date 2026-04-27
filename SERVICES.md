# 数据服务平台设计

基于四层数据体系（ODS/DW/TDM/ADS），提供查询、分析、推荐和圈人四类数据服务。

---

## 一、查询服务

### 1.1 轨迹查询

#### 查询某车辆某天的所有行程
```sql
SELECT trip_id, trip_start_time, trip_end_time, trip_duration, 
       trip_distance, start_lon, start_lat, end_lon, end_lat
FROM dwd_trip_detail 
WHERE devid = 300021493 
  AND data_date = '2015-01-05'
ORDER BY trip_start_time;
```

#### 查询某个区域的行程
```sql
SELECT * FROM dwd_trip_detail 
WHERE start_lon BETWEEN 126.60 AND 126.65 
  AND start_lat BETWEEN 45.70 AND 45.75
  AND data_date = '2015-01-05';
```

#### 查询经过某道路的所有行程
```sql
SELECT DISTINCT dt.trip_id, dt.devid, dt.trip_start_time, dt.trip_duration
FROM dwd_trip_detail dt
JOIN dwd_trip_point dp ON dt.trip_id = dp.trip_id
WHERE dp.road_id = 13534
  AND dt.data_date = '2015-01-05';
```

#### 查询行程详细轨迹点
```sql
SELECT seq_no, lon, lat, record_time, road_id, frac, heading
FROM dwd_trip_point
WHERE trip_id = 12345
ORDER BY seq_no;
```

---

### 1.2 交通查询

#### 查询某时段拥堵情况
```sql
SELECT data_date, hour_no, congestion_index, congestion_level, 
       avg_speed, trip_count, vehicle_count
FROM ads_traffic_index 
WHERE data_date = '2015-01-05' 
  AND hour_no = 8;
```

#### 查询某道路的出行时间
```sql
SELECT road_id, hour_no, avg_travel_time, min_travel_time, 
       max_travel_time, sample_count
FROM ads_travel_time_stats
WHERE data_date = '2015-01-05' 
  AND hour_no BETWEEN 7 AND 9
ORDER BY hour_no;
```

#### 查询热点区域
```sql
SELECT gf.grid_id, gf.center_lon, gf.center_lat,
       ha.pickup_count, ha.dropoff_count, ha.hotspot_type
FROM ads_hotspot_analysis ha
JOIN tdm_grid_feature gf ON ha.grid_id = gf.grid_id
WHERE ha.data_date = '2015-01-05' 
ORDER BY ha.pickup_count DESC 
LIMIT 20;
```

#### 查询道路流量
```sql
SELECT road_id, hour_no, trip_count, vehicle_count, avg_speed
FROM dwd_road_flow_hourly
WHERE data_date = '2015-01-05'
  AND hour_no BETWEEN 7 AND 9
ORDER BY trip_count DESC;
```

---

### 1.3 运营查询

#### 查询每日运营报表
```sql
SELECT data_date, total_trips, total_vehicles, 
       ROUND(total_distance/1000) as distance_km,
       avg_trips_per_vehicle, morning_peak_trips, evening_peak_trips
FROM ads_daily_report 
ORDER BY data_date;
```

#### 查询车辆排行榜
```sql
SELECT devid, trip_count, ROUND(total_distance/1000, 1) as distance_km,
       trip_rank, distance_rank, overall_rank
FROM ads_vehicle_ranking 
WHERE data_date = '2015-01-05' 
ORDER BY overall_rank 
LIMIT 20;
```

#### 查询车辆画像
```sql
SELECT devid, total_trips, active_days, activity_level, service_score,
       morning_peak_ratio, evening_peak_ratio, night_ratio
FROM tdm_vehicle_profile
WHERE devid = 300021493;
```

---

## 二、分析服务

### 2.1 交通态势分析

#### 拥堵趋势分析
```sql
-- 各时段拥堵指数变化
SELECT hour_no, 
       ROUND(AVG(congestion_index)::numeric, 2) as avg_index,
       COUNT(*) FILTER (WHERE congestion_level = 'free') as free_count,
       COUNT(*) FILTER (WHERE congestion_level = 'slow') as slow_count,
       COUNT(*) FILTER (WHERE congestion_level = 'congested') as congested_count,
       COUNT(*) FILTER (WHERE congestion_level = 'heavy') as heavy_count
FROM ads_traffic_index
GROUP BY hour_no
ORDER BY hour_no;
```

#### 道路速度分布
```sql
-- 各道路平均速度分布
SELECT road_id, 
       ROUND(AVG(avg_speed)::numeric, 2) as avg_speed,
       MAX(avg_speed) as max_speed,
       MIN(avg_speed) as min_speed
FROM dwd_road_flow_hourly
WHERE data_date = '2015-01-05'
GROUP BY road_id
ORDER BY avg_speed DESC;
```

#### 道路流量热力图数据
```sql
-- 道路流量时空分布
SELECT road_id, hour_no, SUM(trip_count) as flow, SUM(vehicle_count) as vehicles
FROM dwd_road_flow_hourly
WHERE data_date = '2015-01-05'
GROUP BY road_id, hour_no
ORDER BY road_id, hour_no;
```

#### 拥堵指数对比
```sql
-- 不同日期同时段拥堵对比
SELECT data_date, hour_no, ROUND(AVG(congestion_index)::numeric, 2) as avg_index
FROM ads_traffic_index
WHERE hour_no IN (8, 12, 18)
GROUP BY data_date, hour_no
ORDER BY hour_no, data_date;
```

---

### 2.2 热点分析

#### 热点区域时段分布
```sql
SELECT gf.grid_id, gf.center_lon, gf.center_lat,
       SUM(morning_pickup) as morning,
       SUM(evening_pickup) as evening,
       SUM(night_pickup) as night,
       SUM(pickup_count) as total_pickup
FROM ads_hotspot_analysis ha
JOIN tdm_grid_feature gf ON ha.grid_id = gf.grid_id
GROUP BY gf.grid_id, gf.center_lon, gf.center_lat
ORDER BY total_pickup DESC
LIMIT 20;
```

#### OD流向分析
```sql
-- 起终点对分析
SELECT start_grid_id, end_grid_id, COUNT(*) as flow_count
FROM tdm_trip_label
WHERE data_date = '2015-01-05'
GROUP BY start_grid_id, end_grid_id
ORDER BY flow_count DESC 
LIMIT 30;
```

#### 热点类型分布
```sql
SELECT hotspot_type, COUNT(*) as grid_count, SUM(pickup_count) as total_pickup
FROM ads_hotspot_analysis
WHERE data_date = '2015-01-05'
GROUP BY hotspot_type;
```

#### 网格热度排名
```sql
SELECT gf.grid_id, gf.center_lon, gf.center_lat, gf.popularity_score,
       gf.avg_pickup_count, gf.avg_dropoff_count
FROM tdm_grid_feature gf
WHERE gf.popularity_score > 0
ORDER BY gf.popularity_score DESC
LIMIT 20;
```

---

### 2.3 运营分析

#### 车辆运营效率分析
```sql
SELECT devid, 
       total_trips,
       active_days,
       ROUND(total_distance/1000, 1) as distance_km,
       ROUND(avg_trip_distance/1000, 2) as avg_distance_km,
       activity_level
FROM tdm_vehicle_profile
ORDER BY total_trips DESC
LIMIT 20;
```

#### 时段分布分析
```sql
SELECT time_period, 
       COUNT(*) as trip_count,
       ROUND(COUNT(*)*100.0 / SUM(COUNT(*)) OVER(), 2) as percentage
FROM tdm_trip_label
GROUP BY time_period
ORDER BY trip_count DESC;
```

#### 距离分布分析
```sql
SELECT distance_level, 
       COUNT(*) as trip_count,
       ROUND(AVG(trip_distance)/1000, 2) as avg_distance_km
FROM tdm_trip_label tl
JOIN dwd_trip_detail dt ON tl.trip_id = dt.trip_id
GROUP BY distance_level;
```

#### 活跃度分布
```sql
SELECT activity_level, COUNT(*) as vehicle_count,
       ROUND(AVG(total_trips), 1) as avg_trips,
       ROUND(AVG(service_score), 2) as avg_score
FROM tdm_vehicle_profile
GROUP BY activity_level;
```

---

### 2.4 行程复杂度分析

```sql
SELECT complexity_level, 
       COUNT(*) as trip_count,
       ROUND(AVG(road_count), 1) as avg_roads,
       ROUND(AVG(trip_duration)/60, 1) as avg_duration_min
FROM tdm_trip_label tl
JOIN dwd_trip_detail dt ON tl.trip_id = dt.trip_id
GROUP BY complexity_level;
```

---

## 三、推荐服务

### 3.1 空车推荐

**场景**: 为空车推荐最可能接到乘客的区域

```sql
-- 基于历史数据推荐上客热点（早高峰）
SELECT gf.grid_id, gf.center_lon, gf.center_lat, 
       SUM(ha.morning_pickup) as pickup_count,
       MIN(ha.pickup_rank) as best_rank
FROM ads_hotspot_analysis ha
JOIN tdm_grid_feature gf ON ha.grid_id = gf.grid_id
WHERE ha.hour_no BETWEEN 7 AND 9
GROUP BY gf.grid_id, gf.center_lon, gf.center_lat
ORDER BY pickup_count DESC
LIMIT 10;

-- 基于实时流量推荐（当前时段）
SELECT gf.grid_id, gf.center_lon, gf.center_lat,
       gf.avg_pickup_count, gf.popularity_score
FROM tdm_grid_feature gf
WHERE gf.popularity_score > 0.5
ORDER BY gf.popularity_score DESC
LIMIT 10;
```

### 3.2 路线推荐

**场景**: 为乘客推荐最优出行时间和路线

```sql
-- 推荐出行时段（避开拥堵）
SELECT hour_no, 
       ROUND(AVG(congestion_index)::numeric, 2) as avg_index,
       ROUND(AVG(avg_speed)::numeric, 2) as avg_speed
FROM ads_traffic_index
GROUP BY hour_no
ORDER BY congestion_index ASC
LIMIT 5;

-- 推荐道路（出行时间短）
SELECT road_id, 
       ROUND(AVG(avg_travel_time)::numeric, 1) as avg_time_sec,
       SUM(sample_count) as samples
FROM ads_travel_time_stats
WHERE hour_no = 8
GROUP BY road_id
ORDER BY avg_time_sec ASC
LIMIT 10;
```

### 3.3 拼车推荐

**场景**: 为相似路线的乘客推荐拼车

```sql
-- 查找同方向的行程（同一网格起点）
SELECT trip_id, devid, 
       start_grid_id, end_grid_id, 
       trip_start_time, distance_level
FROM tdm_trip_label
WHERE start_grid_id = 1501
  AND time_period = 'morning_peak'
  AND data_date = '2015-01-05'
ORDER BY trip_start_time;

-- 查找相似终点
SELECT tl.trip_id, tl.devid, tl.end_grid_id, dt.trip_end_time
FROM tdm_trip_label tl
JOIN dwd_trip_detail dt ON tl.trip_id = dt.trip_id
WHERE tl.end_grid_id IN (SELECT end_grid_id FROM tdm_trip_label WHERE trip_id = 12345)
  AND tl.trip_id != 12345
ORDER BY dt.trip_end_time;
```

### 3.4 出行时间预测

**场景**: 预测某道路某时段的出行时间

```sql
-- 基于历史统计预测
SELECT road_id, hour_no,
       ROUND(AVG(avg_travel_time)::numeric, 1) as predicted_time,
       ROUND(STDDEV(avg_travel_time)::numeric, 1) as std_dev,
       ROUND(AVG(min_travel_time)::numeric, 1) as min_time,
       ROUND(AVG(max_travel_time)::numeric, 1) as max_time
FROM ads_travel_time_stats
GROUP BY road_id, hour_no
HAVING SUM(sample_count) >= 10
ORDER BY road_id, hour_no;
```

---

## 四、圈人服务

### 4.1 车辆画像标签体系

| 标签维度 | 标签项 | 取值范围 | 应用场景 |
|----------|--------|----------|----------|
| **活跃度** | activity_level | high/medium/low | 识别核心司机 |
| **服务评分** | service_score | 0-1 | 奖励优秀司机 |
| **可靠性** | reliability_score | 0-1 | 派单优先级 |
| **总行程数** | total_trips | 整数 | 运营能力评估 |
| **活跃天数** | active_days | 1-5 | 稳定性评估 |
| **早高峰偏好** | morning_peak_ratio | 0-1 | 调度匹配 |
| **晚高峰偏好** | evening_peak_ratio | 0-1 | 调度匹配 |
| **夜间偏好** | night_ratio | 0-1 | 夜班调度 |
| **主要网格** | main_grid_id | 网格ID | 区域分配 |

---

### 4.2 典型圈人场景

#### 场景1: 圈选优质司机（用于奖励计划）
```sql
SELECT devid, total_trips, service_score, activity_level,
       ROUND(morning_peak_ratio * 100) as morning_pct,
       ROUND(evening_peak_ratio * 100) as evening_pct
FROM tdm_vehicle_profile
WHERE activity_level = 'high'
  AND service_score >= 0.8
  AND total_trips >= 30
ORDER BY service_score DESC, total_trips DESC;
```

#### 场景2: 圈选夜间司机（用于夜班调度）
```sql
SELECT devid, total_trips, night_ratio, activity_level
FROM tdm_vehicle_profile
WHERE night_ratio > 0.2
  AND total_trips >= 10
ORDER BY night_ratio DESC;
```

#### 场景3: 圈选新司机（用于培训和扶持）
```sql
SELECT devid, total_trips, active_days, service_score
FROM tdm_vehicle_profile
WHERE active_days <= 2
  AND total_trips < 15
ORDER BY total_trips;
```

#### 场景4: 圈选早高峰通勤司机
```sql
SELECT devid, morning_peak_ratio, total_trips, activity_level
FROM tdm_vehicle_profile
WHERE morning_peak_ratio > 0.3
  AND activity_level IN ('high', 'medium')
ORDER BY morning_peak_ratio DESC;
```

#### 场景5: 圈选长途司机（用于跨城业务）
```sql
SELECT tl.devid, 
       COUNT(*) as total_trips,
       SUM(CASE WHEN tl.distance_level = 'long' THEN 1 ELSE 0 END) as long_trips,
       ROUND(SUM(CASE WHEN tl.distance_level = 'long' THEN 1 ELSE 0 END)*100.0 / COUNT(*), 1) as long_pct
FROM tdm_trip_label tl
GROUP BY tl.devid
HAVING SUM(CASE WHEN tl.distance_level = 'long' THEN 1 ELSE 0 END) >= 5
ORDER BY long_trips DESC;
```

#### 场景6: 圈选商圈常驻司机
```sql
SELECT vp.devid, vp.total_trips, vp.main_grid_id, gf.grid_type
FROM tdm_vehicle_profile vp
JOIN tdm_grid_feature gf ON vp.main_grid_id = gf.grid_id
WHERE gf.grid_type = 'commercial'
  AND vp.activity_level = 'high'
ORDER BY vp.total_trips DESC;
```

#### 场景7: 圈选多区域覆盖司机
```sql
SELECT devid, coverage_grids, hotspot_count, total_trips
FROM tdm_vehicle_profile
WHERE coverage_grids >= 10
ORDER BY coverage_grids DESC;
```

#### 场景8: 圈选低效司机（用于优化）
```sql
SELECT devid, total_trips, avg_trip_distance, service_score
FROM tdm_vehicle_profile
WHERE activity_level = 'low'
  AND service_score < 0.5
ORDER BY service_score;
```

---

### 4.3 组合标签圈人

```sql
-- 组合条件圈人：高活跃 + 早高峰偏好 + 服务好
SELECT devid, total_trips, service_score, morning_peak_ratio
FROM tdm_vehicle_profile
WHERE activity_level = 'high'
  AND morning_peak_ratio >= 0.25
  AND service_score >= 0.7
ORDER BY service_score DESC, morning_peak_ratio DESC;

-- 组合条件圈人：夜间司机 + 高活跃 + 特定区域
SELECT vp.devid, vp.total_trips, vp.night_ratio, vp.main_grid_id
FROM tdm_vehicle_profile vp
WHERE vp.activity_level = 'high'
  AND vp.night_ratio >= 0.2
  AND vp.main_grid_id IN (SELECT grid_id FROM tdm_grid_feature WHERE grid_type = 'commercial')
ORDER BY vp.night_ratio DESC;

-- 排除低质量司机的圈人
SELECT devid, total_trips, service_score, activity_level
FROM tdm_vehicle_profile
WHERE (activity_level = 'high' OR activity_level = 'medium')
  AND service_score >= 0.6
  AND reliability_score >= 0.5
ORDER BY service_score DESC;
```

---

## 五、服务API设计

### 5.1 查询API

```
# 轨迹查询
GET /api/trips?devid={id}&date={date}
GET /api/trips/{trip_id}/points
GET /api/trips/region?lon_min={}&lon_max={}&lat_min={}&lat_max={}

# 交通查询
GET /api/traffic/congestion?date={date}&hour={hour}
GET /api/traffic/speed?road_id={id}&date={date}
GET /api/hotspot/pickup?date={date}&limit={n}
GET /api/hotspot/dropoff?date={date}&limit={n}

# 运营查询
GET /api/report/daily?date={date}
GET /api/vehicle/{devid}/profile
GET /api/vehicle/ranking?date={date}&limit={n}
```

### 5.2 分析API

```
# 趋势分析
GET /api/analysis/traffic-trend?start_date={}&end_date={}
GET /api/analysis/congestion-by-hour?date={}

# 热点分析
GET /api/analysis/od-flow?date={}
GET /api/analysis/hotspot-distribution?date={}

# 运营分析
GET /api/analysis/efficiency?date={}
GET /api/analysis/driver-distribution?date={}
```

### 5.3 推荐API

```
# 空车推荐
GET /api/recommend/pickup-spot?lon={}&lat={}&hour={hour}
POST /api/recommend/pickup-spots
{
  "location": {"lon": 126.65, "lat": 45.75},
  "hour": 8,
  "limit": 10
}

# 路线推荐
GET /api/recommend/travel-time?road_id={id}&hour={hour}
GET /api/recommend/best-hour?from_grid={}&to_grid={}

# 拼车推荐
POST /api/recommend/carpool
{
  "trip_id": 12345,
  "time_window_minutes": 15
}
```

### 5.4 圈人API

```
# 单标签圈人
GET /api/crowd/tag?tag=activity_level&value=high

# 多标签圈人
POST /api/crowd/select
{
  "tags": {
    "activity_level": ["high", "medium"],
    "service_score_min": 0.7,
    "morning_peak_ratio_min": 0.25
  },
  "limit": 100
}

# 排除条件圈人
POST /api/crowd/select-with-exclude
{
  "include": {
    "activity_level": ["high"],
    "total_trips_min": 30
  },
  "exclude": {
    "service_score_max": 0.5
  }
}

# 获取圈人结果统计
GET /api/crowd/stats?activity_level=high
```

---

## 六、可视化应用

### 6.1 大屏应用

| 应用名称 | 数据来源 | 图表类型 | 刷新频率 |
|----------|----------|----------|----------|
| 实时交通态势大屏 | ads_traffic_index | 热力图、折线图 | 5分钟 |
| 出租车调度地图 | dwd_trip_detail + tdm_grid_flow | 散点图、流向图 | 1分钟 |
| 运营监控仪表盘 | ads_daily_report | 指标卡片、趋势图 | 1小时 |
| 热点区域地图 | ads_hotspot_analysis | 热力图、气泡图 | 10分钟 |

### 6.2 报表应用

| 报表名称 | 数据来源 | 展示维度 | 更新频率 |
|----------|----------|----------|----------|
| 日报表 | ads_daily_report | 日期、指标 | 每日 |
| 车辆排行榜 | ads_vehicle_ranking | 车辆、排名 | 每日 |
| 拥堵分析报告 | ads_traffic_index | 时段、区域 | 每日 |
| 司机画像报告 | tdm_vehicle_profile | 司机、标签 | 每周 |

### 6.3 交互应用

| 应用名称 | 功能描述 | 数据来源 |
|----------|----------|----------|
| 轨迹回放 | 回放指定行程轨迹 | dwd_trip_point |
| 区域分析 | 选择区域查看统计数据 | tdm_grid_feature + tdm_grid_flow |
| 司机画像 | 查看司机完整标签 | tdm_vehicle_profile |
| OD分析 | 查看起终点流向 | tdm_trip_label |

---

## 七、服务性能优化建议

### 7.1 索引优化

```sql
-- 为常用查询字段创建索引
CREATE INDEX idx_trip_devid_date ON dwd_trip_detail(devid, data_date);
CREATE INDEX idx_point_trip_seq ON dwd_trip_point(trip_id, seq_no);
CREATE INDEX idx_traffic_date_hour ON ads_traffic_index(data_date, hour_no);
CREATE INDEX idx_hotspot_date_pickup ON ads_hotspot_analysis(data_date, pickup_count DESC);
```

### 7.2 物化视图

```sql
-- 创建热点区域物化视图
CREATE MATERIALIZED VIEW mv_hotspot_summary AS
SELECT grid_id, 
       SUM(pickup_count) as total_pickup,
       SUM(dropoff_count) as total_dropoff
FROM ads_hotspot_analysis
GROUP BY grid_id;

-- 每日刷新
REFRESH MATERIALIZED VIEW mv_hotspot_summary;
```

### 7.3 缓存策略

| 服务类型 | 缓存时长 | 缓存键 |
|----------|----------|--------|
| 拥堵查询 | 5分钟 | traffic:congestion:{date}:{hour} |
| 热点查询 | 10分钟 | hotspot:{date} |
| 车辆画像 | 1小时 | vehicle:profile:{devid} |
| 日报表 | 1天 | report:daily:{date} |

---

## 八、服务监控指标

| 指标名称 | 计算方式 | 告警阈值 |
|----------|----------|----------|
| 查询响应时间 | 平均响应时间 | > 1秒 |
| 服务可用性 | 成功请求/总请求 | < 99% |
| 数据延迟 | 当前时间 - 最新数据时间 | > 1小时 |
| 缓存命中率 | 缓存命中/总请求 | < 80% |
