"""
ETL配置文件
"""
from datetime import time

# 数据库连接配置（远端服务器）
DB_CONFIG = {
    'host': '124.222.116.142',
    'port': 5432,
    'database': 'traffic_db',
    'user': 'osmuser',
    'password': 'pass'
}

# Schema配置
SCHEMA_CONFIG = {
    'ods': 'ods',      # ODS层schema
    'dw': 'dw',        # DW层schema
    'tdm': 'tdm',      # TDM层schema
    'ads': 'ads'       # ADS层schema
}

# 哈尔滨市中心坐标范围
COORD_BOUNDS = {
    'lon_min': 126.50,
    'lon_max': 126.78,
    'lat_min': 45.65,
    'lat_max': 45.82
}

# 网格划分配置 (0.01度 ≈ 1km)
GRID_SIZE = 0.01

# 高峰时段定义
PEAK_HOURS = {
    'morning': (7, 9),    # 早高峰 7:00-9:00
    'evening': (17, 19)   # 晚高峰 17:00-19:00
}

# 夜间时段定义
NIGHT_HOURS = (22, 6)  # 22:00-06:00

# 行程有效性阈值
TRIP_THRESHOLDS = {
    'min_duration': 60,        # 最小行程时长(秒)
    'max_duration': 7200,      # 最大行程时长(秒)
    'min_points': 2,           # 最小轨迹点数
    'max_speed': 35,           # 最大平均速度(m/s)
    'max_distance': 100000     # 最大行程距离(米)
}

# 数据质量评分权重
QUALITY_WEIGHTS = {
    'completeness': 0.3,       # 完整性权重
    'accuracy': 0.4,           # 准确性权重
    'consistency': 0.3         # 一致性权重
}

# ETL批处理配置
BATCH_SIZE = 10000             # 每批处理记录数
