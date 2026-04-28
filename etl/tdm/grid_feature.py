"""
TDM Layer - Grid Features
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.db import execute_sql, get_table_count
from config.settings import GRID_SIZE, COORD_BOUNDS


def build_grid_feature():
    """Build grid features"""
    print("\nBuilding grid features...")

    execute_sql("TRUNCATE TABLE tdm.grid_feature RESTART IDENTITY", fetch=False)

    lon_grids = int((COORD_BOUNDS['lon_max'] - COORD_BOUNDS['lon_min']) / GRID_SIZE) + 1
    lat_grids = int((COORD_BOUNDS['lat_max'] - COORD_BOUNDS['lat_min']) / GRID_SIZE) + 1

    print(f"  Grid size: {lon_grids} x {lat_grids} = {lon_grids * lat_grids} grids")

    insert_sql = """
        INSERT INTO tdm.grid_feature (
            grid_lon, grid_lat,
            center_lon, center_lat,
            min_lon, max_lon, min_lat, max_lat,
            geom
        )
        SELECT
            glon as grid_lon,
            glat as grid_lat,
            126.50 + (glon + 0.5) * 0.01 as center_lon,
            45.65 + (glat + 0.5) * 0.01 as center_lat,
            126.50 + glon * 0.01 as min_lon,
            126.50 + (glon + 1) * 0.01 as max_lon,
            45.65 + glat * 0.01 as min_lat,
            45.65 + (glat + 1) * 0.01 as max_lat,
            ST_MakeEnvelope(
                126.50 + glon * 0.01,
                45.65 + glat * 0.01,
                126.50 + (glon + 1) * 0.01,
                45.65 + (glat + 1) * 0.01,
                4326
            ) as geom
        FROM generate_series(0, %s) as glon, generate_series(0, %s) as glat
    """

    execute_sql(insert_sql, (lon_grids - 1, lat_grids - 1), fetch=False)

    count = get_table_count('tdm.grid_feature')
    print(f"  tdm.grid_feature loaded: {count:,} records")

    update_grid_popularity()
    update_grid_type()

    return True


def update_grid_popularity():
    """Update grid popularity scores"""
    print("\n  Updating grid popularity...")

    update_sql = """
        WITH grid_visits AS (
            SELECT
                FLOOR((lon - 126.50) / 0.01)::int as grid_lon,
                FLOOR((lat - 45.65) / 0.01)::int as grid_lat,
                COUNT(*) as visit_count
            FROM dw.trip_point
            GROUP BY FLOOR((lon - 126.50) / 0.01)::int, FLOOR((lat - 45.65) / 0.01)::int
        ),
        max_visit AS (
            SELECT MAX(visit_count) as max_cnt FROM grid_visits
        )
        UPDATE tdm.grid_feature gf
        SET popularity_score = ROUND((gv.visit_count::decimal / max_cnt)::numeric, 3)
        FROM grid_visits gv, max_visit
        WHERE gf.grid_lon = gv.grid_lon AND gf.grid_lat = gv.grid_lat
    """

    execute_sql(update_sql, fetch=False)

    update_pickup_sql = """
        WITH pickups AS (
            SELECT
                FLOOR((start_lon - 126.50) / 0.01)::int * 100 + FLOOR((start_lat - 45.65) / 0.01)::int as grid_id,
                COUNT(*) as pickup_count
            FROM dw.trip_detail
            WHERE is_valid = TRUE
            GROUP BY FLOOR((start_lon - 126.50) / 0.01)::int * 100 + FLOOR((start_lat - 45.65) / 0.01)::int
        )
        UPDATE tdm.grid_feature gf
        SET avg_pickup_count = p.pickup_count / 5
        FROM pickups p
        WHERE gf.grid_lon * 100 + gf.grid_lat = p.grid_id
    """

    execute_sql(update_pickup_sql, fetch=False)

    update_dropoff_sql = """
        WITH dropoffs AS (
            SELECT
                FLOOR((end_lon - 126.50) / 0.01)::int * 100 + FLOOR((end_lat - 45.65) / 0.01)::int as grid_id,
                COUNT(*) as dropoff_count
            FROM dw.trip_detail
            WHERE is_valid = TRUE
            GROUP BY FLOOR((end_lon - 126.50) / 0.01)::int * 100 + FLOOR((end_lat - 45.65) / 0.01)::int
        )
        UPDATE tdm.grid_feature gf
        SET avg_dropoff_count = d.dropoff_count / 5
        FROM dropoffs d
        WHERE gf.grid_lon * 100 + gf.grid_lat = d.grid_id
    """

    execute_sql(update_dropoff_sql, fetch=False)

    print("  Grid popularity updated")


def update_grid_type():
    """Classify grids into commercial/residential/transport/mixed"""
    print("\n  Classifying grid types...")

    update_sql = """
        WITH grid_class AS (
            SELECT
                gf.grid_id,
                CASE
                    WHEN gf.popularity_score >= 0.3
                        AND gf.avg_pickup_count >= gf.avg_dropoff_count * 1.5 THEN 'commercial'
                    WHEN gf.popularity_score >= 0.3
                        AND gf.avg_dropoff_count >= gf.avg_pickup_count * 1.5 THEN 'residential'
                    WHEN gf.popularity_score >= 0.2
                        AND gf.avg_pickup_count + gf.avg_dropoff_count >= 20 THEN 'transport'
                    WHEN gf.popularity_score >= 0.1 THEN 'mixed'
                    ELSE NULL
                END as grid_type
            FROM tdm.grid_feature gf
        )
        UPDATE tdm.grid_feature gf
        SET grid_type = gc.grid_type
        FROM grid_class gc
        WHERE gf.grid_id = gc.grid_id
    """

    execute_sql(update_sql, fetch=False)

    count_sql = "SELECT grid_type, COUNT(*) FROM tdm.grid_feature WHERE grid_type IS NOT NULL GROUP BY grid_type ORDER BY count DESC"
    result = execute_sql(count_sql)
    print("  Grid type distribution:")
    for row in result:
        print(f"    {row[0]}: {row[1]}")


def build_grid_flow():
    """Build grid flow labels using two-step approach to avoid heavy 3-table JOIN"""
    print("\nBuilding grid flow...")

    execute_sql("TRUNCATE TABLE tdm.grid_flow RESTART IDENTITY", fetch=False)

    dates = [row[0] for row in execute_sql("SELECT DISTINCT data_date FROM dw.trip_detail WHERE is_valid = TRUE ORDER BY data_date")]
    print(f"  Dates to process: {len(dates)}")

    # Skip dates already processed
    existing = {row[0] for row in execute_sql("SELECT DISTINCT data_date FROM tdm.grid_flow")}
    if existing:
        print(f"  Already processed: {len(existing)} dates, skipping")

    import time

    for d in dates:
        if d in existing:
            continue

        insert_sql = """
            INSERT INTO tdm.grid_flow (grid_id, data_date, hour_no, pickup_count, dropoff_count, pass_count, unique_vehicles, time_period)
            SELECT
                gf.grid_id,
                agg.data_date,
                agg.hour_no,
                agg.pickup_count,
                agg.dropoff_count,
                agg.pass_count,
                agg.unique_vehicles,
                agg.time_period
            FROM (
                SELECT
                    FLOOR((dp.lon - 126.50) / 0.01)::int as grid_lon,
                    FLOOR((dp.lat - 45.65) / 0.01)::int as grid_lat,
                    dt.data_date,
                    EXTRACT(HOUR FROM dp.record_time)::int as hour_no,
                    SUM(CASE WHEN dp.seq_no = 1 THEN 1 ELSE 0 END) as pickup_count,
                    SUM(CASE WHEN dp.seq_no = dt.point_count THEN 1 ELSE 0 END) as dropoff_count,
                    SUM(CASE WHEN dp.seq_no > 1 AND dp.seq_no < dt.point_count THEN 1 ELSE 0 END) as pass_count,
                    COUNT(DISTINCT dt.devid) as unique_vehicles,
                    CASE
                        WHEN EXTRACT(HOUR FROM dp.record_time) BETWEEN 7 AND 8 THEN 'morning_peak'
                        WHEN EXTRACT(HOUR FROM dp.record_time) BETWEEN 17 AND 18 THEN 'evening_peak'
                        WHEN EXTRACT(HOUR FROM dp.record_time) >= 22 OR EXTRACT(HOUR FROM dp.record_time) < 6 THEN 'night'
                        ELSE 'off_peak'
                    END as time_period
                FROM dw.trip_point dp
                JOIN dw.trip_detail dt ON dp.trip_id = dt.trip_id
                WHERE dt.is_valid = TRUE AND dt.data_date = %s
                GROUP BY grid_lon, grid_lat, dt.data_date, EXTRACT(HOUR FROM dp.record_time)
            ) agg
            JOIN tdm.grid_feature gf ON gf.grid_lon = agg.grid_lon AND gf.grid_lat = agg.grid_lat
        """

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

        time.sleep(10)  # Cool down between dates

    count = get_table_count('tdm.grid_flow')
    print(f"  tdm.grid_flow loaded: {count:,} records")

    return True


if __name__ == "__main__":
    build_grid_feature()
    build_grid_flow()
