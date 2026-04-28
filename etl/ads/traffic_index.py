"""
ADS Layer - Traffic Index
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.db import execute_sql, execute_script, get_table_count
from pathlib import Path


def create_ads_tables():
    """Create ADS layer tables"""
    sql_path = Path(__file__).parent.parent.parent / 'sql' / 'create_ads_tables.sql'

    with open(sql_path, 'r', encoding='utf-8') as f:
        sql_script = f.read()

    print("Creating ADS layer tables...")
    execute_script(sql_script)
    print("ADS layer tables created")


def build_traffic_index():
    """Build traffic congestion index"""
    print("\nBuilding traffic index...")

    execute_sql("TRUNCATE TABLE ads.traffic_index RESTART IDENTITY", fetch=False)

    insert_sql = """
        INSERT INTO ads.traffic_index (data_date, hour_no, grid_id, congestion_index, congestion_level, avg_speed, free_flow_ratio, trip_count, vehicle_count)
        WITH hourly_stats AS (
            SELECT
                dt.data_date,
                EXTRACT(HOUR FROM dt.trip_start_time)::int as hour_no,
                COUNT(*) as trip_count,
                COUNT(DISTINCT dt.devid) as vehicle_count,
                AVG(dt.trip_distance / NULLIF(dt.trip_duration, 0)) as avg_speed
            FROM dw.trip_detail dt
            WHERE dt.is_valid = TRUE
            GROUP BY dt.data_date, EXTRACT(HOUR FROM dt.trip_start_time)
        ),
        free_flow AS (
            SELECT 15.0 as free_flow_speed
        )
        SELECT
            hs.data_date,
            hs.hour_no,
            NULL as grid_id,
            LEAST(10, GREATEST(0,
                (ff.free_flow_speed - COALESCE(hs.avg_speed, 0)) / ff.free_flow_speed * 10
            ))::decimal(4,2) as congestion_index,
            CASE
                WHEN (ff.free_flow_speed - COALESCE(hs.avg_speed, 0)) / ff.free_flow_speed * 10 < 3 THEN 'free'
                WHEN (ff.free_flow_speed - COALESCE(hs.avg_speed, 0)) / ff.free_flow_speed * 10 < 5 THEN 'slow'
                WHEN (ff.free_flow_speed - COALESCE(hs.avg_speed, 0)) / ff.free_flow_speed * 10 < 7 THEN 'congested'
                ELSE 'heavy'
            END as congestion_level,
            ROUND(hs.avg_speed::numeric, 2) as avg_speed,
            CASE WHEN hs.avg_speed > 0
                THEN ROUND((hs.avg_speed / ff.free_flow_speed)::numeric, 3)
                ELSE 0
            END as free_flow_ratio,
            hs.trip_count,
            hs.vehicle_count
        FROM hourly_stats hs
        CROSS JOIN free_flow ff
    """

    execute_sql(insert_sql, fetch=False)

    count = get_table_count('ads.traffic_index')
    print(f"  ads.traffic_index loaded: {count:,} records")

    return True


def build_travel_time_stats():
    """Build travel time statistics, batched by date with retry"""
    print("\nBuilding travel time stats...")

    execute_sql("TRUNCATE TABLE ads.travel_time_stats RESTART IDENTITY", fetch=False)

    dates = [row[0] for row in execute_sql("SELECT DISTINCT data_date FROM dw.trip_detail WHERE is_valid = TRUE ORDER BY data_date")]
    print(f"  Dates to process: {len(dates)}")

    import time

    insert_sql = """
        INSERT INTO ads.travel_time_stats (data_date, hour_no, road_id, avg_travel_time, min_travel_time, max_travel_time, std_travel_time, sample_count)
        SELECT
            dt.data_date,
            EXTRACT(HOUR FROM dp.record_time)::int as hour_no,
            dp.road_id,
            AVG(dt.trip_duration) as avg_travel_time,
            MIN(dt.trip_duration) as min_travel_time,
            MAX(dt.trip_duration) as max_travel_time,
            STDDEV(dt.trip_duration) as std_travel_time,
            COUNT(DISTINCT dt.trip_id) as sample_count
        FROM dw.trip_point dp
        JOIN dw.trip_detail dt ON dp.trip_id = dt.trip_id
        WHERE dt.is_valid = TRUE AND dp.road_id IS NOT NULL AND dt.data_date = %s
        GROUP BY dt.data_date, EXTRACT(HOUR FROM dp.record_time), dp.road_id
    """

    for d in dates:
        for attempt in range(3):
            try:
                execute_sql(insert_sql, (d,), fetch=False)
                print(f"  Processed: {d}")
                break
            except Exception as e:
                print(f"  Failed ({attempt+1}/3) for {d}: {e}")
                if attempt < 2:
                    print(f"  Waiting 30s before retry...")
                    time.sleep(30)

        time.sleep(10)

    count = get_table_count('ads.travel_time_stats')
    print(f"  ads.travel_time_stats loaded: {count:,} records")

    update_predicted_time()

    return True


def update_predicted_time():
    """Update predicted travel time using cross-day average"""
    print("\n  Updating predicted travel time...")

    update_sql = """
        WITH road_hour_avg AS (
            SELECT
                road_id,
                hour_no,
                AVG(avg_travel_time) as predicted_time
            FROM ads.travel_time_stats
            GROUP BY road_id, hour_no
            HAVING SUM(sample_count) >= 3
        )
        UPDATE ads.travel_time_stats tts
        SET predicted_time = ROUND(rha.predicted_time::numeric, 2),
            prediction_error = ROUND(ABS(tts.avg_travel_time - rha.predicted_time)::numeric, 2)
        FROM road_hour_avg rha
        WHERE tts.road_id = rha.road_id AND tts.hour_no = rha.hour_no
    """

    execute_sql(update_sql, fetch=False)

    count_sql = "SELECT COUNT(*) FROM ads.travel_time_stats WHERE predicted_time IS NOT NULL"
    result = execute_sql(count_sql)
    print(f"  Predicted time calculated for {result[0][0]:,} records")




if __name__ == "__main__":
    create_ads_tables()
    build_traffic_index()
    build_travel_time_stats()
