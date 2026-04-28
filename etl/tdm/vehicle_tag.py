"""
TDM Layer - Vehicle Profile
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.db import execute_sql, execute_script, get_table_count
from pathlib import Path


def create_tdm_tables():
    """Create TDM layer tables"""
    sql_path = Path(__file__).parent.parent.parent / 'sql' / 'create_tdm_tables.sql'

    with open(sql_path, 'r', encoding='utf-8') as f:
        sql_script = f.read()

    print("Creating TDM layer tables...")
    execute_script(sql_script)
    print("TDM layer tables created")


def build_vehicle_profile():
    """Build vehicle profile tags"""
    print("\nBuilding vehicle profiles...")

    execute_sql("TRUNCATE TABLE tdm.vehicle_profile RESTART IDENTITY", fetch=False)

    insert_sql = """
        INSERT INTO tdm.vehicle_profile (
            devid, data_date,
            total_trips, total_distance, total_duration,
            avg_trip_distance, avg_trip_duration, active_days,
            morning_peak_ratio, evening_peak_ratio, night_ratio,
            main_grid_id, hotspot_count, coverage_grids,
            service_score, activity_level, reliability_score
        )
        WITH vehicle_stats AS (
            SELECT
                devid,
                MAX(data_date) as data_date,
                SUM(trip_count) as total_trips,
                SUM(total_distance) as total_distance,
                SUM(total_duration) as total_duration,
                AVG(total_distance / NULLIF(trip_count, 0)) as avg_trip_distance,
                AVG(total_duration / NULLIF(trip_count, 0)) as avg_trip_duration,
                COUNT(*) as active_days,
                SUM(morning_peak_trips) as morning_peak_trips,
                SUM(evening_peak_trips) as evening_peak_trips,
                SUM(night_trips) as night_trips
            FROM dw.vehicle_daily
            GROUP BY devid
        ),
        vehicle_grids AS (
            SELECT
                dt.devid,
                FLOOR((dt.start_lon - 126.50) / 0.01)::int * 100 + FLOOR((dt.start_lat - 45.65) / 0.01)::int as start_grid,
                FLOOR((dt.end_lon - 126.50) / 0.01)::int * 100 + FLOOR((dt.end_lat - 45.65) / 0.01)::int as end_grid
            FROM dw.trip_detail dt
            WHERE dt.is_valid = TRUE
        ),
        grid_stats AS (
            SELECT
                devid,
                COUNT(DISTINCT grid_id) as coverage_grids,
                COUNT(DISTINCT CASE WHEN is_hotspot THEN grid_id END) as hotspot_count
            FROM (
                SELECT devid, start_grid as grid_id,
                    start_grid IN (
                        SELECT FLOOR((start_lon - 126.50) / 0.01)::int * 100 + FLOOR((start_lat - 45.65) / 0.01)::int
                        FROM dw.trip_detail WHERE is_valid = TRUE
                        GROUP BY FLOOR((start_lon - 126.50) / 0.01)::int * 100 + FLOOR((start_lat - 45.65) / 0.01)::int
                        HAVING COUNT(*) >= 50
                    ) as is_hotspot
                FROM vehicle_grids
                UNION ALL
                SELECT devid, end_grid as grid_id,
                    end_grid IN (
                        SELECT FLOOR((start_lon - 126.50) / 0.01)::int * 100 + FLOOR((start_lat - 45.65) / 0.01)::int
                        FROM dw.trip_detail WHERE is_valid = TRUE
                        GROUP BY FLOOR((start_lon - 126.50) / 0.01)::int * 100 + FLOOR((start_lat - 45.65) / 0.01)::int
                        HAVING COUNT(*) >= 50
                    ) as is_hotspot
                FROM vehicle_grids
            ) all_grids
            GROUP BY devid
        ),
        main_grid AS (
            SELECT DISTINCT ON (devid)
                devid, grid_id as main_grid_id
            FROM (
                SELECT devid, start_grid as grid_id FROM vehicle_grids
                UNION ALL
                SELECT devid, end_grid as grid_id FROM vehicle_grids
            ) all_points
            GROUP BY devid, grid_id
            ORDER BY devid, COUNT(*) DESC, grid_id
        )
        SELECT
            vs.devid,
            vs.data_date,
            vs.total_trips,
            ROUND(vs.total_distance, 2),
            vs.total_duration,
            ROUND(vs.avg_trip_distance, 2),
            COALESCE(vs.avg_trip_duration::int, 0),
            vs.active_days,
            CASE WHEN vs.total_trips > 0
                THEN ROUND((vs.morning_peak_trips::decimal / vs.total_trips)::numeric, 3)
                ELSE 0
            END,
            CASE WHEN vs.total_trips > 0
                THEN ROUND((vs.evening_peak_trips::decimal / vs.total_trips)::numeric, 3)
                ELSE 0
            END,
            CASE WHEN vs.total_trips > 0
                THEN ROUND((vs.night_trips::decimal / vs.total_trips)::numeric, 3)
                ELSE 0
            END,
            mg.main_grid_id,
            COALESCE(gs.hotspot_count, 0),
            COALESCE(gs.coverage_grids, 0),
            ROUND(LEAST(1.0,
                (vs.active_days::decimal / 5.0) * 0.5 +
                LEAST(vs.total_trips::decimal / 100.0, 1.0) * 0.5
            )::numeric, 2) as service_score,
            CASE
                WHEN vs.total_trips >= 50 THEN 'high'
                WHEN vs.total_trips >= 20 THEN 'medium'
                ELSE 'low'
            END as activity_level,
            ROUND(LEAST(1.0,
                (vs.active_days::decimal / 5.0) * 0.4 +
                CASE WHEN vs.total_trips > 0
                    THEN LEAST(1.0, vs.total_distance / vs.total_trips / 5000.0)
                    ELSE 0
                END * 0.3 +
                CASE WHEN vs.total_trips > 0
                    THEN LEAST(1.0, vs.avg_trip_duration::decimal / 600.0)
                    ELSE 0
                END * 0.3
            )::numeric, 2) as reliability_score
        FROM vehicle_stats vs
        LEFT JOIN grid_stats gs ON vs.devid = gs.devid
        LEFT JOIN main_grid mg ON vs.devid = mg.devid
    """

    execute_sql(insert_sql, fetch=False)

    count = get_table_count('tdm.vehicle_profile')
    print(f"  tdm.vehicle_profile loaded: {count:,} records")

    return True


if __name__ == "__main__":
    create_tdm_tables()
    build_vehicle_profile()
