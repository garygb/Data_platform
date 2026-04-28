"""
ADS层 - 热点区域分析
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.db import get_connection, execute_sql, execute_many, execute_script, get_table_count
from pathlib import Path


def build_hotspot_analysis():
    """
    构建热点区域分析表

    热点类型:
    - pickup: 上客热点
    - dropoff: 下客热点
    - mixed: 混合热点
    """
    print("\n构建热点区域分析表...")

    # 清空表
    execute_sql("TRUNCATE TABLE ads.hotspot_analysis RESTART IDENTITY", fetch=False)

    # 聚合计算（两步法：先聚合再JOIN，按日期分批，带重试）
    dates = [row[0] for row in execute_sql("SELECT DISTINCT data_date FROM dw.trip_detail WHERE is_valid = TRUE ORDER BY data_date")]
    print(f"  日期数: {len(dates)}")

    existing = {row[0] for row in execute_sql("SELECT DISTINCT data_date FROM ads.hotspot_analysis")}
    if existing:
        print(f"  已处理: {len(existing)} 日期，跳过")

    import time

    insert_sql = """
        INSERT INTO ads.hotspot_analysis (
            grid_id, data_date,
            pickup_count, dropoff_count, total_visits, unique_vehicles,
            morning_pickup, evening_pickup, night_pickup,
            hotspot_type
        )
        SELECT
            gf.grid_id,
            agg.data_date,
            agg.pickup_count,
            agg.dropoff_count,
            agg.total_visits,
            agg.unique_vehicles,
            agg.morning_pickup,
            agg.evening_pickup,
            agg.night_pickup,
            CASE
                WHEN agg.pickup_count > agg.dropoff_count * 2 THEN 'pickup'
                WHEN agg.dropoff_count > agg.pickup_count * 2 THEN 'dropoff'
                ELSE 'mixed'
            END as hotspot_type
        FROM (
            SELECT
                FLOOR((dp.lon - 126.50) / 0.01)::int as grid_lon,
                FLOOR((dp.lat - 45.65) / 0.01)::int as grid_lat,
                dt.data_date,
                SUM(CASE WHEN dp.seq_no = 1 THEN 1 ELSE 0 END) as pickup_count,
                SUM(CASE WHEN dp.seq_no = dt.point_count THEN 1 ELSE 0 END) as dropoff_count,
                COUNT(*) as total_visits,
                COUNT(DISTINCT dt.devid) as unique_vehicles,
                SUM(CASE WHEN dp.seq_no = 1 AND EXTRACT(HOUR FROM dp.record_time) BETWEEN 7 AND 8 THEN 1 ELSE 0 END) as morning_pickup,
                SUM(CASE WHEN dp.seq_no = 1 AND EXTRACT(HOUR FROM dp.record_time) BETWEEN 17 AND 18 THEN 1 ELSE 0 END) as evening_pickup,
                SUM(CASE WHEN dp.seq_no = 1 AND (EXTRACT(HOUR FROM dp.record_time) >= 22 OR EXTRACT(HOUR FROM dp.record_time) < 6) THEN 1 ELSE 0 END) as night_pickup
            FROM dw.trip_point dp
            JOIN dw.trip_detail dt ON dp.trip_id = dt.trip_id
            WHERE dt.is_valid = TRUE AND dt.data_date = %s
            GROUP BY grid_lon, grid_lat, dt.data_date
        ) agg
        JOIN tdm.grid_feature gf ON gf.grid_lon = agg.grid_lon AND gf.grid_lat = agg.grid_lat
    """

    for d in dates:
        if d in existing:
            continue

        for attempt in range(3):
            try:
                execute_sql(insert_sql, (d,), fetch=False)
                print(f"  已处理: {d}")
                break
            except Exception as e:
                print(f"  失败 ({attempt+1}/3) {d}: {e}")
                if attempt < 2:
                    print(f"  等待30s后重试...")
                    time.sleep(30)

        time.sleep(10)

    # 计算排名
    rank_sql = """
        WITH ranked AS (
            SELECT
                hotspot_id,
                grid_id,
                data_date,
                pickup_count,
                dropoff_count,
                RANK() OVER (PARTITION BY data_date ORDER BY pickup_count DESC) as pickup_rank,
                RANK() OVER (PARTITION BY data_date ORDER BY dropoff_count DESC) as dropoff_rank
            FROM ads.hotspot_analysis
        )
        UPDATE ads.hotspot_analysis ha
        SET pickup_rank = r.pickup_rank,
            dropoff_rank = r.dropoff_rank
        FROM ranked r
        WHERE ha.hotspot_id = r.hotspot_id
    """

    execute_sql(rank_sql, fetch=False)

    count = get_table_count('ads.hotspot_analysis')
    print(f"  hotspot_analysis loaded: {count:,} records")

    return True


def verify_hotspot_analysis():
    """验证热点区域分析数据"""
    print("\n验证热点区域分析数据...")

    # 热点类型分布
    sql = """
        SELECT hotspot_type, COUNT(*) as cnt
        FROM ads.hotspot_analysis
        GROUP BY hotspot_type
        ORDER BY cnt DESC
    """
    result = execute_sql(sql)
    print("  热点类型分布:")
    for row in result:
        print(f"    {row[0]}: {row[1]:,}")

    # TOP10热点网格
    sql = """
        SELECT
            ha.grid_id,
            gf.center_lon,
            gf.center_lat,
            SUM(ha.pickup_count) as total_pickup,
            SUM(ha.dropoff_count) as total_dropoff
        FROM ads.hotspot_analysis ha
        JOIN tdm.grid_feature gf ON ha.grid_id = gf.grid_id
        GROUP BY ha.grid_id, gf.center_lon, gf.center_lat
        ORDER BY total_pickup DESC
        LIMIT 10
    """
    result = execute_sql(sql)
    print("\n  热门上客点TOP10:")
    for row in result:
        print(f"    网格{row[0]}: ({row[1]:.4f}, {row[2]:.4f}) 上客={row[3]:,} 下客={row[4]:,}")


if __name__ == "__main__":
    build_hotspot_analysis()
    verify_hotspot_analysis()
