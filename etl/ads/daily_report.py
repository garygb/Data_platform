"""
ADS层 - 运营日报表
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.db import get_connection, execute_sql, execute_many, execute_script, get_table_count
from pathlib import Path


def build_daily_report():
    """
    构建运营日报表

    包含:
    - 整体运营指标: 总行程数、车辆数、总距离、总时长
    - 效率指标: 车均行程数、行程均距、行程均时
    - 高峰指标: 早/晚高峰行程数
    - 空间指标: 活跃网格数
    - 质量指标: 有效行程比例、平均质量分
    """
    print("\n构建运营日报表...")

    # 清空表
    execute_sql("TRUNCATE TABLE ads.daily_report RESTART IDENTITY", fetch=False)

    # 聚合计算
    insert_sql = """
        INSERT INTO ads.daily_report (
            data_date,
            total_trips, total_vehicles, total_distance, total_duration,
            avg_trips_per_vehicle, avg_distance_per_trip, avg_duration_per_trip, avg_speed,
            morning_peak_trips, evening_peak_trips, night_trips,
            active_grids, valid_trip_ratio, avg_quality_score
        )
        WITH trip_stats AS (
            SELECT
                data_date,
                COUNT(*) as total_trips,
                COUNT(DISTINCT devid) as total_vehicles,
                SUM(trip_distance) as total_distance,
                SUM(trip_duration) as total_duration,
                AVG(trip_distance) as avg_distance,
                AVG(trip_duration) as avg_duration,
                AVG(trip_distance / NULLIF(trip_duration, 0)) as avg_speed,
                SUM(CASE WHEN EXTRACT(HOUR FROM trip_start_time) BETWEEN 7 AND 8 THEN 1 ELSE 0 END) as morning_peak,
                SUM(CASE WHEN EXTRACT(HOUR FROM trip_start_time) BETWEEN 17 AND 18 THEN 1 ELSE 0 END) as evening_peak,
                SUM(CASE WHEN EXTRACT(HOUR FROM trip_start_time) >= 22 OR EXTRACT(HOUR FROM trip_start_time) < 6 THEN 1 ELSE 0 END) as night,
                SUM(CASE WHEN is_valid THEN 1 ELSE 0 END) as valid_trips,
                AVG(quality_score) as avg_quality
            FROM dw.trip_detail
            GROUP BY data_date
        ),
        grid_stats AS (
            SELECT
                dt.data_date,
                COUNT(DISTINCT
                    FLOOR((dp.lon - 126.50) / 0.01)::int * 100 + FLOOR((dp.lat - 45.65) / 0.01)::int
                ) as active_grids
            FROM dw.trip_point dp
            JOIN dw.trip_detail dt ON dp.trip_id = dt.trip_id
            WHERE dt.is_valid = TRUE
            GROUP BY dt.data_date
        )
        SELECT
            ts.data_date,
            ts.total_trips,
            ts.total_vehicles,
            ROUND(ts.total_distance, 2),
            ts.total_duration,
            ROUND(ts.total_trips::decimal / NULLIF(ts.total_vehicles, 0), 2) as avg_trips_per_vehicle,
            ROUND(ts.avg_distance, 2) as avg_distance_per_trip,
            COALESCE(ts.avg_duration::int, 0) as avg_duration_per_trip,
            ROUND(ts.avg_speed::numeric, 2) as avg_speed,
            ts.morning_peak,
            ts.evening_peak,
            ts.night,
            COALESCE(gs.active_grids, 0) as active_grids,
            ROUND(ts.valid_trips::decimal / NULLIF(ts.total_trips, 0), 3) as valid_trip_ratio,
            ROUND(ts.avg_quality::numeric, 2) as avg_quality_score
        FROM trip_stats ts
        LEFT JOIN grid_stats gs ON ts.data_date = gs.data_date
        ORDER BY ts.data_date
    """

    execute_sql(insert_sql, fetch=False)

    count = get_table_count('ads.daily_report')
    print(f"  ✅ 运营日报表构建完成: {count:,} 条")

    return True


def build_vehicle_ranking():
    """构建车辆排行榜"""
    print("\n构建车辆排行榜...")

    # 清空表
    execute_sql("TRUNCATE TABLE ads.vehicle_ranking RESTART IDENTITY", fetch=False)

    # 按日期统计并排名
    insert_sql = """
        INSERT INTO ads.vehicle_ranking (data_date, devid, trip_count, total_distance, total_duration, trip_rank, distance_rank, overall_rank)
        WITH daily_stats AS (
            SELECT
                data_date,
                devid,
                trip_count,
                total_distance,
                total_duration,
                RANK() OVER (PARTITION BY data_date ORDER BY trip_count DESC) as trip_rank,
                RANK() OVER (PARTITION BY data_date ORDER BY total_distance DESC) as distance_rank,
                RANK() OVER (PARTITION BY data_date ORDER BY trip_count + total_distance/1000 DESC) as overall_rank
            FROM dw.vehicle_daily
        )
        SELECT data_date, devid, trip_count, ROUND(total_distance, 2), total_duration, trip_rank, distance_rank, overall_rank
        FROM daily_stats
    """

    execute_sql(insert_sql, fetch=False)

    count = get_table_count('ads.vehicle_ranking')
    print(f"  ✅ 车辆排行榜构建完成: {count:,} 条")

    return True


def verify_daily_report():
    """验证运营日报表数据"""
    print("\n验证运营日报表数据...")

    # 日报表概览
    sql = """
        SELECT
            data_date,
            total_trips,
            total_vehicles,
            ROUND(total_distance/1000::numeric, 1) as distance_km,
            avg_trips_per_vehicle,
            morning_peak_trips,
            evening_peak_trips
        FROM ads.daily_report
        ORDER BY data_date
    """
    result = execute_sql(sql)
    print("  每日运营概览:")
    print(f"  {'日期':<12} {'行程数':>8} {'车辆数':>8} {'距离(km)':>10} {'车均行程':>8} {'早高峰':>8} {'晚高峰':>8}")
    print("  " + "-" * 70)
    for row in result:
        print(f"  {row[0]} {row[1]:>8,} {row[2]:>8,} {row[3]:>10} {row[4]:>8} {row[5]:>8,} {row[6]:>8,}")

    # 车辆排行榜TOP5
    sql = """
        SELECT devid, trip_count, trip_rank
        FROM ads.vehicle_ranking
        WHERE data_date = '2015-01-05' AND trip_rank <= 5
        ORDER BY trip_rank
    """
    result = execute_sql(sql)
    print("\n  2015-01-05 车辆排行榜TOP5:")
    for row in result:
        print(f"    车辆{row[0]}: {row[1]}次行程, 排名#{row[2]}")


if __name__ == "__main__":
    build_daily_report()
    build_vehicle_ranking()
    verify_daily_report()
