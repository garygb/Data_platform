"""
TDM Layer - Trip Labels
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.db import execute_sql, get_table_count
from config.settings import GRID_SIZE, COORD_BOUNDS


def build_trip_label():
    """Build trip type labels"""
    print("\nBuilding trip labels...")

    execute_sql("TRUNCATE TABLE tdm.trip_label RESTART IDENTITY", fetch=False)

    insert_sql = """
        INSERT INTO tdm.trip_label (
            trip_id,
            trip_type, time_period, distance_level,
            start_grid_id, end_grid_id,
            cross_region,
            road_count, complexity_level,
            is_round_trip, speed_pattern
        )
        SELECT
            trip_id,
            CASE
                WHEN trip_distance < 3000 THEN 'short'
                WHEN trip_distance < 10000 THEN 'medium'
                ELSE 'long_distance'
            END as trip_type,
            CASE
                WHEN EXTRACT(HOUR FROM trip_start_time) BETWEEN 7 AND 8 THEN 'morning_peak'
                WHEN EXTRACT(HOUR FROM trip_start_time) BETWEEN 17 AND 18 THEN 'evening_peak'
                WHEN EXTRACT(HOUR FROM trip_start_time) >= 22 OR EXTRACT(HOUR FROM trip_start_time) < 6 THEN 'night'
                ELSE 'off_peak'
            END as time_period,
            CASE
                WHEN trip_distance < 3000 THEN 'short'
                WHEN trip_distance < 10000 THEN 'medium'
                ELSE 'long'
            END as distance_level,
            FLOOR((start_lon - 126.50) / 0.01)::int * 100 + FLOOR((start_lat - 45.65) / 0.01)::int as start_grid_id,
            FLOOR((end_lon - 126.50) / 0.01)::int * 100 + FLOOR((end_lat - 45.65) / 0.01)::int as end_grid_id,
            FLOOR((start_lon - 126.50) / 0.01)::int != FLOOR((end_lon - 126.50) / 0.01)::int
                OR FLOOR((start_lat - 45.65) / 0.01)::int != FLOOR((end_lat - 45.65) / 0.01)::int as cross_region,
            COALESCE(road_count, 0) as road_count,
            CASE
                WHEN COALESCE(road_count, 0) <= 3 THEN 'simple'
                WHEN COALESCE(road_count, 0) <= 10 THEN 'medium'
                ELSE 'complex'
            END as complexity_level,
            (trip_duration > 300
             AND FLOOR((start_lon - 126.50) / 0.01)::int = FLOOR((end_lon - 126.50) / 0.01)::int
             AND FLOOR((start_lat - 45.65) / 0.01)::int = FLOOR((end_lat - 45.65) / 0.01)::int) as is_round_trip,
            CASE
                WHEN trip_duration > 0 AND trip_distance / trip_duration > 12 THEN 'fast'
                WHEN trip_duration > 0 AND trip_distance / trip_duration > 5 THEN 'normal'
                ELSE 'slow'
            END as speed_pattern
        FROM dw.trip_detail
        WHERE is_valid = TRUE
    """

    execute_sql(insert_sql, fetch=False)

    count = get_table_count('tdm.trip_label')
    print(f"  tdm.trip_label loaded: {count:,} records")

    return True


if __name__ == "__main__":
    build_trip_label()
